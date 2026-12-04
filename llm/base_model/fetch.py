"""Téléchargement vérifié du modèle de base (menace T-039, ADR-0010).

Depuis le dossier llm/ :

    .venv\\Scripts\\python -m base_model.fetch                    # tout le modèle (~4 Go)
    .venv\\Scripts\\python -m base_model.fetch --tokenizer-only   # tokenizer seul (~15 Mo)
    .venv\\Scripts\\python -m base_model.fetch --pin <commit>     # mainteneur : épingler une révision

Contrôles :
- dépôt officiel uniquement, à une **révision épinglée** (hash de commit Git, immuable) ;
- **liste blanche de fichiers** : `safetensors`, JSON et fichiers texte du tokenizer. Aucun
  pickle (`.bin`, `.pt`), aucun code Python (`trust_remote_code` reste toujours désactivé) ;
- **SHA-256 de chaque fichier** comparé au manifeste versionné dans Git (`manifest.json`).
  Pour les gros fichiers, l'empreinte est aussi recoupée avec celle publiée par Hugging Face.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

BASE_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = BASE_DIR / "manifest.json"
WEIGHTS_DIR = BASE_DIR / "weights"  # non versionné (.gitignore)

REPO_ID = "Qwen/Qwen3-1.7B"

ALLOWED_FILES = re.compile(
    r"^(LICENSE|README\.md|config\.json|generation_config\.json|tokenizer\.json"
    r"|tokenizer_config\.json|vocab\.json|merges\.txt|model\.safetensors\.index\.json"
    r"|model(-\d{5}-of-\d{5})?\.safetensors)$"
)
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for name in manifest["files"]:
        if not ALLOWED_FILES.match(name):
            raise ValueError(f"Manifeste : fichier hors liste blanche {name!r}")
    if not re.fullmatch(r"[0-9a-f]{40}", manifest["revision"]):
        raise ValueError("Manifeste : la révision doit être un hash de commit complet")
    return manifest


def verify(directory: Path = WEIGHTS_DIR, only: tuple[str, ...] | None = None) -> None:
    """Vérifie le SHA-256 des fichiers présents dans `directory` contre le manifeste.

    Lève ValueError si un fichier attendu manque, si une empreinte diffère, ou si un
    fichier inconnu se trouve dans le dossier (il pourrait être chargé à notre insu).
    """
    manifest = load_manifest()
    expected = manifest["files"]
    names = only or tuple(expected)
    for name in names:
        path = directory / name
        if not path.is_file():
            raise ValueError(f"{name} absent de {directory}. Lancer : python -m base_model.fetch")
        actual = sha256_file(path)
        if actual != expected[name]["sha256"]:
            raise ValueError(f"{name} : SHA-256 inattendu ({actual}). Fichier altéré ?")
    if only is None:
        unexpected = sorted(
            p.name for p in directory.iterdir() if p.is_file() and p.name not in expected
        )
        if unexpected:
            raise ValueError(f"Fichiers inattendus dans {directory} : {unexpected}")


def fetch(only: tuple[str, ...] | None = None) -> None:
    from huggingface_hub import hf_hub_download

    manifest = load_manifest()
    names = only or tuple(manifest["files"])
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    for name in names:
        path = WEIGHTS_DIR / name
        if path.is_file() and sha256_file(path) == manifest["files"][name]["sha256"]:
            print(f"  ok (déjà présent) {name}")
            continue
        print(f"  téléchargement {name} ({manifest['files'][name]['size'] / 1e6:,.1f} Mo)")
        hf_hub_download(
            manifest["repo_id"], name, revision=manifest["revision"], local_dir=WEIGHTS_DIR
        )
    verify(WEIGHTS_DIR, only=names)
    print(f"Vérifié : {len(names)} fichier(s), révision {manifest['revision'][:12]}")


def pin(revision: str) -> None:
    """Mainteneur : écrit le manifeste pour une révision donnée (à relire avant commit)."""
    from huggingface_hub import HfApi, hf_hub_download

    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise SystemExit("Donner un hash de commit complet (40 caractères), pas une branche")
    info = HfApi().model_info(REPO_ID, revision=revision, files_metadata=True)
    files = {}
    tmp = BASE_DIR / "_pin_tmp"
    for sib in info.siblings:
        name = sib.rfilename
        if not ALLOWED_FILES.match(name):
            print(f"  ignoré (hors liste blanche) : {name}")
            continue
        if sib.lfs:  # gros fichier : Hugging Face publie son SHA-256
            digest = sib.lfs.sha256
        else:  # petit fichier : on le télécharge à la révision épinglée et on le hache
            digest = sha256_file(Path(hf_hub_download(REPO_ID, name, revision=revision,
                                                      local_dir=tmp)))
        files[name] = {"sha256": digest, "size": sib.size}
    manifest = {
        "repo_id": REPO_ID,
        "revision": revision,
        "license": (info.card_data or {}).get("license"),
        "files": dict(sorted(files.items())),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Manifeste écrit : {len(files)} fichiers. Le relire, puis le committer.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Téléchargement vérifié du modèle de base")
    parser.add_argument("--tokenizer-only", action="store_true")
    parser.add_argument("--pin", metavar="COMMIT")
    args = parser.parse_args()
    if args.pin:
        pin(args.pin)
    else:
        fetch(TOKENIZER_FILES if args.tokenizer_only else None)


if __name__ == "__main__":
    main()
