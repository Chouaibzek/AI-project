# `llm/` — LLM éducatif entraîné from scratch

Partie **Python** du projet : tout le cycle de vie du modèle (fondamentaux, tokenizer, entraînement, évaluation, export). Le pare-feu IA en **Rust** est dans un dossier séparé (`gateway/`), et le service d'inférence dans `engine/`.

## Installation (Windows, PowerShell)

```powershell
cd llm
python -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.lock.txt
```

`requirements.lock.txt` fige les versions exactes testées : c'est un contrôle de la chaîne d'approvisionnement (menace T-025).

## Phase 1 — Fondamentaux (notebooks)

```powershell
.venv\Scripts\jupyter notebook notebooks
```

| Notebook | Contenu | Point sécurité |
|---|---|---|
| [`01_bigram_backprop.ipynb`](notebooks/01_bigram_backprop.ipynb) | Tokenizer par caractère, bigramme par comptage, loss et perplexité, **autograd scalaire codé à la main**, gradient de la cross-entropy vérifié contre PyTorch | Dataset vérifié par SHA-256 (T-023) ; un LLM ne distingue pas instruction et donnée |
| [`02_self_attention.ipynb`](notebooks/02_self_attention.ipynb) | De la moyenne naïve à la **self-attention multi-tête**, rôle de √d, comparaison avec `F.scaled_dot_product_attention` | L'attention ne connaît pas la provenance des tokens : racine de l'injection de prompt (T-001, T-005) |
| [`03_mini_gpt.ipynb`](notebooks/03_mini_gpt.ipynb) | **Mini-GPT** (~0,8 M de paramètres) par caractère, entraîné sur CPU, génération avec température et top-k | **Démonstration du danger de pickle**, sauvegarde `safetensors` et SHA-256 (T-022) |

Pour un test rapide du notebook 03 : définir la variable d'environnement `MAX_ITERS=40`.

### Résultats (CPU, 2026-12-04)

| Modèle | Paramètres | Loss val | Perplexité val | Durée |
|---|---|---|---|---|
| Bigramme (comptage) | 4 225 | 2,45 | 11,6 | instantané |
| **Mini-GPT** (4 couches, 4 têtes, d=128, contexte 64) | 0,81 M | **1,75** | **5,8** | 7 min (2 000 pas) |

Extrait généré (entrée : `JULIET:`) :

```
JULIET:
Go the bust of her the boat good hath did him,
Bear save at my lord, I the hands bear
In hange himself the hour weach and so in thee own

LADY ANGHAM:
Mas, man's heartand say that we provost your cape!
```

Le modèle a appris la forme d'une pièce (personnages, répliques, vers, ponctuation) et de nombreux mots anglais, mais pas le sens.

### Essayer le modèle

```powershell
.venv\Scripts\python scripts\try_minigpt.py                    # mode interactif
.venv\Scripts\python scripts\try_minigpt.py --prompt "ROMEO:"  # une génération
```

Le script vérifie l'empreinte SHA-256 du fichier de poids avant de le charger, n'accepte que `safetensors` et borne la longueur de génération.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

`tests/test_dataset_integrity.py` prouve qu'un dataset altéré ou servi en HTTP est refusé. C'est la première preuve du registre de menaces (T-023).

## Données

Les sources sont listées avec leur SHA-256 dans [`data/SOURCES.md`](data/SOURCES.md). Les fichiers téléchargés (`data/raw/`) et les checkpoints (`checkpoints/`) ne sont pas versionnés.
