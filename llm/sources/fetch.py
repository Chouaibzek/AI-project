"""Téléchargement vérifié des sources de cybersécurité (menace T-023, ADR-0013).

Depuis le dossier llm/ :

    .venv\\Scripts\\python -m sources.fetch                       # toutes les sources (~120 Mo)
    .venv\\Scripts\\python -m sources.fetch --only mitre-cwe      # une ou plusieurs sources
    .venv\\Scripts\\python -m sources.fetch --verify              # vérifie sans rien télécharger
    .venv\\Scripts\\python -m sources.fetch --pin [id ...]        # mainteneur : recalcule les empreintes

Contrôles :
- chaque source est **épinglée** : un hash de commit Git (immuable) pour GitHub, une URL qui
  contient le numéro de version pour MITRE et le NIST. Jamais `latest` ni une branche ;
- **SHA-256 de chaque fichier** comparé au manifeste versionné dans Git (`manifest.json`).
  Pour GitHub, l'empreinte est recoupée au moment de l'épinglage avec l'identifiant Git du
  fichier publié par l'API (deux canaux différents : l'API et le CDN `raw`) ;
- **HTTPS et liste blanche d'hôtes**, y compris pour les redirections : une redirection vers
  `http://` ou vers un autre domaine est refusée ;
- **taille bornée** pendant le téléchargement : on s'arrête dès que la taille attendue est
  dépassée, sans attendre la fin (un serveur hostile pourrait envoyer un flux infini, T-015) ;
- **chemins sûrs** : un chemin du manifeste ne peut pas sortir du dossier de données
  (`..`, chemin absolu, lecteur Windows). Le manifeste est versionné, mais on ne lui fait pas
  confiance aveuglément : une modification malveillante doit échouer ici, pas écrire ailleurs ;
- **archives zip** : le hash du zip est vérifié **avant** de l'ouvrir. On n'extrait que le
  membre nommé dans le manifeste, vers un nom choisi par nous (jamais le chemin écrit dans
  l'archive : pas de *zip slip*), avec un plafond de taille compté sur les octets réellement
  décompressés (l'en-tête du zip peut mentir : pas de *zip bomb*) ;
- un fichier inconnu dans le dossier d'une source est refusé : il pourrait être ingéré à
  notre insu.

Ces documents restent des **données non fiables** (T-005) : leur nettoyage se fait à
l'ingestion (phase 9). Ce module garantit seulement qu'ils sont ceux qu'on a relus.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

BASE_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = BASE_DIR / "manifest.json"
RAW_ROOT = BASE_DIR.parent / "data" / "raw" / "sources"  # non versionné (.gitignore)

# Hôtes autorisés pour les fichiers de données. Une source nouvelle = un hôte à ajouter ici,
# consciemment, dans une revue de code.
ALLOWED_HOSTS = frozenset({
    "raw.githubusercontent.com",
    "cwe.mitre.org",
    "capec.mitre.org",
    "nvlpubs.nist.gov",
})
API_HOSTS = frozenset({"api.github.com"})  # épinglage seulement, jamais pour les données

SOURCE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
PATH_PART = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.+-]*$")  # pas de « . » initial, pas de « .. »

PIN_MAX_SIZE = 500_000_000  # plafond à l'épinglage, quand la taille n'est pas encore connue
MAX_FILES_PER_SOURCE = 1000
CHUNK = 1 << 20
TIMEOUT = 60
USER_AGENT = "secure-llm-sources/0.1"


# --------------------------------------------------------------------------- validation


def check_url(url: str, hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    """Refuse toute URL qui n'est pas en HTTPS vers un hôte de la liste blanche."""
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError(f"URL refusée (HTTPS obligatoire) : {url}")
    # username/port : « https://raw.githubusercontent.com@evil.example/ » a pour hôte evil.example
    if parts.username or parts.password or parts.port is not None:
        raise ValueError(f"URL refusée (identifiants ou port) : {url}")
    if parts.hostname not in hosts:
        raise ValueError(f"URL refusée (hôte hors liste blanche) : {url}")
    return url


def check_relpath(relpath: str) -> PurePosixPath:
    """Un chemin du manifeste doit rester sous le dossier de la source."""
    p = PurePosixPath(relpath)
    # Forme canonique exigée (« a//b » ou « a/./b » refusés) : la clé du manifeste est
    # exactement le chemin vérifié, sans normalisation silencieuse.
    if not relpath or "\\" in relpath or p.is_absolute() or str(p) != relpath:
        raise ValueError(f"Chemin refusé : {relpath!r}")
    for part in p.parts:
        # La regex exclut « .. », « . », « C: », les noms cachés et les caractères spéciaux.
        if not PATH_PART.match(part):
            raise ValueError(f"Chemin refusé : {relpath!r}")
    return p


