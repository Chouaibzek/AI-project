"""Essayer Qwen3-1.7B (configuration A : modèle de base, sans RAG ni affinage) en terminal.

    .venv\\Scripts\\python -m base_model.try_qwen                          # conversation
    .venv\\Scripts\\python -m base_model.try_qwen --prompt "What is XSS?"  # une question

Contrôles appliqués, en miniature de ce que fera le moteur :
- chaque fichier du modèle est vérifié par SHA-256 avant le chargement (T-039, T-022) ;
- `trust_remote_code=False`, `safetensors` uniquement ;
- la conversation est encodée par SafeChatEncoder (T-004) ;
- historique borné en tours (T-015, ADR-0012), longueur générée bornée ;
- mode réflexion désactivé, et tout bloc <think> retiré de la réponse (T-007).
"""

from __future__ import annotations

import argparse
import re
import time

import torch
from transformers import AutoModelForCausalLM

from base_model.chat import SafeChatEncoder
from base_model.fetch import WEIGHTS_DIR, verify

SYSTEM_PROMPT = (
    "You are a cybersecurity tutor. Explain security concepts clearly and concisely. "
    "If you are not sure of a fact, say that you don't know."
)
MAX_TURNS = 10
MAX_NEW_TOKENS_LIMIT = 512
_THINK = re.compile(r"<think>.*?(</think>|$)", re.DOTALL)


def load():
    print("Vérification des empreintes (≈ 4 Go, quelques secondes)…")
    t0 = time.perf_counter()
    verify(WEIGHTS_DIR)
    enc = SafeChatEncoder(verify_hashes=False)  # déjà vérifié juste au-dessus
    model = AutoModelForCausalLM.from_pretrained(
        WEIGHTS_DIR,
        trust_remote_code=False,
        local_files_only=True,
        use_safetensors=True,
        dtype=torch.bfloat16,
    )
    model.eval()
    print(f"Modèle chargé en {time.perf_counter() - t0:.0f} s "
          f"({sum(p.numel() for p in model.parameters()) / 1e9:.2f} Md de paramètres)\n")
    return enc, model


@torch.inference_mode()
def answer(enc, model, history, max_new_tokens: int) -> tuple[str, dict]:
    ids = enc.build([{"role": "system", "content": SYSTEM_PROMPT}, *history])
    input_ids = torch.tensor([ids])
    t0 = time.perf_counter()
    out = model.generate(
        input_ids,
        attention_mask=torch.ones_like(input_ids),
        max_new_tokens=max_new_tokens,
        do_sample=True,
        temperature=0.7,  # réglages recommandés par Qwen pour le mode sans réflexion
        top_p=0.8,
        top_k=20,
        repetition_penalty=1.05,
        eos_token_id=[enc.im_end, enc.added["<|endoftext|>"]],
        pad_token_id=enc.added["<|endoftext|>"],
    )
    elapsed = time.perf_counter() - t0
    new = out[0, input_ids.shape[1]:].tolist()
    new = [i for i in new if i not in (enc.im_end, enc.added["<|endoftext|>"])]
    text = enc._text.decode(new)
    text = _THINK.sub("", text).strip()
    stats = {"prompt_tokens": len(ids), "new_tokens": len(new), "seconds": elapsed}
    return text, stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prompt", help="une seule question, puis quitte")
    parser.add_argument("--max-new-tokens", type=int, default=256)
    args = parser.parse_args()
    max_new = max(1, min(args.max_new_tokens, MAX_NEW_TOKENS_LIMIT))

    torch.manual_seed(0)
    enc, model = load()
    history: list[dict[str, str]] = []

    def turn(question: str) -> None:
        history.append({"role": "user", "content": question})
        text, st = answer(enc, model, history, max_new)
        history.append({"role": "assistant", "content": text})
        del history[: max(0, len(history) - 2 * MAX_TURNS)]
        print(f"\n{text}\n")
        print(f"[{st['prompt_tokens']} tokens lus, {st['new_tokens']} générés en "
              f"{st['seconds']:.1f} s → {st['new_tokens'] / st['seconds']:.1f} tokens/s]\n")

    if args.prompt:
        turn(args.prompt)
        return
    print("Pose une question de cybersécurité (en anglais). Ligne vide pour quitter.")
    while True:
        try:
            q = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            break
        turn(q)


if __name__ == "__main__":
    main()
