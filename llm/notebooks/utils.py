"""Utilitaires partagés par les notebooks de la phase 1.

Contrôle de sécurité appliqué dès le début : tout dataset est **vérifié par son SHA-256**
avant usage (provenance des données, menace T-023). Un fichier altéré est refusé.
"""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

LLM_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = LLM_ROOT / "data" / "raw"

# Registre des datasets : toute nouvelle source doit aussi être ajoutée à llm/data/SOURCES.md
DATASETS: dict[str, dict[str, str]] = {
    "tinyshakespeare": {
        "url": "https://raw.githubusercontent.com/karpathy/char-rnn/master/data/tinyshakespeare/input.txt",
        "sha256": "86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed",
        "filename": "tinyshakespeare.txt",
    },
}


def sha256_file(path: Path) -> str:
    """SHA-256 d'un fichier, lu par blocs (fonctionne aussi pour les gros fichiers)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_text(name: str) -> str:
    """Retourne le texte d'un dataset enregistré, téléchargé si besoin, après vérification du hash."""
    spec = DATASETS[name]
    path = RAW_DIR / spec["filename"]

    if not path.exists():
        if not spec["url"].startswith("https://"):
            raise ValueError(f"{name} : seules les sources HTTPS sont acceptées")
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(spec["url"], tmp)
        tmp.replace(path)

    digest = sha256_file(path)
    if digest != spec["sha256"]:
        raise ValueError(
            f"{name} : SHA-256 inattendu ({digest}). Fichier altéré ou source modifiée : "
            "supprime-le et vérifie la provenance avant de mettre à jour le registre."
        )
    return path.read_text(encoding="utf-8")