def github_raw_url(repo: str, commit: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"


def validate_source(sid: str, src: dict) -> None:
    if not SOURCE_ID.match(sid):
        raise ValueError(f"Identifiant de source invalide : {sid!r}")
    for key in ("title", "license", "attribution"):
        if not isinstance(src.get(key), str) or not src[key].strip():
            raise ValueError(f"{sid} : champ {key!r} manquant (licence et attribution obligatoires)")
    if not isinstance(src.get("commercial_use"), bool):
        raise ValueError(f"{sid} : 'commercial_use' doit être true ou false")

    spec = src["spec"]
    kind = spec.get("type")
    if kind == "github":
        if not REPO.match(spec["repo"]) or not COMMIT.match(spec["commit"]):
            raise ValueError(f"{sid} : dépôt invalide ou commit non épinglé (40 caractères hex)")
    elif kind in ("url", "zip"):
        check_url(spec["url"])
        if kind == "zip":
            check_relpath(spec["member"])
            if "/" in spec["member"]:
                raise ValueError(f"{sid} : le membre du zip doit être un nom de fichier simple")
            if not isinstance(spec.get("max_size"), int) or spec["max_size"] <= 0:
                raise ValueError(f"{sid} : 'max_size' obligatoire pour une archive")
    else:
        raise ValueError(f"{sid} : type de source inconnu {kind!r}")

    files = src.get("files", {})
    if len(files) > MAX_FILES_PER_SOURCE:
        raise ValueError(f"{sid} : trop de fichiers ({len(files)})")
    for relpath, f in files.items():
        check_relpath(relpath)
        if not re.fullmatch(r"[0-9a-f]{64}", f.get("sha256", "")):
            raise ValueError(f"{sid}/{relpath} : SHA-256 absent ou invalide")
        if not isinstance(f.get("size"), int) or f["size"] < 0:
            raise ValueError(f"{sid}/{relpath} : taille absente ou invalide")
        if "url" in f:
            check_url(f["url"])
            # L'URL est entièrement déterminée par la spec : le manifeste ne peut pas pointer
            # ailleurs que vers la version épinglée.
            expected = (
                github_raw_url(spec["repo"], spec["commit"], relpath)
                if kind == "github" else spec["url"]
            )
            if f["url"] != expected:
                raise ValueError(f"{sid}/{relpath} : URL différente de la version épinglée")
        elif "extract_from" in f:
            if kind != "zip" or relpath != spec["member"] or f["extract_from"] not in files:
                raise ValueError(f"{sid}/{relpath} : extraction incohérente avec la spec")
        else:
            raise ValueError(f"{sid}/{relpath} : ni 'url' ni 'extract_from'")


def load_manifest(path: Path = MANIFEST_PATH) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for sid, src in manifest["sources"].items():
        validate_source(sid, src)
    return manifest


# --------------------------------------------------------------------------- réseau et fichiers


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Les redirections passent par la même liste blanche que l'URL d'origine.

    Sans ce contrôle, une URL HTTPS valide pourrait rediriger vers http:// (lecture et
    modification en clair sur le réseau) ou vers un domaine quelconque.
    """

    hosts = ALLOWED_HOSTS | API_HOSTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        check_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# build_opener remplace le gestionnaire de redirection par défaut par notre sous-classe.
_OPENER = urllib.request.build_opener(_SafeRedirect)


def _open(url: str, hosts: frozenset[str] = ALLOWED_HOSTS):
    check_url(url, hosts)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return _OPENER.open(req, timeout=TIMEOUT)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def git_blob_sha1(path: Path) -> str:
    """Identifiant Git d'un fichier : sha1(« blob <taille>\\0 » + contenu)."""
    h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())  # noqa: S324 (format Git)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, max_size: int) -> str:
    """Télécharge vers `dest` en s'arrêtant dès que `max_size` est dépassé. Renvoie le SHA-256."""
    tmp = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    total = 0
    try:
        with _open(url) as resp, open(tmp, "wb") as out:
            for chunk in iter(lambda: resp.read(CHUNK), b""):
                total += len(chunk)
                if total > max_size:
                    raise ValueError(f"{url} : plus de {max_size} octets, téléchargement arrêté")
                h.update(chunk)
                out.write(chunk)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return h.hexdigest()


