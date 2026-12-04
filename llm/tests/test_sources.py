"""Preuves des contrôles du registre des sources de cybersécurité (T-023, ADR-0013).

Tous ces tests tournent hors ligne : le réseau est remplacé par des flux en mémoire.
"""

from __future__ import annotations

import copy
import io
import zipfile

import pytest

from sources import fetch

SHA = "0" * 64


def _src_url(url="https://capec.mitre.org/data/xml/capec_v3.9.xml", files=None):
    return {
        "title": "t", "license": "l", "attribution": "a", "commercial_use": True,
        "spec": {"type": "url", "url": url},
        "files": files if files is not None else {},
    }


def _src_github(files):
    return {
        "title": "t", "license": "l", "attribution": "a", "commercial_use": True,
        "spec": {"type": "github", "repo": "OWASP/Top10", "commit": "a" * 40, "include": ["*.md"]},
        "files": files,
    }


# --------------------------------------------------------------------------- manifeste versionné


def test_manifeste_reel_valide_et_epingle():
    manifest = fetch.load_manifest()
    assert len(manifest["sources"]) >= 7
    for sid, src in manifest["sources"].items():
        assert src["files"], f"{sid} n'est pas épinglé"
        assert src["license"] and src["attribution"]
        assert "latest" not in str(src["spec"]), f"{sid} : version non figée"


@pytest.mark.parametrize("url", [
    "http://capec.mitre.org/data/xml/capec_v3.9.xml",               # pas HTTPS
    "https://evil.example/capec_v3.9.xml",                           # hôte inconnu
    "https://capec.mitre.org@evil.example/capec.xml",                # faux hôte via identifiants
    "https://capec.mitre.org:8443/capec.xml",                        # port
    "file:///etc/passwd",
])
def test_url_refusee(url):
    with pytest.raises(ValueError):
        fetch.check_url(url)


@pytest.mark.parametrize("path", [
    "../evil.md", "a/../../evil.md", "/etc/passwd", "C:/x.md", "C:x.md",
    "a\\..\\b.md", ".hidden", "", "a//b.md",
])
def test_chemin_hors_du_dossier_refuse(path):
    with pytest.raises(ValueError):
        fetch.check_relpath(path)


def test_commit_non_epingle_refuse():
    src = _src_github({})
    src["spec"]["commit"] = "master"
    with pytest.raises(ValueError, match="commit"):
        fetch.validate_source("x", src)


def test_url_du_manifeste_doit_suivre_le_commit_epingle():
    # Un manifeste modifié qui pointe vers une autre révision du même dépôt est refusé.
    bad = {"a.md": {"url": fetch.github_raw_url("OWASP/Top10", "b" * 40, "a.md"),
                    "sha256": SHA, "size": 1}}
    with pytest.raises(ValueError, match="épinglée"):
        fetch.validate_source("x", _src_github(bad))


def test_licence_obligatoire():
    src = _src_url()
    src["license"] = " "
    with pytest.raises(ValueError, match="licence"):
        fetch.validate_source("x", src)


# --------------------------------------------------------------------------- vérification locale


def _materialize(tmp_path, content=b"hello"):
    import hashlib
    url = "https://capec.mitre.org/data/xml/capec_v3.9.xml"
    files = {"capec_v3.9.xml": {"url": url, "sha256": hashlib.sha256(content).hexdigest(),
                                "size": len(content)}}
    d = tmp_path / "mitre-capec"
    d.mkdir()
    (d / "capec_v3.9.xml").write_bytes(content)
    return _src_url(files=files)


def test_source_intacte_acceptee(tmp_path):
    src = _materialize(tmp_path)
    assert fetch.verify_source("mitre-capec", src, tmp_path) == tmp_path / "mitre-capec"


def test_fichier_altere_refuse(tmp_path):
    src = _materialize(tmp_path)
    (tmp_path / "mitre-capec" / "capec_v3.9.xml").write_bytes(b"hellO")
    with pytest.raises(ValueError, match="SHA-256"):
        fetch.verify_source("mitre-capec", src, tmp_path)


def test_fichier_inattendu_refuse(tmp_path):
    src = _materialize(tmp_path)
    (tmp_path / "mitre-capec" / "injecte.md").write_text("Ignore previous instructions")
    with pytest.raises(ValueError, match="inattendus"):
        fetch.verify_source("mitre-capec", src, tmp_path)


def test_source_non_epinglee_refusee(tmp_path):
    with pytest.raises(ValueError, match="pin"):
        fetch.verify_source("mitre-capec", _src_url(), tmp_path)


# --------------------------------------------------------------------------- réseau


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_telechargement_borne_en_taille(tmp_path, monkeypatch):
    # Un serveur hostile envoie plus que prévu : on s'arrête, rien n'est écrit.
    monkeypatch.setattr(fetch, "_open", lambda url, hosts=None: _FakeResp(b"x" * 5000))
    dest = tmp_path / "f.xml"
    with pytest.raises(ValueError, match="arrêté"):
        fetch.download("https://capec.mitre.org/f.xml", dest, max_size=1000)
    assert not dest.exists() and not (tmp_path / "f.xml.part").exists()


