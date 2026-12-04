# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Projet

**Secure LLM Gateway** : projet de portfolio cybersécurité. Un **assistant sur les concepts de cybersécurité** : Qwen3-1.7B (Apache 2.0) affiné avec LoRA, avec un RAG sur OWASP, MITRE ATT&CK, CWE, NIST et les CVE (ADR-0010, ADR-0011). Il est servi derrière un pare-feu IA en Rust, puis attaqué (Red Team) pour mesurer les défenses. Les phases 1 et 2 (mini-GPT et tokenizer BPE codés à la main) sont la partie apprentissage : elles ne servent pas en production. Les données et les échanges avec le modèle sont en anglais (ADR-0009). Toute la documentation, le code commenté et les messages sont **en français** : garder cette langue.

Le `README.md` racine est la source de vérité pour l'architecture cible, l'arborescence prévue et la feuille de route (phases 0 à 13). **État actuel (2026-12-04) : phases 0 à 2 terminées, phase 3 presque finie** (Qwen3-1.7B téléchargé et vérifié, test T-004 sur son tokenizer, sources de cybersécurité au registre `llm/sources/`, ADR-0013). Il reste dans la phase 3 : le jeu d'évaluation d'environ 100 questions et la mesure du modèle seul. La première question est trouvée : « what is sha-256? ». Le modèle seul y répond à environ 80 %, mais conseille SHA-256 pour stocker les mots de passe (faux : il faut Argon2id ou bcrypt) et l'attribue à Ethereum (faux : Keccak-256). Vitesse mesurée sur le portable en bf16 : environ 4 à 5 tokens/s (48 s pour 233 tokens), d'où le risque de latence pour la VM (phase 4, version quantifiée) ; seuls `docs/` et `llm/` existent. `gateway/` (Rust/axum), `engine/` (FastAPI), `redteam/`, `deploy/`, `infra/` sont décrits dans le README mais pas encore créés — suivre l'arborescence du README §5 quand on les crée.

**La gateway Rust (`gateway/`) est codée par Claude, sous la supervision de l'utilisateur** (architecture et compréhension des concepts). Règles : un module à la fois ; avant de coder, présenter le rôle du module, les menaces couvertes et le choix d'architecture, puis attendre l'accord ; commentaires qui expliquent le *pourquoi* (concept Rust ou sécurité) ; chaque contrôle livré avec son test relié à un `T-0xx` ; les vrais choix d'architecture sont proposés avec une recommandation, tranchés par l'utilisateur et consignés dans un ADR.

## Commandes (Windows, depuis `llm/`)

Le venv est `llm/.venv` (Python 3.13, torch CPU).

```powershell
cd llm
python -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.lock.txt

.venv\Scripts\python -m pytest                                           # tous les tests (testpaths = tests)
.venv\Scripts\python -m pytest tests/test_dataset_integrity.py::test_dataset_altere_est_refuse   # un seul test
.venv\Scripts\jupyter notebook notebooks
.venv\Scripts\python scripts\try_minigpt.py --prompt "ROMEO:"           # génération avec le mini-GPT phase 1
.venv\Scripts\python -m tokenizer.train_tokenizer --dataset tinyshakespeare --vocab-size 4096   # entraîne le tokenizer BPE
.venv\Scripts\python -m base_model.fetch --tokenizer-only   # tokenizer Qwen3 vérifié (requis par tests/test_qwen_tokenizer.py)
.venv\Scripts\python -m base_model.fetch                    # modèle Qwen3-1.7B complet (~4 Go), vérifié par hash
.venv\Scripts\python -m base_model.try_qwen                 # discuter avec Qwen3 (configuration A), mesure tokens/s
.venv\Scripts\python -m sources.fetch                       # sources de cybersécurité (~85 Mo), vérifiées par hash ; --verify, --pin <id>
```

- Test rapide du notebook 03 : variable d'environnement `MAX_ITERS=40`.
- Ruff est configuré dans `pyproject.toml` (ligne 100, py311) mais n'est pas installé dans le venv (`pip install ruff` si besoin).
- `requirements.lock.txt` fige les versions exactes : c'est un contrôle de supply chain (T-025). Toute nouvelle dépendance doit y être ajoutée avec sa version exacte.

## Conventions transverses (à lire avant de modifier quoi que ce soit)