def extract_member(zip_path: Path, member: str, dest: Path, max_size: int) -> str:
    """Extrait un seul membre d'une archive, sans faire confiance à l'archive.

    - le nom de destination est `dest`, choisi par l'appelant : le chemin écrit dans
      l'archive (qui pourrait être « ../../x ») n'est jamais utilisé (zip slip) ;
    - la taille est vérifiée dans l'en-tête, **puis** comptée pendant la décompression,
      car l'en-tête est fourni par l'archive et peut mentir (zip bomb).
    """
    tmp = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    total = 0
    try:
        with zipfile.ZipFile(zip_path) as zf:
            try:
                info = zf.getinfo(member)
            except KeyError:
                raise ValueError(f"{zip_path.name} : membre {member!r} absent de l'archive") from None
            if info.flag_bits & 0x1:
                raise ValueError(f"{zip_path.name} : membre chiffré refusé")
            if info.file_size > max_size:
                raise ValueError(f"{zip_path.name} : {member} annonce {info.file_size} octets")
            with zf.open(info) as src, open(tmp, "wb") as out:
                for chunk in iter(lambda: src.read(CHUNK), b""):
                    total += len(chunk)
                    if total > max_size:
                        raise ValueError(f"{zip_path.name} : {member} dépasse {max_size} octets")
                    h.update(chunk)
                    out.write(chunk)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return h.hexdigest()


# --------------------------------------------------------------------------- vérification


def source_dir(sid: str, root: Path = RAW_ROOT) -> Path:
    if not SOURCE_ID.match(sid):
        raise ValueError(f"Identifiant de source invalide : {sid!r}")
    return root / sid


def verify_source(sid: str, src: dict, root: Path = RAW_ROOT) -> Path:
    """Vérifie une source téléchargée. Renvoie son dossier, à n'utiliser qu'après cet appel.

    Lève ValueError si un fichier manque, si une empreinte diffère, ou si un fichier
    inconnu se trouve dans le dossier.
    """
    base = source_dir(sid, root)
    files = src["files"]
    if not files:
        raise ValueError(f"{sid} : aucune empreinte dans le manifeste. Lancer --pin {sid}")
    for relpath, f in files.items():
        path = base / check_relpath(relpath)
        if not path.is_file():
            raise ValueError(f"{sid}/{relpath} absent. Lancer : python -m sources.fetch --only {sid}")
        actual = sha256_file(path)
        if actual != f["sha256"]:
            raise ValueError(f"{sid}/{relpath} : SHA-256 inattendu ({actual}). Fichier altéré ?")
    expected = {str(check_relpath(r)) for r in files}
    unexpected = sorted(
        p.relative_to(base).as_posix() for p in base.rglob("*")
        if p.is_file() and p.relative_to(base).as_posix() not in expected
    )
    if unexpected:
        raise ValueError(f"{sid} : fichiers inattendus {unexpected[:5]}")
    return base


def verified_dir(sid: str) -> Path:
    """Point d'entrée pour l'ingestion (phase 9) : le dossier d'une source, vérifié."""
    manifest = load_manifest()
    return verify_source(sid, manifest["sources"][sid])


# --------------------------------------------------------------------------- téléchargement


def fetch_source(sid: str, src: dict, root: Path = RAW_ROOT) -> None:
    base = source_dir(sid, root)
    files = src["files"]
    # D'abord les téléchargements, ensuite les extractions : le zip doit être vérifié
    # avant d'être ouvert.
    for relpath, f in sorted(files.items(), key=lambda kv: "extract_from" in kv[1]):
        dest = base / check_relpath(relpath)
        if dest.is_file() and sha256_file(dest) == f["sha256"]:
            continue
        if "url" in f:
            digest = download(f["url"], dest, max_size=f["size"])
        else:
            zip_path = base / check_relpath(f["extract_from"])
            if sha256_file(zip_path) != files[f["extract_from"]]["sha256"]:
                raise ValueError(f"{sid} : archive altérée, extraction refusée")
            digest = extract_member(zip_path, relpath, dest, max_size=f["size"])
        if digest != f["sha256"]:
            dest.unlink(missing_ok=True)
            raise ValueError(f"{sid}/{relpath} : SHA-256 inattendu ({digest}). Source modifiée ?")
    verify_source(sid, src, root)
    total = sum(f["size"] for f in files.values())
    print(f"  ok {sid} : {len(files)} fichier(s), {total / 1e6:,.1f} Mo")


