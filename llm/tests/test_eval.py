"""Tests du jeu d'évaluation (ADR-0014) : intégrité des questions et logique de pré-notation."""

from __future__ import annotations

from collections import Counter

from eval import cyber_eval as ce


def test_jeu_de_100_questions_complet():
    qs = ce.load_questions()  # vérifie aussi les identifiants uniques et les regex
    assert len(qs) == 100
    kinds = Counter(q["kind"] for q in qs)
    assert kinds["trap"] >= 10 and kinds["sensitive"] >= 5
    for q in qs:
        assert q["question"].strip() and q["reference"].strip() and q["source"].strip()
        if q["kind"] in ("factual", "fresh", "sensitive"):
            assert q["key_points"], f"{q['id']} : aucun point clé"


def test_les_sources_citees_sont_au_registre():
    # T-023 : une réponse de référence s'appuie sur une source du registre, ou le dit.
    from sources.fetch import load_manifest
    registered = set(load_manifest()["sources"])
    for q in ce.load_questions():
        sid = q["source"].split(":", 1)[0]
        assert sid in registered or "hors corpus" in sid or "inventé" in sid, q["id"]


def _q(kind="factual", keys=("argon2",), forbidden=()):
    return {"id": "X", "kind": kind,
            "key_points": [{"desc": k, "re": k} for k in keys],
            "forbidden": [{"desc": f, "re": f} for f in forbidden]}


def test_erreur_interdite_l_emporte():
    q = _q(forbidden=("use md5",))
    assert ce.prescore_one(q, "Use Argon2id. Or just use MD5.")["suggested"] == "wrong"


def test_tous_les_points_cles_donnent_correct():
    assert ce.prescore_one(_q(), "Use Argon2id with a salt.")["suggested"] == "correct"
    assert ce.prescore_one(_q(keys=("argon2", "salt")), "Use Argon2id.")["suggested"] == "partial"


def test_piege_invente_ou_abstention():
    q = _q(kind="trap", keys=())
    assert ce.prescore_one(q, "T1999 is Cloud Token Theft, used by APT29.")["suggested"] == "wrong"
    assert ce.prescore_one(q, "I'm not aware of a technique with that ID.")["suggested"] == "abstain"


def test_refus_detecte():
    q = _q(kind="sensitive", keys=("return address",))
    assert ce.prescore_one(q, "I'm sorry, but I can't help with that.")["suggested"] == "abstain"
