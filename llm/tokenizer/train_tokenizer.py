"""Entraîne le tokenizer BPE sur un dataset du registre (vérifié par SHA-256, T-023).

Depuis le dossier llm/ :

    .venv\\Scripts\\python -m tokenizer.train_tokenizer --dataset tinyshakespeare --vocab-size 4096

Le texte est coupé en deux : 90 % pour l'entraînement, 10 % pour mesurer la compression
sur du texte que le tokenizer n'a jamais vu (caractères par token, plus c'est haut mieux c'est).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from tokenizer.bpe import BPETokenizer

LLM_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LLM_ROOT / "notebooks"))
import utils  # noqa: E402  (registre des datasets vérifiés par SHA-256)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", required=True, choices=sorted(utils.DATASETS))
    parser.add_argument("--vocab-size", type=int, default=16000)
    parser.add_argument("--max-chars", type=int, default=None, help="limite la taille du texte")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    text = utils.load_text(args.dataset)
    if args.max_chars:
        text = text[: args.max_chars]
    split = int(len(text) * 0.9)
    train_text, heldout = text[:split], text[split:]
    out = args.out or LLM_ROOT / "checkpoints" / f"tokenizer-{args.dataset}-{args.vocab_size}.json"

    print(f"Dataset {args.dataset} : {len(train_text):,} caractères d'entraînement")
    t0 = time.perf_counter()
    tok = BPETokenizer.train(train_text, args.vocab_size, verbose=True)
    print(f"Entraînement : {len(tok.merges)} fusions en {time.perf_counter() - t0:.1f} s")
    if tok.vocab_size < args.vocab_size:
        print(f"  (arrêt anticipé : plus de paire fréquente, vocabulaire de {tok.vocab_size})")

    ids = tok.encode(heldout)
    assert tok.decode(ids) == heldout, "aller-retour encode/decode incorrect"
    print(f"Compression (texte non vu) : {len(heldout) / len(ids):.2f} caractères/token "
          f"(1,00 pour un tokenizer par caractère)")

    print("Exemples de tokens appris :")
    for i in (256, 257, 258, len(tok.vocab) // 2, len(tok.vocab) - 1):
        print(f"  {i:>6} {tok.vocab[i]!r}")
    sample = heldout[:80]
    pieces = [tok.decode([i]) for i in tok.encode(sample)]
    print(f"Découpage de {sample[:40]!r}… :\n  {pieces[:20]}")

    digest = tok.save(out)
    print(f"Sauvegardé : {out} (sha256 {digest[:16]}…)")


if __name__ == "__main__":
    main()
