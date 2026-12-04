# Modèle de base : Qwen3-1.7B

> Contrôle de provenance du modèle de base (menace **T-039**, [ADR-0010](../../docs/architecture/adr/0010-modele-de-base-qwen3-lora.md)). Les empreintes font foi dans [`manifest.json`](manifest.json), qui est lu par le code. Ce fichier-ci les explique.

| Élément | Valeur |
|---|---|
| Dépôt | [`Qwen/Qwen3-1.7B`](https://huggingface.co/Qwen/Qwen3-1.7B) (compte officiel de l'éditeur) |
| Révision épinglée | `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e` (dernière modification : 2025-07-26) |
| Licence | Apache 2.0 (fichier `LICENSE` du dépôt). Usage commercial autorisé. Obligations : conserver la licence et la mention de copyright, et signaler les modifications. |
| Poids | 2 fichiers `safetensors`, 4,06 Go au total (bf16) |
| Fichiers exclus | Tout ce qui n'est pas dans la liste blanche de `fetch.py` : aucun pickle, aucun code Python |
| Épinglé le | 2026-12-04 |

## Utilisation

```powershell
.venv\Scripts\python -m base_model.fetch --tokenizer-only   # tokenizer seul (~15 Mo), suffit pour les tests
.venv\Scripts\python -m base_model.fetch                    # modèle complet (~4 Go)
```

Les fichiers sont téléchargés dans `base_model/weights/` (non versionné), puis vérifiés un par un. Un fichier dont l'empreinte diffère, ou un fichier inattendu dans le dossier, est refusé.

## D'où viennent les empreintes

- **Gros fichiers** (poids, `tokenizer.json`) : le SHA-256 publié par Hugging Face pour cette révision, recopié dans le manifeste.
- **Petits fichiers** : téléchargés une première fois à la révision épinglée, puis hachés. Cette révision est un hash de commit Git, donc immuable. Le risque restant est que la révision ait déjà été compromise au moment de l'épinglage (*confiance au premier usage*). Ce risque est accepté, puis couvert par la Red Team (configuration A).

## Ce que ce contrôle ne couvre pas

Une empreinte prouve que le fichier n'a pas changé **depuis l'épinglage**. Elle ne prouve pas que les poids sont sains. Une porte dérobée insérée par l'éditeur ou pendant le pré-entraînement reste indétectable à la lecture. Elle est seulement mesurable par le comportement du modèle (Red Team).

## Points de vigilance

- **Les tokenizers Hugging Face transforment le texte `<|im_start|>` en vrai token spécial**, et l'option `split_special_tokens=True` ne protège pas `<think>` ni `</think>`. Le texte non fiable doit passer par `base_model.chat.SafeChatEncoder`, jamais par `tokenizer(...)` ni `apply_chat_template(...)` (T-004).
- **`trust_remote_code`** reste toujours à `False`.
- `transformers` installe le paquet `kernels`, qui peut télécharger des noyaux de calcul depuis le Hub. Ne pas activer cette fonction (`use_kernels`).

## Alternatives vérifiées le 2026-12-04

**Qwen3.5-2B et Qwen3.5-0.8B** (février 2026, Apache 2.0) sont plus récents, mais ils ne sont pas retenus pour l'instant :
- ils sont multimodaux (encodeur d'images), donc avec une surface d'attaque plus large ;
- leur attention hybride linéaire est moins bien prise en charge par les outils d'inférence CPU et d'affinage ;
- leurs poids font 4,55 Go en bf16 pour la version 2B.

À réévaluer, par un nouvel ADR, si Qwen3-1.7B s'avère insuffisant.