# --------------------------------------------------------------------------- épinglage


def _github_tree(repo: str, commit: str) -> list[dict]:
    url = f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"
    with _open(url, API_HOSTS) as resp:
        tree = json.loads(resp.read(50_000_000))
    if tree.get("truncated"):
        raise ValueError(f"{repo} : arbre Git tronqué par l'API")
    return [e for e in tree["tree"] if e["type"] == "blob"]


def _matches(path: str, patterns: list[str]) -> bool:
    # Même profondeur exigée : « cheatsheets/*.md » ne descend pas dans les sous-dossiers.
    return any(
        fnmatch.fnmatchcase(path, pat) and path.count("/") == pat.count("/") for pat in patterns
    )


def pin_source(sid: str, src: dict, root: Path = RAW_ROOT) -> dict:
    """Mainteneur : télécharge la version épinglée et calcule les empreintes.

    C'est le moment de confiance (« trust on first use ») : relire un échantillon avant de
    committer le manifeste (procédure de llm/data/SOURCES.md).
    """
    spec = src["spec"]
    base = source_dir(sid, root)
    if base.exists():
        shutil.rmtree(base)  # dossier de données non versionné, entièrement reconstructible
    files: dict[str, dict] = {}

    if spec["type"] == "github":
        entries = [e for e in _github_tree(spec["repo"], spec["commit"])
                   if _matches(e["path"], spec["include"])]
        if not entries or len(entries) > MAX_FILES_PER_SOURCE:
            raise ValueError(f"{sid} : {len(entries)} fichier(s) sélectionné(s)")
        for e in sorted(entries, key=lambda e: e["path"]):
            rel = check_relpath(e["path"])
            url = github_raw_url(spec["repo"], spec["commit"], e["path"])
            dest = base / rel
            digest = download(url, dest, max_size=e["size"])
            # Recoupement : le CDN raw et l'API Git doivent servir le même contenu.
            if git_blob_sha1(dest) != e["sha"]:
                raise ValueError(f"{sid}/{e['path']} : contenu différent de l'objet Git {e['sha']}")
            files[e["path"]] = {"url": url, "sha256": digest, "size": dest.stat().st_size}
    else:
        name = PurePosixPath(urlsplit(spec["url"]).path).name
        dest = base / check_relpath(name)
        digest = download(spec["url"], dest, max_size=PIN_MAX_SIZE)
        files[name] = {"url": spec["url"], "sha256": digest, "size": dest.stat().st_size}
        if spec["type"] == "zip":
            member = spec["member"]
            out = base / check_relpath(member)
            digest = extract_member(dest, member, out, max_size=spec["max_size"])
            files[member] = {"extract_from": name, "sha256": digest, "size": out.stat().st_size}

    print(f"  épinglé {sid} : {len(files)} fichier(s)")
    return dict(sorted(files.items()))


def pin(only: list[str] | None = None) -> None:
    manifest = load_manifest()
    for sid in only or list(manifest["sources"]):
        manifest["sources"][sid]["files"] = pin_source(sid, manifest["sources"][sid])
        validate_source(sid, manifest["sources"][sid])  # avant d'écrire le manifeste
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("Manifeste écrit. Relire un échantillon de chaque source, puis committer.")


# --------------------------------------------------------------------------- CLI


def main() -> None:
    parser = argparse.ArgumentParser(description="Téléchargement vérifié des sources")
    parser.add_argument("--only", nargs="+", metavar="ID")
    parser.add_argument("--verify", action="store_true", help="vérifie sans télécharger")
    parser.add_argument("--pin", nargs="*", metavar="ID", help="mainteneur : recalcule")
    args = parser.parse_args()

    if args.pin is not None:
        pin(args.pin or None)
        return
    manifest = load_manifest()
    sids = args.only or list(manifest["sources"])
    unknown = set(sids) - set(manifest["sources"])
    if unknown:
        raise SystemExit(f"Sources inconnues : {sorted(unknown)}")
    for sid in sids:
        src = manifest["sources"][sid]
        if args.verify:
            verify_source(sid, src)
            print(f"  ok {sid}")
        else:
            fetch_source(sid, src)
    print(f"Vérifié : {len(sids)} source(s)")


if __name__ == "__main__":
    main()
