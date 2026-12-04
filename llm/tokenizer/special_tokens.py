"""Tokens spéciaux du chat et construction d'une conversation en identifiants.

Menace T-004 (injection de tokens spéciaux) : un visiteur qui tape `<|system|>` ne doit
jamais produire le *vrai* token spécial. La règle appliquée ici :

- `BPETokenizer.encode()` ne produit **jamais** de token spécial : la chaîne `<|system|>`
  devient des tokens ordinaires (`<`, `|`, `system`…) ;
- seuls les rôles, posés par `encode_chat()`, produisent des identifiants spéciaux.
  Le texte des messages n'est jamais analysé pour y chercher des tokens spéciaux.

La structure de la conversation vient donc du code, jamais du texte.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tokenizer.bpe import BPETokenizer

SYSTEM = "<|system|>"
USER = "<|user|>"
ASSISTANT = "<|assistant|>"
END = "<|end|>"

# L'ordre fixe les identifiants : il ne doit pas changer pour un tokenizer déjà entraîné.
SPECIAL_TOKENS: tuple[str, ...] = (SYSTEM, USER, ASSISTANT, END)

ROLE_TOKENS: dict[str, str] = {"system": SYSTEM, "user": USER, "assistant": ASSISTANT}


def encode_chat(
    tok: BPETokenizer,
    messages: Iterable[Mapping[str, str]],
    add_generation_prompt: bool = True,
) -> list[int]:
    """Encode une conversation au format `<|role|>contenu<|end|>…`.

    Exemple pour [system, user] avec `add_generation_prompt=True` :
        <|system|>…<|end|><|user|>…<|end|><|assistant|>
    Le dernier `<|assistant|>` invite le modèle à écrire sa réponse.
    """
    ids: list[int] = []
    for msg in messages:
        role = msg.get("role")
        if role not in ROLE_TOKENS:
            raise ValueError(f"Rôle inconnu : {role!r} (attendu : {', '.join(ROLE_TOKENS)})")
        content = msg.get("content")
        if not isinstance(content, str):
            raise ValueError("Le contenu d'un message doit être une chaîne")
        ids.append(tok.special_id(ROLE_TOKENS[role]))
        ids.extend(tok.encode(content))  # jamais de token spécial ici (T-004)
        ids.append(tok.special_id(END))
    if add_generation_prompt:
        ids.append(tok.special_id(ASSISTANT))
    return ids