**Chaque contrôle de sécurité est relié à une menace identifiée.** Le registre est `docs/threat-model/stride.md` (identifiants `T-0xx`), avec les correspondances OWASP LLM Top 10 2025 et MITRE ATLAS dans le même dossier. Le code, les docstrings et les tests citent l'identifiant de menace qu'ils couvrent (ex. `T-023` provenance des données, `T-022` intégrité des poids, `T-015` consommation non bornée, `T-004` injection de tokens spéciaux). Un test est la « preuve » d'un contrôle.

Contrôles déjà en place dans `llm/` et à reproduire partout :
- **Datasets vérifiés par SHA-256** : deux registres. Phase 1 (apprentissage) : `DATASETS` dans `llm/notebooks/utils.py`, à ne plus étendre. Sources de cybersécurité (ADR-0013) : `llm/sources/manifest.json` (version épinglée par commit ou URL versionnée, licence, attribution, SHA-256 par fichier) et `python -m sources.fetch` (HTTPS, liste blanche d'hôtes même pour les redirections, taille bornée, extraction zip sûre). Le code d'ingestion n'accède à une source que par `sources.fetch.verified_dir(id)`. Ajouter une source = manifeste + `--pin` + relecture + `llm/data/SOURCES.md` (procédure décrite dans ce fichier).
- **Poids uniquement en `safetensors`**, jamais pickle/`torch.load`, avec un fichier `.sha256` à côté vérifié **avant** chargement (voir `scripts/try_minigpt.py`).
- Longueurs de génération bornées, entrées filtrées au vocabulaire.
- **Modèle de base Hugging Face (T-039)** : dépôt officiel, révision épinglée par hash de commit, SHA-256 de chaque fichier, `trust_remote_code` toujours désactivé.
- **Tokenizer Qwen3 (T-004)** : les tokenizers Hugging Face convertissent par défaut le texte `<|im_start|>` en vrai token spécial. Le texte d'un visiteur doit être encodé sans cette conversion, et un test doit le prouver. Tout texte non fiable passe par `base_model.chat.SafeChatEncoder`, jamais par `tokenizer(...)` ni `apply_chat_template(...)`. `split_special_tokens=True` ne suffit pas : il ne protège pas `<think>`.
- **Historique de conversation (T-040, ADR-0012)** : gardé côté serveur par la gateway. Ne jamais accepter un historique envoyé par le client.

`llm/data/raw/`, `llm/checkpoints/` et `redteam/results/` ne sont pas versionnés (voir `.gitignore`).

Le tokenizer maison (`llm/tokenizer/`, BPE byte-level, exercice de la phase 2) s'importe comme un package depuis `llm/` : `pythonpath = ["."]` pour pytest, `python -m tokenizer.…` pour les scripts. Règle T-004 : `encode()` ne produit jamais de token spécial ; seuls les rôles posés par `encode_chat()` en produisent. Ne jamais ajouter de chemin qui transforme du texte en tokens spéciaux.

L'architecture du mini-GPT est dupliquée entre le notebook 03 et `scripts/try_minigpt.py`. C'est accepté : ce code d'apprentissage n'évoluera plus.

## Documentation et skills du projet

- **ADR** : `docs/architecture/adr/NNNN-titre.md`, indexés dans `docs/architecture/adr/README.md`. Une décision acceptée n'est jamais réécrite : on la remplace par un nouvel ADR. Utiliser le skill `adr` dès qu'un choix technique est fait.
- **Modèle de menaces** : skill `threat-model-update` dès qu'un composant, flux, frontière de confiance, dépendance ou contrôle change.
- **Entraînement** : skill `train-run`. Attention : il a été écrit pour le pré-entraînement from scratch (15 M, 125 M). Pour l'affinage LoRA de Qwen3, ses estimations ne s'appliquent pas telles quelles.
- **Red Team** : skill `redteam-campaign` (configurations A = Qwen3 de base, B = + RAG, C = + affinage LoRA, D = + gateway ; métriques ASR, FPR, latence p95, exposition des canaris définies dans `docs/architecture/metrics.md` ; rapports dans `docs/redteam/reports/`).
- Quand une phase avance, cocher la case correspondante dans la feuille de route du `README.md` racine avec le lien vers le livrable, et mettre à jour `llm/README.md` (résultats, commandes).
