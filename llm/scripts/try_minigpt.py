"""Essayer le mini-GPT de la phase 1 depuis le terminal.

    .venv\\Scripts\\python scripts\\try_minigpt.py                      # mode interactif
    .venv\\Scripts\\python scripts\\try_minigpt.py --prompt "ROMEO:"    # une seule génération

Le modèle continue le texte que vous lui donnez, caractère par caractère : ce n'est pas un chatbot.
Les contrôles de sécurité du projet s'appliquent déjà ici, en miniature :
  - l'empreinte SHA-256 du fichier de poids est vérifiée AVANT le chargement (T-022) ;
  - seul le format safetensors est accepté (aucun pickle) ;
  - la longueur générée est bornée (T-015) ;
  - les caractères hors vocabulaire sont retirés de l'entrée (validation des entrées).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn
from safetensors import safe_open
from safetensors.torch import load_model
from torch.nn import functional as F

CKPT = Path(__file__).resolve().parents[1] / "checkpoints" / "phase1-minigpt-char.safetensors"
MAX_NEW_TOKENS_LIMIT = 2000


# --- Même architecture que le notebook 03 (sera factorisée dans un package en phase 3) ---
class CausalSelfAttention(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.n_head = cfg["n_head"]
        self.qkv = nn.Linear(cfg["n_embd"], 3 * cfg["n_embd"])
        self.proj = nn.Linear(cfg["n_embd"], cfg["n_embd"])
        self.resid_drop = nn.Dropout(cfg["dropout"])

    def forward(self, x):
        B, T, C = x.shape
        q, k, v = self.qkv(x).split(C, dim=2)
        q, k, v = (t.view(B, T, self.n_head, C // self.n_head).transpose(1, 2) for t in (q, k, v))
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        return self.resid_drop(self.proj(y.transpose(1, 2).contiguous().view(B, T, C)))


class MLP(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        d = cfg["n_embd"]
        self.net = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Linear(4 * d, d), nn.Dropout(cfg["dropout"]))

    def forward(self, x):
        return self.net(x)


class Block(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.ln1, self.attn = nn.LayerNorm(cfg["n_embd"]), CausalSelfAttention(cfg)
        self.ln2, self.mlp = nn.LayerNorm(cfg["n_embd"]), MLP(cfg)

    def forward(self, x):
        x = x + self.attn(self.ln1(x))
        return x + self.mlp(self.ln2(x))


class MiniGPT(nn.Module):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.tok_emb = nn.Embedding(cfg["vocab_size"], cfg["n_embd"])
        self.pos_emb = nn.Embedding(cfg["block_size"], cfg["n_embd"])
        self.drop = nn.Dropout(cfg["dropout"])
        self.blocks = nn.ModuleList([Block(cfg) for _ in range(cfg["n_layer"])])
        self.ln_f = nn.LayerNorm(cfg["n_embd"])
        self.lm_head = nn.Linear(cfg["n_embd"], cfg["vocab_size"], bias=False)
        self.lm_head.weight = self.tok_emb.weight

    def forward(self, idx):
        pos = torch.arange(idx.shape[1], device=idx.device)
        x = self.drop(self.tok_emb(idx) + self.pos_emb(pos))
        for block in self.blocks:
            x = block(x)
        return self.lm_head(self.ln_f(x))

    @torch.no_grad()
    def generate(self, idx, max_new_tokens, temperature, top_k, on_token=None):
        for _ in range(max_new_tokens):
            logits = self(idx[:, -self.cfg["block_size"] :])[:, -1, :] / temperature
            if top_k:
                v, _ = torch.topk(logits, min(top_k, logits.size(-1)))
                logits[logits < v[:, [-1]]] = -float("inf")
            nxt = torch.multinomial(F.softmax(logits, dim=-1), 1)
            idx = torch.cat((idx, nxt), dim=1)
            if on_token:
                on_token(nxt.item())
        return idx


def load_checked(path: Path):
    """Vérifie l'empreinte puis charge le modèle. Refuse tout fichier altéré."""
    if path.suffix != ".safetensors":
        sys.exit("Refusé : seul le format .safetensors est accepté.")
    if not path.exists():
        sys.exit(f"Modèle introuvable : {path}\nExécutez d'abord le notebook 03 pour l'entraîner.")
    sha_file = path.with_suffix(".sha256")
    if not sha_file.exists():
        sys.exit("Refusé : empreinte SHA-256 absente.")
    expected = sha_file.read_text(encoding="utf-8").split()[0]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        sys.exit(f"Refusé : empreinte invalide (attendue {expected[:16]}…, obtenue {actual[:16]}…).")

    with safe_open(str(path), framework="pt") as f:
        meta = f.metadata()
    cfg, chars = json.loads(meta["config"]), json.loads(meta["vocab"])
    model = MiniGPT(cfg)
    load_model(model, str(path))
    model.eval()
    return model, chars, actual


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p =argparse.ArgumentParser(description="Essayer le mini-GPT de la phase 1")
    p.add_argument("--prompt", help="Début de texte (sinon : mode interactif)")
    p.add_argument("--max-new-tokens", type=int, default=400)
    p.add_argument("--temperature", type=float, default=0.8, help="< 1 : prudent ; > 1 : créatif")
    p.add_argument("--top-k", type=int, default=20)
    p.add_argument("--seed", type=int)
    p.add_argument("--ckpt", type=Path, default=CKPT)
    args = p.parse_args()

    if not 1 <= args.max_new_tokens <= MAX_NEW_TOKENS_LIMIT:
        sys.exit(f"--max-new-tokens doit être entre 1 et {MAX_NEW_TOKENS_LIMIT}.")
    if not 0.05 <= args.temperature <= 2.0:
        sys.exit("--temperature doit être entre 0.05 et 2.0.")
    if args.seed is not None:
        torch.manual_seed(args.seed)

    model, chars, digest = load_checked(args.ckpt)
    stoi = {c: i for i, c in enumerate(chars)}
    n_params = sum(p.numel() for p in model.parameters())
    print(f"Modèle chargé : {n_params / 1e6:.2f} M paramètres | sha256 {digest[:16]}… vérifié\n")

    def run(prompt: str) -> None:
        removed = sorted({c for c in prompt if c not in stoi})
        clean = "".join(c for c in prompt if c in stoi) or "\n"
        if removed:
            print(f"[caractères inconnus du modèle retirés : {' '.join(removed)}]")
        print(clean, end="", flush=True)
        idx = torch.tensor([[stoi[c] for c in clean]])
        model.generate(idx, args.max_new_tokens, args.temperature, args.top_k,
                       on_token=lambda i: print(chars[i], end="", flush=True))
        print("\n")

    if args.prompt is not None:
        run(args.prompt)
        return

    print("Tapez un début de texte (ex. « ROMEO: » ou « To be »), Entrée pour générer. Ctrl+C pour quitter.\n")
    try:
        while True:
            run(input("> "))
    except (KeyboardInterrupt, EOFError):
        print("\nAu revoir.")


if __name__ == "__main__":
    main()
