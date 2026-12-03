"""Estimation d'un entraînement de LLM : paramètres, FLOPs, durée et coût.

Formules (ordres de grandeur) :
  - paramètres ≈ 12 · n_layer · d_model² + vocab · d_model  (poids d'embedding partagés)
  - FLOPs d'entraînement ≈ 6 · N · D  (N = paramètres, D = tokens)
  - durée = FLOPs / (pic GPU · MFU)

Exemple :
  python estimate.py --n-layer 12 --d-model 768 --vocab 16384 --tokens 2.5e9
"""

from __future__ import annotations

import argparse
import sys

# Pic dense bf16/fp16 (accumulation fp32), en TFLOPS. Valeurs constructeur indicatives.
GPU_PEAK_TFLOPS = {
    "t4": 65.0,        # fp16 uniquement (pas de bf16)
    "rtx3090": 71.0,
    "rtx4090": 165.0,
    "a100": 312.0,
    "h100": 989.0,
}

# Prix horaires indicatifs en $ (location à la demande, très variables : à remplacer).
DEFAULT_PRICE_PER_HOUR = {
    "t4": 0.0,         # Kaggle / Colab gratuit (quotas limités)
    "rtx3090": 0.25,
    "rtx4090": 0.40,
    "a100": 1.50,
    "h100": 2.50,
}


def estimate_params(n_layer: int, d_model: int, vocab: int) -> float:
    return 12 * n_layer * d_model**2 + vocab * d_model


def fmt_duration(hours: float) -> str:
    if hours < 1:
        return f"{hours * 60:.0f} min"
    if hours < 48:
        return f"{hours:.1f} h"
    return f"{hours / 24:.1f} j"


def main() -> None:
    # La console Windows (cp1252) ne gère pas certains caractères (≈, accents).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--params", type=float, help="Nombre de paramètres (remplace n-layer/d-model/vocab)")
    p.add_argument("--n-layer", type=int)
    p.add_argument("--d-model", type=int)
    p.add_argument("--vocab", type=int, default=16384)
    p.add_argument("--tokens", type=float, help="Tokens d'entraînement (défaut : 20 × paramètres, Chinchilla)")
    p.add_argument("--gpu", choices=sorted(GPU_PEAK_TFLOPS), help="Limiter à un GPU")
    p.add_argument("--num-gpus", type=int, default=1)
    p.add_argument("--mfu", type=float, default=0.35, help="Efficacité réelle (0.3-0.45 typique)")
    p.add_argument("--price-per-hour", type=float, help="Prix horaire constaté par GPU ($)")
    p.add_argument("--margin", type=float, default=0.2, help="Marge éval/checkpoints/redémarrages")
    args = p.parse_args()

    if args.params:
        n = args.params
    elif args.n_layer and args.d_model:
        n = estimate_params(args.n_layer, args.d_model, args.vocab)
    else:
        p.error("donner --params, ou --n-layer et --d-model")

    d = args.tokens or 20 * n
    flops = 6 * n * d

    print(f"Paramètres      : {n / 1e6:,.1f} M")
    print(f"Tokens          : {d / 1e9:,.2f} Md  (ratio {d / n:.1f} tokens/param ; Chinchilla ≈ 20)")
    print(f"FLOPs           : {flops:.2e}")
    print(f"MFU supposé     : {args.mfu:.0%}   marge : +{args.margin:.0%}   GPUs : {args.num_gpus}")
    print()
    print(f"{'GPU':<10}{'Durée':>12}{'Coût ($)':>12}")
    print("-" * 34)

    gpus = [args.gpu] if args.gpu else list(GPU_PEAK_TFLOPS)
    for g in gpus:
        throughput = GPU_PEAK_TFLOPS[g] * 1e12 * args.mfu * args.num_gpus
        hours = flops / throughput / 3600 * (1 + args.margin)
        price = args.price_per_hour if args.price_per_hour is not None else DEFAULT_PRICE_PER_HOUR[g]
        cost = hours * price * args.num_gpus
        print(f"{g:<10}{fmt_duration(hours):>12}{cost:>12.2f}")

    print()
    print("Ordres de grandeur : prix et MFU réels varient selon la plateforme et le code.")


if __name__ == "__main__":
    main()