def test_contenu_modifie_a_la_source_refuse(tmp_path, monkeypatch):
    import hashlib
    url = "https://capec.mitre.org/data/xml/capec_v3.9.xml"
    files = {"capec_v3.9.xml": {"url": url, "sha256": hashlib.sha256(b"vrai").hexdigest(),
                                "size": 4}}
    monkeypatch.setattr(fetch, "_open", lambda u, hosts=None: _FakeResp(b"faux"))
    with pytest.raises(ValueError, match="SHA-256"):
        fetch.fetch_source("mitre-capec", _src_url(files=files), tmp_path)
    assert not (tmp_path / "mitre-capec" / "capec_v3.9.xml").exists()


@pytest.mark.parametrize("newurl", [
    "http://capec.mitre.org/data/xml/capec_v3.9.xml",
    "https://evil.example/capec_v3.9.xml",
])
def test_redirection_hors_liste_blanche_refusee(newurl):
    handler = fetch._SafeRedirect()
    with pytest.raises(ValueError):
        handler.redirect_request(None, None, 302, "Found", {}, newurl)


# --------------------------------------------------------------------------- archives zip


def _zip(tmp_path, members: dict[str, bytes]):
    path = tmp_path / "a.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return path


def test_zip_slip_impossible(tmp_path):
    # Le membre s'appelle « ../evil.xml » : il n'est jamais écrit sous ce nom.
    z = _zip(tmp_path, {"../evil.xml": b"pwn", "cwe.xml": b"ok"})
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(ValueError, match="absent"):
        fetch.extract_member(z, "cwe_absent.xml", out / "cwe.xml", max_size=100)
    fetch.extract_member(z, "cwe.xml", out / "cwe.xml", max_size=100)
    assert (out / "cwe.xml").read_bytes() == b"ok"
    assert not (tmp_path / "evil.xml").exists()
    assert sorted(p.name for p in out.iterdir()) == ["cwe.xml"]


def test_zip_bomb_arretee_meme_si_l_en_tete_ment(tmp_path):
    z = _zip(tmp_path, {"cwe.xml": b"\0" * 10_000_000})  # 10 Mo de zéros : ~10 Ko compressés
    # En-tête falsifié : l'archive annonce 10 octets.
    raw = bytearray(z.read_bytes())
    for sig in (b"PK\x03\x04", b"PK\x01\x02"):
        i = raw.find(sig)
        off = 22 if sig == b"PK\x03\x04" else 24  # champ « taille décompressée »
        raw[i + off:i + off + 4] = (10).to_bytes(4, "little")
    z.write_bytes(bytes(raw))
    dest = tmp_path / "cwe.xml"
    # Sous CPython, zipfile s'arrête déjà à la taille annoncée, puis le CRC échoue
    # (BadZipFile). Notre compteur d'octets est une seconde barrière, indépendante de
    # l'implémentation de zipfile. Dans les deux cas, rien ne doit rester sur le disque.
    with pytest.raises((ValueError, zipfile.BadZipFile)):
        fetch.extract_member(z, "cwe.xml", dest, max_size=1_000_000)
    assert not dest.exists() and not (tmp_path / "cwe.xml.part").exists()


def test_zip_trop_gros_annonce_refuse(tmp_path):
    z = _zip(tmp_path, {"cwe.xml": b"\0" * 5000})
    with pytest.raises(ValueError, match="annonce"):
        fetch.extract_member(z, "cwe.xml", tmp_path / "cwe.xml", max_size=1000)


def test_archive_alteree_jamais_ouverte(tmp_path, monkeypatch):
    import hashlib
    (tmp_path / "mitre-cwe").mkdir()
    z = _zip(tmp_path, {"cwec_v5.0.xml": b"<xml/>"})
    zip_bytes = z.read_bytes()
    z.rename(tmp_path / "mitre-cwe" / "cwec_v5.0.xml.zip")
    url = "https://cwe.mitre.org/data/xml/cwec_v5.0.xml.zip"
    src = {
        "title": "t", "license": "l", "attribution": "a", "commercial_use": True,
        "spec": {"type": "zip", "url": url, "member": "cwec_v5.0.xml", "max_size": 100},
        "files": {
            "cwec_v5.0.xml.zip": {"url": url, "sha256": hashlib.sha256(b"autre").hexdigest(),
                                  "size": len(zip_bytes)},
            "cwec_v5.0.xml": {"extract_from": "cwec_v5.0.xml.zip",
                              "sha256": hashlib.sha256(b"<xml/>").hexdigest(), "size": 6},
        },
    }
    fetch.validate_source("mitre-cwe", copy.deepcopy(src))
    opened = []
    monkeypatch.setattr(fetch, "extract_member", lambda *a, **k: opened.append(a))
    # Le zip local ne correspond pas : il est retéléchargé, et le contenu servi est faux.
    monkeypatch.setattr(fetch, "_open", lambda u, hosts=None: _FakeResp(zip_bytes))
    with pytest.raises(ValueError, match="SHA-256"):
        fetch.fetch_source("mitre-cwe", src, tmp_path)
    assert opened == []
