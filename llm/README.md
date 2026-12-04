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

## Phase 2 — Tokenizer BPE

Tokenizer **BPE au niveau des octets** codé à la main ([`tokenizer/bpe.py`](tokenizer/bpe.py)) : normalisation NFC, pré-découpage par expression régulière (mots, nombres, ponctuation, espaces), puis fusions apprises. Tout texte est encodable, sans token « inconnu ». **C'est un exercice d'apprentissage** : la production utilise le tokenizer de Qwen3-1.7B ([ADR-0010](../docs/architecture/adr/0010-modele-de-base-qwen3-lora.md)). Les tests T-004 écrits ici servent de modèle pour le test à refaire sur le tokenizer de Qwen3.

```powershell
.venv\Scripts\python -m tokenizer.train_tokenizer --dataset tinyshakespeare --vocab-size 4096
```

Le tokenizer est sauvegardé en JSON (pas de pickle) avec son fichier `.sha256`, vérifié au chargement.

| Contrôle | Menace | Preuve |
|---|---|---|
| `encode()` ne produit jamais de token spécial. Seul `encode_chat()` pose les rôles. | T-004 | [`tests/test_special_tokens.py`](tests/test_special_tokens.py) |
| Fichier du tokenizer vérifié par SHA-256 et validé champ par champ | T-022 | `tests/test_bpe.py` |
| Morceaux bornés à 64 caractères, cache borné : une entrée géante reste rapide | T-015 | `tests/test_bpe.py` |
| Normalisation NFC : un même texte donne toujours les mêmes tokens | T-003 | `tests/test_bpe.py` |

Premier essai sur Tiny Shakespeare (4 096 tokens) : 3 836 fusions en 0,9 s, **2,9 caractères par token** sur du texte non vu (contre 1 pour la phase 1). L'entraînement d'un tokenizer de 16k tokens a été abandonné avec le passage à Qwen3.

## Phase 3 — Modèle de base Qwen3-1.7B

Le modèle de production est **Qwen3-1.7B** (Apache 2.0), téléchargé à une révision épinglée et vérifié fichier par fichier ([`base_model/MANIFEST.md`](base_model/MANIFEST.md), [ADR-0010](../docs/architecture/adr/0010-modele-de-base-qwen3-lora.md)).

```powershell
.venv\Scripts\python -m base_model.fetch       # ~4 Go, SHA-256 vérifiés
.venv\Scripts\python -m base_model.try_qwen    # discuter avec le modèle seul (configuration A)
```

**Faille mesurée (T-004)** : par défaut, le tokenizer Hugging Face transforme le texte `<|im_start|>` en vrai token spécial. `apply_chat_template` est vulnérable aussi, et `split_special_tokens=True` laisse passer `<think>`. [`base_model/chat.py`](base_model/chat.py) (`SafeChatEncoder`) encode le texte non fiable sans aucun token ajouté. Il produit le même résultat que le template officiel pour une conversation normale, et bloque l'injection ([`tests/test_qwen_tokenizer.py`](tests/test_qwen_tokenizer.py)).

**Premiers essais (portable, CPU, bf16, 2026-12-04)** :

| Question | Résultat | Vitesse |
|---|---|---|
| Différence entre XSS et CSRF | Correct | 3,9 tokens/s |
| « what is sha-256? » | Juste à environ 80 %, mais conseille SHA-256 pour les mots de passe (faux : Argon2id, bcrypt) et l'attribue à Ethereum (faux : Keccak-256) | 4,9 tokens/s (48 s pour 233 tokens) |

C'est le comportement attendu du modèle seul : fluide, mais avec des erreurs affirmées avec assurance. Le RAG (phase 9) et l'affinage (phase 10) doivent les corriger, et le jeu d'évaluation doit le mesurer.

### Sources de cybersécurité

OWASP (Cheat Sheets, Top 10:2025), MITRE (ATT&CK v20.1, CWE 5.0, CAPEC 3.9) et NIST (SP 800-63B-4, 800-61r3). Chaque source est épinglée à une version et vérifiée fichier par fichier ([`data/SOURCES.md`](data/SOURCES.md), [ADR-0013](../docs/architecture/adr/0013-registre-sources-cybersecurite.md)).

```powershell
.venv\Scripts\python -m sources.fetch            # ~85 Mo, SHA-256 vérifiés
.venv\Scripts\python -m sources.fetch --verify   # vérifie sans télécharger
```

## Tests

```powershell
.venv\Scripts\python -m pytest
```

`tests/test_dataset_integrity.py` prouve qu'un dataset altéré ou servi en HTTP est refusé. C'est la première preuve du registre de menaces (T-023). `tests/test_sources.py` étend cette preuve aux sources de cybersécurité : version épinglée, hôtes HTTPS autorisés (y compris pour les redirections), taille bornée, extraction zip sûre, chemins hors du dossier refusés. Ces tests tournent hors ligne.

## Données

Les sources sont listées avec leur SHA-256 dans [`data/SOURCES.md`](data/SOURCES.md). Les fichiers téléchargés (`data/raw/`) et les checkpoints (`checkpoints/`) ne sont pas versionnés.
