"""Tokenizer BPE au niveau des octets (byte-level), codé à la main.

Principe :
1. Le texte est normalisé (Unicode NFC), puis **pré-découpé** en morceaux (mots, nombres,
   ponctuation, espaces) par une expression régulière. Les fusions ne franchissent jamais
   la frontière d'un morceau : « dog. » et « dog! » partagent ainsi le token « dog ».
2. Chaque morceau est converti en octets UTF-8 : le vocabulaire de base compte 256
   symboles, donc **tout** texte est encodable, sans token « inconnu ».
3. L'entraînement fusionne, à chaque étape, la paire de symboles voisins la plus fréquente
   et crée un nouveau token. L'ordre des fusions est le tokenizer.
4. L'encodage rejoue les fusions dans le même ordre. Le décodage concatène les octets.

Contrôles de sécurité :
- T-004 : `encode()` ne produit jamais de token spécial (voir `special_tokens.py`).
- T-015 : les morceaux trop longs sont coupés (`MAX_CHUNK_CHARS`), et le cache est borné.
  Une entrée géante sans espace ne fait donc pas exploser le temps de calcul.
- T-003 : normalisation NFC, pour qu'un même texte donne toujours les mêmes tokens.
- T-022 : le fichier du tokenizer est en JSON (pas de pickle), vérifié par SHA-256 et
  validé champ par champ au chargement.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from tokenizer.special_tokens import SPECIAL_TOKENS

# Inspiré du découpage de GPT-2, avec le module `re` standard :
# contractions anglaises, lettres (avec l'espace qui précède), nombres de 1 à 3 chiffres,
# ponctuation et symboles, puis les espaces. Chaque caractère tombe dans une des branches :
# le découpage ne perd rien (testé).
SPLIT_PATTERN = (
    r"'(?:[sdmt]|ll|ve|re)"
    r"| ?[^\W\d_]+"
    r"| ?\d{1,3}"
    r"| ?(?:[^\s\w]|_)+"
    r"|\s+(?!\S)"
    r"|\s+"
)
_SPLIT_RE = re.compile(SPLIT_PATTERN)

MAX_CHUNK_CHARS = 64  # T-015 : borne le coût de l'encodage d'un morceau
_CACHE_SIZE = 1 << 16  # T-015 : mémoire du cache bornée
_MAX_FILE_BYTES = 20 * 1024 * 1024
FORMAT_NAME = "secure-llm-bpe"
FORMAT_VERSION = 1


def normalize(text: str) -> str:
    """Forme NFC : « é » précomposé et « e » + accent combinant donnent les mêmes octets."""
    return unicodedata.normalize("NFC", text)


def pretokenize(text: str) -> list[str]:
    """Découpe le texte (déjà normalisé) en morceaux. `"".join(pretokenize(t)) == t`."""
    chunks = []
    for chunk in _SPLIT_RE.findall(text):
        for i in range(0, len(chunk), MAX_CHUNK_CHARS):
            chunks.append(chunk[i : i + MAX_CHUNK_CHARS])
    return chunks


def _merge(ids: list[int], pair: tuple[int, int], new_id: int) -> list[int]:
    """Remplace chaque occurrence de `pair` dans `ids` par `new_id` (de gauche à droite)."""
    out = []
    i = 0
    n = len(ids)
    while i < n:
        if i < n - 1 and ids[i] == pair[0] and ids[i + 1] == pair[1]:
            out.append(new_id)
            i += 2
        else:
            out.append(ids[i])
            i += 1
    return out


def _pairs(ids: list[int]) -> Counter[tuple[int, int]]:
    return Counter(zip(ids, ids[1:]))


class BPETokenizer:
    """Tokenizer entraîné : 256 octets, puis les fusions, puis les tokens spéciaux."""

    def __init__(
        self,
        merges: Iterable[tuple[int, int]],
        special_tokens: Iterable[str] = SPECIAL_TOKENS,
    ) -> None:
        self.merges: list[tuple[int, int]] = [(int(a), int(b)) for a, b in merges]
        self.ranks: dict[tuple[int, int], int] = {}
        self.vocab: list[bytes] = [bytes([i]) for i in range(256)]
        for i, (a, b) in enumerate(self.merges):
            new_id = 256 + i
            if not (0 <= a < new_id and 0 <= b < new_id):
                raise ValueError(f"Fusion n°{i} invalide : ({a}, {b})")
            if (a, b) in self.ranks:
                raise ValueError(f"Fusion n°{i} en double : ({a}, {b})")
            self.ranks[(a, b)] = new_id
            self.vocab.append(self.vocab[a] + self.vocab[b])

        self.special_tokens: tuple[str, ...] = tuple(special_tokens)
        if len(set(self.special_tokens)) != len(self.special_tokens):
            raise ValueError("Tokens spéciaux en double")
        first_special = 256 + len(self.merges)
        self._special_to_id = {s: first_special + i for i, s in enumerate(self.special_tokens)}
        self._id_to_special = {i: s for s, i in self._special_to_id.items()}

        self._encode_chunk = lru_cache(maxsize=_CACHE_SIZE)(self._encode_chunk_uncached)

    # --- Propriétés -------------------------------------------------------------------

    @property
    def vocab_size(self) -> int:
        return len(self.vocab) + len(self.special_tokens)

    def special_id(self, token: str) -> int:
        return self._special_to_id[token]

    def is_special(self, token_id: int) -> bool:
        return token_id in self._id_to_special

    # --- Entraînement -----------------------------------------------------------------

    @classmethod
    def train(
        cls,
        text: str,
        vocab_size: int,
        special_tokens: Iterable[str] = SPECIAL_TOKENS,
        verbose: bool = False,
    ) -> BPETokenizer:
        """Apprend les fusions sur `text` jusqu'à `vocab_size` tokens au total.

        Les morceaux identiques sont comptés une seule fois (avec leur fréquence), et le
        compte des paires est mis à jour seulement pour les morceaux touchés par une fusion :
        l'entraînement reste rapide même avec 16k tokens.
        S'arrête plus tôt si plus aucune paire n'apparaît au moins deux fois.
        """
        special_tokens = tuple(special_tokens)
        num_merges = vocab_size - 256 - len(special_tokens)
        if num_merges < 0:
            raise ValueError(f"vocab_size doit être au moins {256 + len(special_tokens)}")

        chunk_counts = Counter(pretokenize(normalize(text)))
        words: list[list[int]] = [list(c.encode("utf-8")) for c in chunk_counts]
        freqs: list[int] = list(chunk_counts.values())

        pair_counts: Counter[tuple[int, int]] = Counter()
        where: dict[tuple[int, int], set[int]] = {}
        for w, (ids, f) in enumerate(zip(words, freqs)):
            for p, c in _pairs(ids).items():
                pair_counts[p] += c * f
                where.setdefault(p, set()).add(w)

        # Tas « paresseux » : une entrée périmée (compte changé) est ignorée au dépilage.
        # Égalité de compte : la plus petite paire passe d'abord, donc résultat déterministe.
        heap = [(-c, p) for p, c in pair_counts.items()]
        heapq.heapify(heap)

        merges: list[tuple[int, int]] = []
        while len(merges) < num_merges and heap:
            neg, pair = heapq.heappop(heap)
            count = pair_counts.get(pair, 0)
            if count != -neg:
                continue
            if count < 2:
                break
            new_id = 256 + len(merges)
            merges.append(pair)

            changed: set[tuple[int, int]] = set()
            for w in list(where.get(pair, ())):
                old = words[w]
                new = _merge(old, pair, new_id)
                if len(new) == len(old):
                    continue
                f = freqs[w]
                old_pairs, new_pairs = _pairs(old), _pairs(new)
                for p, c in old_pairs.items():
                    pair_counts[p] -= c * f
                    changed.add(p)
                    if p not in new_pairs:
                        where[p].discard(w)
                for p, c in new_pairs.items():
                    pair_counts[p] += c * f
                    changed.add(p)
                    where.setdefault(p, set()).add(w)
                words[w] = new
            for p in changed:
                c = pair_counts[p]
                if c > 0:
                    heapq.heappush(heap, (-c, p))
                else:
                    del pair_counts[p]
                    where.pop(p, None)

            if verbose and len(merges) % 1000 == 0:
                print(f"  {len(merges)}/{num_merges} fusions")

        return cls(merges, special_tokens)

    # --- Encodage / décodage ----------------------------------------------------------

    def _encode_chunk_uncached(self, chunk: str) -> tuple[int, ...]:
        ids = list(chunk.encode("utf-8"))
        while len(ids) >= 2:
            # La fusion apprise le plus tôt (rang le plus bas) s'applique d'abord.
            pair = min(zip(ids, ids[1:]), key=lambda p: self.ranks.get(p, float("inf")))
            if pair not in self.ranks:
                break
            ids = _merge(ids, pair, self.ranks[pair])
        return tuple(ids)

    def encode(self, text: str) -> list[int]:
        """Encode du texte **non fiable** : ne produit jamais de token spécial (T-004)."""
        ids: list[int] = []
        for chunk in pretokenize(normalize(text)):
            ids.extend(self._encode_chunk(chunk))
        return ids

    def decode(self, ids: Iterable[int]) -> str:
        """Concatène les octets des tokens. Un découpage au milieu d'un caractère UTF-8
        (fréquent pendant la génération) donne le caractère de remplacement U+FFFD."""
        parts: list[bytes] = []
        n = len(self.vocab)
        for i in ids:
            if 0 <= i < n:
                parts.append(self.vocab[i])
            elif i in self._id_to_special:
                parts.append(self._id_to_special[i].encode("utf-8"))
            else:
                raise ValueError(f"Identifiant de token inconnu : {i}")
        return b"".join(parts).decode("utf-8", errors="replace")

    # --- Sauvegarde / chargement (T-022) ----------------------------------------------

    def save(self, path: Path) -> str:
        """Écrit le tokenizer en JSON et son empreinte dans `<nom>.sha256`. Renvoie le hash."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "pattern": SPLIT_PATTERN,
            "max_chunk_chars": MAX_CHUNK_CHARS,
            "normalization": "NFC",
            "special_tokens": list(self.special_tokens),
            "merges": [list(m) for m in self.merges],
        }
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        path.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        path.with_suffix(".sha256").write_text(f"{digest}  {path.name}\n", encoding="utf-8")
        return digest

    @classmethod
    def load(cls, path: Path) -> BPETokenizer:
        """Charge un tokenizer après vérification du SHA-256, puis valide chaque champ.

        Un fichier altéré, sans empreinte, trop gros ou incohérent est refusé.
        """
        path = Path(path)
        sha_file = path.with_suffix(".sha256")
        if not sha_file.exists():
            raise ValueError(f"Empreinte absente : {sha_file.name}. Refus de charger {path.name}.")
        if path.stat().st_size > _MAX_FILE_BYTES:
            raise ValueError(f"{path.name} : fichier trop gros pour un tokenizer")
        raw = path.read_bytes()
        expected = sha_file.read_text(encoding="utf-8").split()[0]
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected:
            raise ValueError(f"{path.name} : SHA-256 inattendu ({actual}). Fichier altéré ?")

        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Format de tokenizer invalide")
        checks = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "pattern": SPLIT_PATTERN,
            "max_chunk_chars": MAX_CHUNK_CHARS,
            "normalization": "NFC",
        }
        for key, value in checks.items():
            if data.get(key) != value:
                raise ValueError(f"Champ {key!r} incompatible avec ce code : {data.get(key)!r}")

        specials = data.get("special_tokens")
        if not (isinstance(specials, list) and all(isinstance(s, str) for s in specials)):
            raise ValueError("Champ 'special_tokens' invalide")
        merges = data.get("merges")
        if not (
            isinstance(merges, list)
            and all(
                isinstance(m, list)
                and len(m) == 2
                and all(isinstance(x, int) and not isinstance(x, bool) for x in m)
                for m in merges
            )
        ):
            raise ValueError("Champ 'merges' invalide")
        return cls([tuple(m) for m in merges], specials)
