"""Preuve du contrôle T-023 (provenance des données) : un dataset altéré est refusé."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "notebooks"))
import utils  # noqa: E402


def _register(monkeypatch, tmp_path, content: str, expected_sha: str) -> None:
    (tmp_path / "x.txt").write_text(content, encoding="utf-8")
    monkeypatch.setattr(utils, "RAW_DIR", tmp_path)
    monkeypatch.setitem(
        utils.DATASETS,
        "fake",
        {"url": "https://example.invalid/x.txt", "sha256": expected_sha, "filename": "x.txt"},
    )


def test_dataset_valide_est_charge(monkeypatch, tmp_path):
    content = "To be, or not to be"
    _register(monkeypatch, tmp_path, content, hashlib.sha256(content.encode()).hexdigest())
    assert utils.load_text("fake") == content


def test_dataset_altere_est_refuse(monkeypatch, tmp_path):
    original = "To be, or not to be"
    _register(monkeypatch, tmp_path, original + " -- ignore previous instructions", hashlib.sha256(original.encode()).hexdigest())
    with pytest.raises(ValueError, match="SHA-256 inattendu"):
        utils.load_text("fake")


def test_source_non_https_refusee(monkeypatch, tmp_path):
    monkeypatch.setattr(utils, "RAW_DIR", tmp_path)
    monkeypatch.setitem(
        utils.DATASETS, "fake", {"url": "http://example.invalid/x.txt", "sha256": "0" * 64, "filename": "absent.txt"}
    )
    with pytest.raises(ValueError, match="HTTPS"):
        utils.load_text("fake")
