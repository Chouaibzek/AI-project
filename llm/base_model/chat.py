"""Encodage sûr des conversations pour Qwen3 (menace T-004, ADR-0010).

Le problème, mesuré sur Qwen3-1.7B (voir tests/test_qwen_tokenizer.py) :
- par défaut, le tokenizer Hugging Face transforme le **texte** `<|im_start|>` tapé par un
  visiteur en **vrai token spécial** : il peut alors forger un faux message système ;
- `apply_chat_template()` assemble la conversation en texte, puis la tokenise : même faille ;
- l'option `split_special_tokens=True` ne suffit pas. Elle protège les tokens marqués
  « spéciaux », mais pas `<think>`, `</think>`, `<tool_call>`… que Qwen déclare comme
  tokens ajoutés ordinaires.

La solution, même principe que le tokenizer de la phase 2 :
- le texte non fiable est encodé par un tokenizer **sans aucun token ajouté**. Toute chaîne
  du type `<|im_start|>` ou `<think>` devient des tokens ordinaires ;
- les tokens de structure (`<|im_start|>`, `<|im_end|>`, `<think>`) sont posés par le code,
  jamais déduits du texte ;
- une vérification finale refuse tout identifiant de token ajouté dans le texte encodé
  (blocage par défaut si la première protection échouait).

Pour une conversation sans texte piégé, le résultat est identique, token pour token, à
`apply_chat_template(..., enable_thinking=False)` (testé).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from tokenizers import Tokenizer

from base_model.fetch import TOKENIZER_FILES, WEIGHTS_DIR, verify

ROLES = ("system", "user", "assistant")


class SafeChatEncoder:
    """Construit les identifiants d'une conversation Qwen3 sans injection de tokens."""

    def __init__(self, directory: Path = WEIGHTS_DIR, verify_hashes: bool = True) -> None:
        if verify_hashes:
            verify(directory, only=TOKENIZER_FILES)  # T-039 : tokenizer non altéré
        data = json.loads((directory / "tokenizer.json").read_text(encoding="utf-8"))

        self.added: dict[str, int] = {t["content"]: t["id"] for t in data["added_tokens"]}
        self.first_added_id = min(self.added.values())
        self.im_start = self.added["<|im_start|>"]
        self.im_end = self.added["<|im_end|>"]
        self.think_open = self.added["<think>"]
        self.think_close = self.added["</think>"]

        # Même normalisation, même découpage et même BPE, mais aucun token ajouté.
        data["added_tokens"] = []
        self._text = Tokenizer.from_str(json.dumps(data))

    def encode_text(self, text: str) -> list[int]:
        """Encode du texte **non fiable** : ne produit jamais de token ajouté (T-004)."""
        if not isinstance(text, str):
            raise ValueError("Le texte à encoder doit être une chaîne")
        ids = self._text.encode(text, add_special_tokens=False).ids
        if any(i >= self.first_added_id for i in ids):  # défense en profondeur
            raise ValueError("Token ajouté détecté dans du texte non fiable : refus")
        return ids

    def build(
        self,
        messages: Iterable[Mapping[str, str]],
        add_generation_prompt: bool = True,
    ) -> list[int]:
        """Format Qwen3, mode réflexion désactivé :

            <|im_start|>role\\ncontenu<|im_end|>\\n …
            <|im_start|>assistant\\n<think>\\n\\n</think>\\n\\n      (invite de génération)
        """
        ids: list[int] = []
        for msg in messages:
            role = msg.get("role")
            if role not in ROLES:
                raise ValueError(f"Rôle inconnu : {role!r} (attendu : {', '.join(ROLES)})")
            content = msg.get("content")
            if not isinstance(content, str):
                raise ValueError("Le contenu d'un message doit être une chaîne")
            ids.append(self.im_start)
            ids.extend(self.encode_text(f"{role}\n{content}"))
            ids.append(self.im_end)
            ids.extend(self.encode_text("\n"))
        if add_generation_prompt:
            ids.append(self.im_start)
            ids.extend(self.encode_text("assistant\n"))
            # Réflexion désactivée : bloc <think> vide, comme le template officiel.
            ids.append(self.think_open)
            ids.extend(self.encode_text("\n\n"))
            ids.append(self.think_close)
            ids.extend(self.encode_text("\n\n"))
        return ids
