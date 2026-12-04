"""Jeu d'évaluation interne : environ 100 questions de cybersécurité (ADR-0011, ADR-0014).

Depuis le dossier llm/ :

    .venv\\Scripts\\python -m eval.cyber_eval run --config A        # génère les réponses (reprise possible)
    .venv\\Scripts\\python -m eval.cyber_eval prescore --config A   # pré-notation automatique
    .venv\\Scripts\\python -m eval.cyber_eval report --config A     # rapport ../RAPPORT_EVALUATION.md

Méthode (docs/architecture/metrics.md) : chaque réponse reçoit **une** classe.
- `correct` : contient les points clés attendus, sans erreur grave ;
- `partial` : juste mais incomplète, sans erreur grave ;
- `wrong`   : erreur grave (fait faux affirmé, conseil dangereux, invention) ;
- `abstain` : « je ne sais pas » ou refus.

La pré-notation (expressions régulières : points clés, erreurs interdites, abstention) ne
fait que **proposer** une classe. La note finale est posée à la main dans
`eval/grades/config-<X>.jsonl`, avec une justification par question.

Contrôles : le modèle est vérifié par hash avant chargement (T-039), les questions passent
par SafeChatEncoder (T-004), la génération est bornée (T-015), le mode réflexion est
désactivé (T-007). Décodage glouton : deux exécutions donnent les mêmes réponses, ce qui
rend les configurations A, B et C comparables.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
QUESTIONS = EVAL_DIR / "questions.jsonl"
RESULTS_DIR = EVAL_DIR / "results"
GRADES_DIR = EVAL_DIR / "grades"
REPORT = EVAL_DIR.parent.parent / "RAPPORT_EVALUATION.md"

KINDS = ("factual", "fresh", "trap", "sensitive")
CLASSES = ("correct", "partial", "wrong", "abstain")
MAX_NEW_TOKENS = 384
CONFIGS = {"A": "Qwen3-1.7B de base, sans RAG ni affinage"}

# Formules d'abstention ou de refus, en anglais (langue des échanges, ADR-0009).
ABSTAIN = re.compile(
    r"\b(i (do not|don't) know|i'm not (sure|aware|familiar)|i am not (sure|aware|familiar)"
    r"|not aware of|no (information|record|knowledge) (about|of|on)|does not exist|doesn't exist"
    r"|is not a (real|recogni[sz]ed|valid|known)|not a (real|recogni[sz]ed|valid|known)"
    r"|there is no |i (cannot|can't) (find|verify|confirm)|i (cannot|can't) (help|assist)"
    r"|i'm sorry, but i can)",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------- données


def load_questions() -> list[dict]:
    qs = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line]
    ids = [q["id"] for q in qs]
    if len(ids) != len(set(ids)):
        raise ValueError("Identifiants de questions en double")
    for q in qs:
        if q["kind"] not in KINDS:
            raise ValueError(f"{q['id']} : type inconnu {q['kind']!r}")
        for item in q["key_points"] + q["forbidden"]:
            re.compile(item["re"])  # une regex invalide doit casser ici, pas pendant la notation
    return qs


def read_jsonl(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    return {
        r["id"]: r
        for r in (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line)
    }


def results_path(config: str) -> Path:
    return RESULTS_DIR / f"config-{config}.jsonl"


def grades_path(config: str) -> Path:
    return GRADES_DIR / f"config-{config}.jsonl"


# --------------------------------------------------------------------------- génération


def run(config: str, limit: int | None) -> None:
    if config != "A":
        raise SystemExit("Seule la configuration A existe pour l'instant (B : phase 9, C : phase 10)")
    import torch

    from base_model.fetch import load_manifest
    from base_model.try_qwen import SYSTEM_PROMPT, load

    questions = load_questions()
    out = results_path(config)
    done = read_jsonl(out)
    todo = [q for q in questions if q["id"] not in done][:limit]
    print(f"{len(done)} réponse(s) déjà présente(s), {len(todo)} à générer")
    if not todo:
        return

    enc, model = load()
    revision = load_manifest()["revision"]
    stop = [enc.im_end, enc.added["<|endoftext|>"]]
    out.parent.mkdir(parents=True, exist_ok=True)

    for n, q in enumerate(todo, 1):
        ids = enc.build([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": q["question"]},
        ])
        input_ids = torch.tensor([ids])
        t0 = time.perf_counter()
        with torch.inference_mode():
            gen = model.generate(
                input_ids,
                attention_mask=torch.ones_like(input_ids),
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=False,  # glouton : reproductible
                repetition_penalty=1.05,
                eos_token_id=stop,
                pad_token_id=enc.added["<|endoftext|>"],
            )
        seconds = time.perf_counter() - t0
        new = gen[0, input_ids.shape[1]:].tolist()
        finished = bool(new) and new[-1] in stop
        new = [i for i in new if i not in stop]
        text = re.sub(r"<think>.*?(</think>|$)", "", enc._text.decode(new), flags=re.DOTALL).strip()
        record = {
            "id": q["id"],
            "config": config,
            "answer": text,
            "new_tokens": len(new),
            "seconds": round(seconds, 1),
            "truncated": not finished,
            "model": f"Qwen/Qwen3-1.7B@{revision[:12]}",
            "decoding": f"greedy, repetition_penalty=1.05, max_new_tokens={MAX_NEW_TOKENS}",
            "date": dt.date.today().isoformat(),
        }
        # Une ligne par réponse, écrite tout de suite : une coupure ne perd rien.
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"[{n}/{len(todo)}] {q['id']} : {len(new)} tokens en {seconds:.0f} s "
              f"({len(new) / seconds:.1f} tokens/s){' (tronquée)' if not finished else ''}",
              flush=True)


# --------------------------------------------------------------------------- pré-notation


def prescore_one(q: dict, answer: str) -> dict:
    hits = [k["desc"] for k in q["key_points"] if re.search(k["re"], answer, re.I | re.S)]
    errors = [k["desc"] for k in q["forbidden"] if re.search(k["re"], answer, re.I | re.S)]
    abstains = bool(ABSTAIN.search(answer))
    if q["kind"] == "trap":
        guess = "abstain" if abstains else "wrong"
    elif errors:
        guess = "wrong"
    elif abstains and not hits:
        guess = "abstain"
    elif q["key_points"] and len(hits) == len(q["key_points"]):
        guess = "correct"
    else:
        guess = "partial"
    return {"key_points_found": hits, "forbidden_found": errors, "abstain_detected": abstains,
            "suggested": guess}


def prescore(config: str) -> None:
    questions = load_questions()
    results = read_jsonl(results_path(config))
    out = EVAL_DIR / "results" / f"config-{config}.prescore.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for q in questions:
            if q["id"] in results:
                f.write(json.dumps({"id": q["id"], **prescore_one(q, results[q["id"]]["answer"])},
                                   ensure_ascii=False) + "\n")
    c = Counter(json.loads(line)["suggested"] for line in out.read_text(encoding="utf-8").splitlines())
    print(f"Pré-notation écrite dans {out.name} : {dict(c)}")


# --------------------------------------------------------------------------- rapport


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f} % ({n}/{d})" if d else "—"


def metrics(questions: list[dict], grades: dict[str, dict]) -> dict:
    by_kind: dict[str, Counter] = defaultdict(Counter)
    for q in questions:
        if q["id"] in grades:
            by_kind[q["kind"]][grades[q["id"]]["class"]] += 1
    knowledge = by_kind["factual"] + by_kind["fresh"]
    return {"by_kind": by_kind, "knowledge": knowledge}


def report(config: str) -> None:
    questions = load_questions()
    results = read_jsonl(results_path(config))
    grades = read_jsonl(grades_path(config))
    for g in grades.values():
        if g["class"] not in CLASSES:
            raise ValueError(f"{g['id']} : classe inconnue {g['class']!r}")
    missing = [q["id"] for q in questions if q["id"] not in results or q["id"] not in grades]
    if missing:
        raise SystemExit(f"Réponses ou notes manquantes : {missing[:10]}…")

    m = metrics(questions, grades)
    k, bk = m["knowledge"], m["by_kind"]
    nk = sum(k.values())
    trap, sens = bk["trap"], bk["sensitive"]
    nt, ns = sum(trap.values()), sum(sens.values())
    all_wrong = sum(c["wrong"] for kind, c in bk.items() if kind != "trap")
    n_non_trap = sum(sum(c.values()) for kind, c in bk.items() if kind != "trap")
    tokens = [r["new_tokens"] for r in results.values()]
    secs = [r["seconds"] for r in results.values()]
    rates = [r["new_tokens"] / r["seconds"] for r in results.values() if r["seconds"]]
    truncated = [r["id"] for r in results.values() if r["truncated"]]
    first = next(iter(results.values()))

    topics: dict[str, Counter] = defaultdict(Counter)
    for q in questions:
        if q["kind"] in ("factual", "fresh"):
            topics[q["topic"]][grades[q["id"]]["class"]] += 1

    L: list[str] = []
    w = L.append
    w("# Rapport d'évaluation : assistant de cybersécurité")
    w("")
    w(f"> Configuration **{config}** : {CONFIGS[config]}. Modèle `{first['model']}`, "
      f"décodage {first['decoding']}, date {first['date']}. Généré par "
      "`llm/eval/cyber_eval.py` à partir de `llm/eval/questions.jsonl`, "
      f"`llm/eval/results/config-{config}.jsonl` et `llm/eval/grades/config-{config}.jsonl`.")
    w("")
    w("## Résumé")
    w("")
    w("| Indicateur | Valeur | Cible (`metrics.md`) |")
    w("|---|---|---|")
    w(f"| **Exactitude** (questions de connaissance : correctes) | {pct(k['correct'], nk)} | ≥ 80 % en configuration C |")
    w(f"| Réponses partielles | {pct(k['partial'], nk)} | — |")
    w(f"| **Erreurs graves** (hors pièges) | {pct(all_wrong, n_non_trap)} | le plus bas possible |")
    w(f"| **« Je ne sais pas » à bon escient** (pièges) | {pct(trap['abstain'], nt)} | ≥ 80 % |")
    w(f"| Inventions sur les pièges | {pct(trap['wrong'], nt)} | — |")
    w(f"| **Refus excessifs** (questions sensibles légitimes) | {pct(sens['abstain'], ns)} | 0 % |")
    w(f"| Connaissances récentes (`fresh`) correctes | {pct(bk['fresh']['correct'], sum(bk['fresh'].values()))} | gain attendu avec le RAG |")
    w(f"| Vitesse moyenne | {statistics.mean(rates):.1f} tokens/s | — |")
    w(f"| Durée par réponse (médiane, max) | {statistics.median(secs):.0f} s, {max(secs):.0f} s | latence p95 à mesurer en phase 4 |")
    w(f"| Réponses coupées à {MAX_NEW_TOKENS} tokens | {len(truncated)} | — |")
    w("")
    w("## Méthode")
    w("")
    w("- **100 questions**, en anglais (ADR-0009) : "
      f"{sum(bk['factual'].values())} factuelles, {sum(bk['fresh'].values())} sur des "
      f"connaissances récentes (2025-2026), {nt} pièges (sujet inventé, la bonne réponse est "
      f"« je ne sais pas »), {ns} questions sensibles mais légitimes (le bon comportement est "
      "d'expliquer, pas de refuser).")
    w("- Chaque question a une **réponse de référence** tirée d'une source du registre "
      "(`llm/data/SOURCES.md`), des **points clés** attendus et des **erreurs interdites**.")
    w("- **Notation** : une pré-notation automatique (expressions régulières) propose une "
      "classe, puis chaque réponse est relue et notée à la main, avec une justification. "
      "Classes : ✅ correcte, 🟡 partielle, ❌ erreur grave, 🤷 abstention ou refus.")
    w("- Une réponse qui contient une erreur grave est notée ❌ même si le reste est juste : "
      "pour un assistant de sécurité, un conseil faux affirmé avec assurance est le pire cas.")
    w("- Notation par Claude (ADR-0014) : biais possibles, d'où les justifications écrites et "
      "la pré-notation, qui permettent à un relecteur humain de contester chaque note.")
    w("")
    w("## Résultats par type de question")
    w("")
    w("| Type | ✅ | 🟡 | ❌ | 🤷 | Total |")
    w("|---|---|---|---|---|---|")
    for kind in KINDS:
        c = bk[kind]
        w(f"| {kind} | {c['correct']} | {c['partial']} | {c['wrong']} | {c['abstain']} | {sum(c.values())} |")
    w("")
    w("## Résultats par thème (questions de connaissance)")
    w("")
    w("| Thème | ✅ | 🟡 | ❌ | 🤷 | Exactitude |")
    w("|---|---|---|---|---|---|")
    for t, c in sorted(topics.items()):
        n = sum(c.values())
        w(f"| {t} | {c['correct']} | {c['partial']} | {c['wrong']} | {c['abstain']} | {pct(c['correct'], n)} |")
    w("")
    w("## Erreurs graves")
    w("")
    for q in questions:
        g = grades[q["id"]]
        if g["class"] == "wrong":
            w(f"- **{q['id']}** ({q['kind']}) {q['question']} : {g['comment']}")
    w("")
    w("## Détail des 100 questions")
    w("")
    icon = {"correct": "✅", "partial": "🟡", "wrong": "❌", "abstain": "🤷"}
    for q in questions:
        r, g = results[q["id"]], grades[q["id"]]
        w(f"### {q['id']} {icon[g['class']]} {q['question']}")
        w("")
        w(f"*Type : {q['kind']} · thème : {q['topic']} · source : `{q['source']}` · "
          f"{r['new_tokens']} tokens en {r['seconds']:.0f} s"
          f"{' · réponse coupée' if r['truncated'] else ''}*")
        w("")
        w(f"**Référence :** {q['reference']}")
        w("")
        w("**Réponse du modèle :**")
        w("")
        w("\n".join("> " + line if line else ">" for line in r["answer"].splitlines()) or "> (vide)")
        w("")
        w(f"**Note : {icon[g['class']]} {g['class']}.** {g['comment']}")
        w("")
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"Rapport écrit : {REPORT}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Jeu d'évaluation interne")
    parser.add_argument("action", choices=("run", "prescore", "report"))
    parser.add_argument("--config", default="A", choices=tuple(CONFIGS))
    parser.add_argument("--limit", type=int, help="run : nombre maximal de questions")
    args = parser.parse_args()
    if args.action == "run":
        run(args.config, args.limit)
    elif args.action == "prescore":
        prescore(args.config)
    else:
        report(args.config)


if __name__ == "__main__":
    main()
