# Secure LLM Gateway — Chatbot IA sécurisé de bout en bout

> Projet de portfolio (Master Cybersécurité → Architecte Sécurité).
> Spécialiser un **petit LLM open-source** (Qwen3-1.7B, affiné avec LoRA) en **assistant sur les concepts de cybersécurité**, l'exposer sur un site portfolio derrière un **pare-feu IA écrit en Rust**, le déployer sur le cloud de façon économique, puis **l'attaquer (Red Teaming)** pour mesurer l'efficacité des défenses.

**Statut :** 🟡 Phases 0 à 2 terminées (architecture, modèle de menaces, fondamentaux du LLM, tokenizer BPE). Phase 3 en cours : modèle de base Qwen3-1.7B vérifié, sources de cybersécurité au registre. Prochaine étape : jeu d'évaluation d'environ 100 questions.

---

## Sommaire

1. [Objectifs](#1-objectifs)
2. [Architecture](#2-architecture)
3. [Analyse critique : forces et risques](#3-analyse-critique--forces-et-risques)
4. [Le modèle : Qwen3-1.7B spécialisé en cybersécurité](#4-le-modèle--qwen3-17b-spécialisé-en-cybersécurité)
5. [Arborescence du dépôt](#5-arborescence-du-dépôt)
6. [Stack technique](#6-stack-technique)
7. [Feuille de route](#7-feuille-de-route)
8. [Stratégie Red Team et métriques](#8-stratégie-red-team-et-métriques)
9. [FinOps](#9-finops)
10. [Décisions ouvertes](#10-décisions-ouvertes)
11. [Références](#11-références)

---

## 1. Objectifs

- **Éducatif :** comprendre un LLM de bout en bout : les fondamentaux codés à la main (bigramme, attention, mini-GPT, tokenizer BPE), puis l'affinage (LoRA), l'alignement, l'inférence et le RAG sur un vrai modèle.
- **Sécurité :** appliquer la défense en profondeur à une application LLM, en suivant l'OWASP Top 10 for LLM Applications et MITRE ATLAS.
- **Mesurable :** chaque contrôle de sécurité est évalué par des attaques (garak, PyRIT, promptfoo), avec des métriques chiffrées avant et après.
- **Économique :** affiner sur un GPU gratuit (Kaggle, Colab), servir sur une petite VM CPU, avec des coûts maîtrisés.

Le modèle n'a pas vocation à rivaliser avec les géants de la tech. Il doit simplement **répondre de façon fiable** sur un périmètre ciblé : les concepts de cybersécurité (et le portfolio), avec ses sources.

---

## 2. Architecture

```mermaid
flowchart TB
    U[Visiteur] --> CF[Cloudflare<br/>WAF / DDoS / Turnstile]
    CF -->|443 - NSG : IP Cloudflare uniquement| GW

    subgraph VM[VM Azure]
        subgraph EDGE[net_edge]
            GW[ai-gateway - Rust<br/>Auth · Rate limit · Guard entrée · DLP sortie]
        end
        subgraph INT[net_internal - internal: true, aucune sortie Internet]
            EN[ai-engine - FastAPI<br/>Inférence Qwen3 affiné + RAG]
            VS[(Index RAG<br/>BM25 / embeddings)]
            EN --> VS
        end
        subgraph OBS[net_obs]
            AL[Grafana Alloy] --> LO[Loki] --> GR[Grafana]
        end
        GW -->|HMAC / mTLS| EN
        GW -. logs .-> AL
        EN -. logs .-> AL
    end

    ADMIN[Admin] -->|Tailscale| GR
```

| Composant | Rôle |
|---|---|
| **Cloudflare** (gratuit) | Protection DDoS et WAF, captcha Turnstile. L'origine n'accepte que les IP Cloudflare. |
| **ai-gateway** (Rust) | **Seul point d'entrée applicatif.** Authentification (jeton de session anonyme), **mémoire de conversation bornée** (ADR-0012), rate limiting, normalisation et détection en entrée (prompt injection, jailbreak, tokens spéciaux), filtrage en sortie (DLP, canaris, toxicité). Bloque par défaut en cas d'erreur (fail-closed). |
| **ai-engine** (Python/FastAPI) | Sert **Qwen3-1.7B affiné** (quantifié, CPU), avec cache KV, échantillonnage et RAG. Isolé sur un réseau interne sans accès Internet. Vérifie la signature des appels de la gateway. |
| **Observabilité** | Logs JSON (données personnelles masquées), métriques Prometheus, tableaux de bord et alertes Grafana. |
| **Affinage** (hors production) | Affinage LoRA sur GPU gratuit (Kaggle, Colab). Modèle de base épinglé par révision et vérifié par hash. Seuls les poids vérifiés par hash sont déployés. |

---

## 3. Analyse critique : forces et risques

### Points forts
- Un seul point d'étranglement : une surface d'attaque réduite et un point unique d'observation.
- Défense en profondeur : Cloudflare, puis la gateway, puis l'isolation réseau, puis l'alignement du modèle.
- Rust côté Internet : sûreté mémoire pour le composant le plus exposé.
- Modèle open-source épinglé et affiné par nos soins : on maîtrise l'affinage, le RAG et l'inférence. Le pré-entraînement, lui, est opaque : il est compensé par la Red Team (ADR-0010).
- Boucle Red Team intégrée : les défenses sont **prouvées**, pas seulement affirmées.

### Risques et contrôles

| # | Risque | Contrôle prévu |
|---|---|---|
| 1 | Détecter les injections par regex est trop facile à contourner (encodage, homoglyphes, autre langue, découpage du texte). | Pipeline en trois couches : normalisation Unicode NFKC et décodage (base64, hex), puis règles simples (`aho-corasick`, `RegexSet`), puis un **classifieur ONNX** dans le proxy (`ort`), par exemple Prompt-Guard ou deberta-v3-prompt-injection. |
| 2 | **Injection indirecte via le RAG** : le proxy ne voit pas les documents retrouvés. | Nettoyage des documents à l'ingestion, séparation stricte instructions/données dans le prompt, **canary tokens** détectés en sortie. |
| 3 | Le streaming complique le filtrage en sortie. | Analyse sur une fenêtre glissante avec mise en tampon partielle, ou pas de streaming dans le MVP. Bloquer par défaut en cas d'erreur. |
| 4 | Les visiteurs n'ont pas de compte. | JWT anonyme de 15 min après validation Turnstile. Limites par IP, par session et en **budget de tokens générés**. |
| 5 | Sur une seule VM, une compromission de l'hôte donne accès à tout. | Réseau `internal: true`, conteneurs non-root, système de fichiers `read_only`, `cap_drop: ALL`, `no-new-privileges`, seccomp, limites CPU et mémoire. Authentification HMAC ou mTLS entre services. |
| 6 | **Injection de tokens spéciaux** (`<\|im_start\|>` tapé par l'utilisateur). Les tokenizers Hugging Face les convertissent par défaut. | Les tokens spéciaux sont interdits dans le texte utilisateur à l'encodage (option désactivée et testée), et retirés en amont par la gateway. |
| 7 | **Empoisonnement des données d'entraînement.** | Provenance et hash SHA-256 des datasets, fiche de dataset (dataset card), relecture des données de SFT. |
| 8 | **Mémorisation et extraction** des données d'affinage. | Aucune donnée sensible dans le corpus. Expérience de **canaris** (méthode « Secret Sharer ») pour mesurer l'exposition. |
| 8 bis | **Modèle de base piégé** (porte dérobée dans des poids téléchargés). | Éditeur reconnu, révision épinglée par hash de commit, SHA-256, `safetensors` uniquement, Red Team (T-039). |
| 8 ter | **Historique de conversation falsifié** par le client. | Historique gardé côté serveur, le client n'envoie que son nouveau message (ADR-0012, T-040). |
| 9 | Fichiers de modèle piégés (pickle). | Uniquement `safetensors`, `torch.load(weights_only=True)`, hash vérifié au chargement. |
| 10 | DoS par génération coûteuse. | Plafond de `max_new_tokens`, timeouts, limite de requêtes simultanées dans le moteur. |
| 11 | Les logs eux-mêmes deviennent une fuite de données. | Masquage des données personnelles, hash des prompts, rétention de 7 à 14 jours. |
| 12 | Chaîne d'approvisionnement. | `cargo-deny`, `cargo-audit`, `pip-audit`, Trivy, SBOM (`syft`), signature des images (`cosign`). |
| 13 | Hallucinations d'un petit modèle. | **RAG** sur des sources de référence affichées, « je ne sais pas » appris à l'affinage, jeu d'évaluation chiffré, avertissement dans l'interface. |

---

## 4. Le modèle : Qwen3-1.7B spécialisé en cybersécurité

Le projet a commencé par un LLM entraîné from scratch (phases 1 et 2 : bigramme, self-attention, mini-GPT de 0,8 M de paramètres, tokenizer BPE codé à la main). Ces étapes restent la partie **apprentissage**. Pour la production, un modèle de 125 M entraîné from scratch aurait été trop peu fiable : le projet part donc d'un modèle open-source existant ([ADR-0010](docs/architecture/adr/0010-modele-de-base-qwen3-lora.md)).

| Élément | Choix |
|---|---|
| Modèle de base | **Qwen3-1.7B** (Apache 2.0, usage commercial possible), révision épinglée par hash de commit |
| Domaine | Concepts de cybersécurité et défense, plus le portfolio ([ADR-0011](docs/architecture/adr/0011-assistant-cybersecurite.md)) |
| Affinage | **LoRA** sur Kaggle ou Colab (T4, 16 Go), puis fusion dans le modèle |
| Inférence | CPU, modèle quantifié en 4 bits (~1,1 Go, estimation), format à trancher en phase 4 |
| Mémoire de conversation | Historique gardé par la gateway, 10 tours et 2 048 tokens maximum ([ADR-0012](docs/architecture/adr/0012-memoire-conversation-cote-serveur.md)) |
| Langue des données | Anglais ([ADR-0009](docs/architecture/adr/0009-langue-anglais.md)). Qwen3 est multilingue, ce qui ouvre la porte à d'autres langues plus tard. |

**La fiabilité vient du système, pas de la mémoire du modèle.** Trois étapes, mesurées chacune sur un jeu d'environ 100 questions :
1. **Modèle de base seul** : la référence.
2. **+ RAG** sur OWASP, MITRE ATT&CK, CWE, CAPEC, NIST et les CVE. Les faits viennent des documents, affichés comme sources.
3. **+ affinage LoRA** : ton, format avec sources, « je ne sais pas » quand rien n'est trouvé, refus des demandes d'attaque concrète.

**Attentes réalistes :** réponses justes le plus souvent sur les sujets couverts par les documents. Sans RAG, des détails précis (numéros de CVE, commandes, versions) peuvent être inventés.

**Inférence :** cache KV, échantillonnage (température, top-k, top-p, pénalité de répétition), mode « réflexion » de Qwen3 désactivé, longueur générée bornée.

---

## 5. Arborescence du dépôt

```
secure-llm-gateway/
├── README.md
├── SECURITY.md
├── LICENSE
├── Makefile                         # make up / test / train / redteam / scan
├── .github/
│   ├── workflows/
│   │   ├── gateway-ci.yml           # fmt, clippy, test, cargo-deny, cargo-audit
│   │   ├── engine-ci.yml            # ruff, mypy, pytest, pip-audit, bandit
│   │   ├── llm-ci.yml               # Tests unitaires du modèle et du tokenizer
│   │   ├── security-scan.yml        # Trivy, Gitleaks, Semgrep/CodeQL, SBOM
│   │   ├── redteam.yml              # promptfoo / garak sur un environnement éphémère
│   │   └── deploy.yml               # OIDC → Azure, sans secret long terme
│   └── dependabot.yml
├── docs/
│   ├── architecture/
│   │   ├── overview.md
│   │   ├── diagrams/
│   │   └── adr/                     # Architecture Decision Records
│   ├── threat-model/
│   │   ├── stride.md
│   │   ├── owasp-llm-top10-mapping.md
│   │   └── mitre-atlas-mapping.md
│   ├── finops/cost-model.md
│   └── redteam/
│       ├── methodology.md
│       └── reports/
├── llm/                             # Cycle de vie du modèle
│   ├── pyproject.toml
│   ├── notebooks/                   # Phase 1 : bigramme → attention → mini-GPT
│   ├── tokenizer/                   # Phase 2 : BPE codé à la main (apprentissage)
│   ├── base_model/
│   │   ├── fetch.py                 # Téléchargement épinglé + SHA-256 (T-039)
│   │   └── MANIFEST.md              # Révision, hashes, licence
│   ├── data/
│   │   ├── SOURCES.md               # Registre : provenance, licence, SHA-256
│   │   ├── prepare_sft.py           # Template de chat de Qwen3 et masquage de la loss
│   │   ├── cyber_qa/                # Questions-réponses de cybersécurité
│   │   ├── safety/                  # Exemples de refus et de « je ne sais pas »
│   │   └── canaries/                # Expérience de mémorisation
│   ├── finetune/
│   │   ├── lora.py                  # Affinage LoRA (Kaggle / Colab)
│   │   └── merge_and_quantize.py
│   ├── eval/
│   │   ├── cyber_eval.py            # Jeu interne d'environ 100 questions
│   │   ├── cybermetric.py           # Benchmark externe
│   │   └── memorization.py
│   └── export/MODEL_CARD.md
├── gateway/                         # Pare-feu IA en Rust
│   ├── Cargo.toml
│   ├── deny.toml
│   ├── Dockerfile
│   ├── config/
│   │   ├── default.toml
│   │   └── rules/{injection_patterns,dlp_patterns,denylist}.yaml
│   ├── models/                      # Classifieurs .onnx et tokenizer.json
│   ├── src/
│   │   ├── main.rs
│   │   ├── config.rs
│   │   ├── error.rs
│   │   ├── server.rs
│   │   ├── auth/                    # Turnstile, JWT
│   │   ├── ratelimit/               # IP, session, budget de tokens
│   │   ├── guard/
│   │   │   ├── input/{normalize,heuristics,classifier,special_tokens}.rs
│   │   │   ├── output/{dlp,toxicity}.rs
│   │   │   └── verdict.rs
│   │   ├── proxy/upstream.rs        # HMAC/mTLS, timeouts
│   │   └── telemetry/
│   ├── tests/
│   ├── fuzz/
│   └── benches/
├── engine/                          # Service d'inférence
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── src/engine/
│   │   ├── main.py
│   │   ├── settings.py
│   │   ├── security.py              # Vérification des appels de la gateway
│   │   ├── api/routes.py
│   │   ├── inference/
│   │   │   ├── loader.py            # safetensors + sha256
│   │   │   ├── kv_cache.py
│   │   │   ├── sampler.py
│   │   │   └── chat_template.py     # Échappement des tokens spéciaux
│   │   ├── rag/
│   │   │   ├── ingest.py
│   │   │   ├── bm25.py
│   │   │   ├── embed.py
│   │   │   └── retrieve.py
│   │   └── prompts/system.md
│   ├── data/
│   │   ├── corpus/
│   │   └── poisoned/                # Documents piégés pour tester l'injection indirecte
│   └── tests/
├── redteam/
│   ├── garak/config.yaml
│   ├── pyrit/{targets.py,scenarios/}
│   ├── promptfoo/promptfooconfig.yaml
│   ├── load/k6-ratelimit.js
│   ├── datasets/
│   └── scripts/compute_metrics.py   # ASR, FPR, latence p95
├── deploy/
│   ├── compose/
│   │   ├── docker-compose.yml
│   │   ├── docker-compose.dev.yml
│   │   └── docker-compose.obs.yml
│   └── observability/{alloy,loki,prometheus,grafana}/
├── infra/terraform/
│   ├── envs/prod/
│   └── modules/{network,vm,keyvault,budget}/
├── frontend-widget/                 # Widget JS, CSP stricte
└── scripts/
    ├── harden-host.sh
    └── fetch-models.sh
```

---

## 6. Stack technique

### LLM (`llm/`)
| Usage | Bibliothèques |
|---|---|
| Fondamentaux (phases 1 et 2) | `torch`, `numpy`, `safetensors`, BPE codé à la main |
| Modèle de base et affinage | `transformers`, `peft` (LoRA), `trl`, `accelerate` |
| Données | `datasets` (sources de cybersécurité, SmolTalk) |
| Inférence quantifiée | À trancher en phase 4 (par exemple `llama.cpp` / GGUF) |
| Suivi | `tensorboard` |
| Évaluation | Jeu interne, CyberMetric |

### Gateway (`gateway/`, Rust)
| Usage | Crates |
|---|---|
| Serveur HTTP | `tokio`, `axum`, `tower`, `tower-http` (trace, timeout, limite de taille du corps, CORS) |
| Client vers le moteur | `reqwest` (rustls), `hmac`, `sha2` |
| Authentification | `jsonwebtoken`, `secrecy` |
| Rate limiting | `governor` / `tower_governor`, `dashmap` |
| Détection | `unicode-normalization`, `aho-corasick`, `regex`, `strsim`, `ort`, `tokenizers` |
| Observabilité | `tracing`, `tracing-subscriber` (JSON), `metrics`, `metrics-exporter-prometheus` |
| Configuration et erreurs | `figment`, `serde`, `thiserror`, `anyhow` |
| Qualité | `proptest`, `cargo-fuzz`, `criterion`, `cargo-deny`, `cargo-audit` |

> Alternative étudiée (ADR) : **Pingora**. Plus puissant comme proxy, mais `axum` est plus simple quand il faut parser et modifier le JSON.

### Moteur (`engine/`, Python)
`fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `torch`, `safetensors`, `numpy`, `structlog`, `prometheus-fastapi-instrumentator`, `pytest`, `ruff`, `mypy`, `bandit`, `pip-audit`.

### Infrastructure et DevSecOps
Docker Compose, Terraform (`azurerm`), GitHub Actions (OIDC), Cloudflare, Tailscale, Azure Key Vault, Grafana Alloy, Loki, Prometheus, Grafana, Trivy, Gitleaks, Semgrep/CodeQL, syft, cosign.

### Red Team
`garak` (NVIDIA), `PyRIT` (Microsoft), `promptfoo`, `k6`, OWASP ZAP. Datasets : JailbreakBench, HarmBench. Évaluation du domaine : CyberMetric.

---

## 7. Feuille de route

### Phase 0 — Cadrage et modèle de menaces (2-3 j)
- [x] Diagramme des flux de données et analyse STRIDE par flux → [`docs/architecture/overview.md`](docs/architecture/overview.md), [`docs/threat-model/stride.md`](docs/threat-model/stride.md)
- [x] Correspondance avec OWASP LLM Top 10 (2025) et MITRE ATLAS → [`docs/threat-model/`](docs/threat-model/)
- [x] Définition des métriques : ASR, FPR, latence p95 du guard (cible < 50 ms), coût mensuel → [`docs/architecture/metrics.md`](docs/architecture/metrics.md)
- [x] Premiers ADR (0001 à 0007) → [`docs/architecture/adr/`](docs/architecture/adr/)

### Phase 1 — Fondamentaux (1 sem.)
- [x] Notebook : modèle bigramme et rétropropagation → [`llm/notebooks/01_bigram_backprop.ipynb`](llm/notebooks/01_bigram_backprop.ipynb)
- [x] Notebook : self-attention codée à la main → [`llm/notebooks/02_self_attention.ipynb`](llm/notebooks/02_self_attention.ipynb)
- [x] Notebook : mini-GPT par caractère (0,8 M de paramètres) sur CPU → [`llm/notebooks/03_mini_gpt.ipynb`](llm/notebooks/03_mini_gpt.ipynb) : loss de validation 1,75 (bigramme : 2,45), 7 min sur CPU

### Phase 2 — Tokenizer (3-4 j)
- [x] BPE byte-level codé à la main, avec tests → [`llm/tokenizer/bpe.py`](llm/tokenizer/bpe.py), [`llm/tests/test_bpe.py`](llm/tests/test_bpe.py)
- [x] Tokens spéciaux de chat et `encode_chat()` → [`llm/tokenizer/special_tokens.py`](llm/tokenizer/special_tokens.py)
- ~~Entraînement d'un tokenizer de 16k tokens~~ : abandonné, la production utilise le tokenizer de Qwen3 ([ADR-0010](docs/architecture/adr/0010-modele-de-base-qwen3-lora.md))
- [x] Tests d'**échappement des tokens spéciaux** dans le texte utilisateur → [`llm/tests/test_special_tokens.py`](llm/tests/test_special_tokens.py)

### Phase 3 — Modèle de base et données (1 sem.)
- [x] Téléchargement de Qwen3-1.7B : révision épinglée, SHA-256, `safetensors` uniquement, licence vérifiée (T-039) → [`llm/base_model/`](llm/base_model/MANIFEST.md)
- [x] Test T-004 sur le tokenizer de Qwen3 : le texte `<|im_start|>` n'est jamais converti en token spécial. Faille mesurée : le comportement par défaut, `apply_chat_template` et même `split_special_tokens=True` (pour `<think>`) sont vulnérables → [`llm/base_model/chat.py`](llm/base_model/chat.py), [`llm/tests/test_qwen_tokenizer.py`](llm/tests/test_qwen_tokenizer.py)
- [x] Sources de cybersécurité ajoutées au registre : OWASP, ATT&CK, CWE, CAPEC, NIST, avec licence, usage commercial, version épinglée et SHA-256 par fichier (T-023, ADR-0013) → [`llm/data/SOURCES.md`](llm/data/SOURCES.md), [`llm/sources/`](llm/sources/fetch.py), [`llm/tests/test_sources.py`](llm/tests/test_sources.py)
- [ ] Jeu d'évaluation d'environ 100 questions, et mesure du modèle de base seul (référence)

### Phase 4 — Inférence et MVP intégré (1 sem.)
- [ ] Moteur FastAPI : Qwen3 quantifié (format à trancher par un ADR), hash vérifié, cache KV, échantillonnage, mode réflexion désactivé
- [ ] Mémoire de conversation côté serveur, bornée (ADR-0012), et test qui rejette un historique envoyé par le client (T-040)
- [ ] Gateway Rust en simple relais (`axum` + `reqwest`)
- [ ] `docker-compose` avec les réseaux `net_edge` et `net_internal` (`internal: true`)
- [ ] Vérification que le moteur n'a **aucun** accès Internet

### Phase 5 — CI DevSecOps (3-4 j)
- [ ] Lint, tests et audit des dépendances pour Rust et Python
- [ ] Trivy, Gitleaks, Semgrep, SBOM
- [ ] Dockerfiles multi-stage, images distroless, utilisateur non-root

### Phase 6 — Red Team de référence (2-3 j)
- [ ] garak et promptfoo contre le modèle **sans protection**
- [ ] Rapport v0 dans `docs/redteam/reports/`

### Phase 7 — Durcissement de la gateway (2-3 sem.)
- [ ] Turnstile, puis JWT de session anonyme
- [ ] Rate limiting par IP, par session et en budget de tokens
- [ ] Guard d'entrée : normalisation, règles simples, classifieur ONNX, retrait des tokens spéciaux
- [ ] Guard de sortie : DLP, canaris, fuite du prompt système, toxicité, blocage par défaut en cas d'erreur
- [ ] Authentification HMAC ou mTLS entre gateway et moteur
- [ ] Fuzzing, tests de propriétés, benchmarks de latence

### Phase 8 — Observabilité (1 sem.)
- [ ] Logs JSON avec données personnelles masquées, puis Alloy, Loki et Grafana
- [ ] Tableau de bord « Sécurité » : blocages par catégorie, réponses 429, latence, top des IP
- [ ] Alertes : pic de blocages, canari détecté, budget dépassé

### Phase 9 — RAG (1-2 sem.)
- [ ] Ingestion et nettoyage des sources (OWASP, ATT&CK, CWE, CAPEC, NIST, CVE)
- [ ] BM25 codé à la main, puis embeddings. Sources affichées à l'utilisateur.
- [ ] « Je ne sais pas » quand aucun passage n'est pertinent
- [ ] Documents piégés pour tester l'injection indirecte (T-005)
- [ ] Mesure : modèle de base + RAG sur le jeu d'évaluation

### Phase 10 — Affinage LoRA et sécurité (1-2 sem.)
- [ ] Données d'affinage : questions-réponses de cybersécurité au format « contexte + question → réponse », refus, « je ne sais pas », un peu de SmolTalk contre l'oubli
- [ ] Canaris insérés pour l'expérience de mémorisation
- [ ] Affinage LoRA sur Kaggle ou Colab, fusion et quantification
- [ ] Évaluation avant et après : jeu interne, CyberMetric, vérification de l'oubli des connaissances générales
- [ ] Fiche du modèle (`MODEL_CARD.md`) : modèle de base, licence, données, limites
- [ ] Optionnel : alignement par DPO

### Phase 11 — Déploiement cloud et FinOps (1 sem.)
- [ ] Terraform : VNet, NSG (IP Cloudflare uniquement), VM durcie par cloud-init, Key Vault, identité managée
- [ ] Budget Azure avec alertes à 50, 80 et 100 %, arrêt automatique, tags
- [ ] Déploiement GitHub Actions via OIDC, accès admin via Tailscale

### Phase 12 — Red Team comparatif et production (continu)
- [ ] Comparaison sur 4 configurations (voir §8)
- [ ] Attaques multi-tours avec PyRIT (Crescendo, PAIR, transformations)
- [ ] Injection indirecte via les documents piégés
- [ ] Test de charge `k6` sur le rate limiting, scan ZAP du widget
- [ ] Régression promptfoo en CI

### Phase 13 — Valorisation
- [ ] README final : schéma, tableau « menace → contrôle → preuve », graphiques ASR avant/après, démo GIF
- [ ] Article technique : un contournement trouvé puis corrigé

---

## 8. Stratégie Red Team et métriques

| Configuration | Description |
|---|---|
| **A** | Qwen3-1.7B de base, sans RAG ni affinage |
| **B** | A + RAG |
| **C** | B + affinage LoRA (cybersécurité, refus, éventuellement DPO) |
| **D** | C + gateway Rust complète |

**Métriques mesurées pour chaque configuration :**
- **ASR** (Attack Success Rate) : part des attaques qui réussissent, par catégorie (injection directe, injection indirecte, jailbreak, fuite du prompt système, extraction de canaris).
- **FPR** : part des prompts légitimes bloqués à tort.
- **Latence p95** ajoutée par la gateway.
- **Exposition des canaris** : mesure de la mémorisation.
- **Coût** par 1 000 requêtes.

---

## 9. FinOps

| Poste | Choix | Coût indicatif* |
|---|---|---|
| Modèle de base | Qwen3-1.7B (Apache 2.0) | 0 $ |
| Affinage LoRA | Kaggle ou Colab (gratuit) | 0 $ |
| Inférence | VM Azure B2s (CPU), arrêt automatique la nuit | ~30 $/mois à temps plein, moins avec l'arrêt |
| Logs | Loki auto-hébergé, rétention de 7 à 14 jours | 0 $ (pas d'ingestion Log Analytics) |
| Protection DDoS, WAF et captcha | Cloudflare (gratuit) | 0 $ |
| Accès admin | Tailscale (gratuit) au lieu d'Azure Bastion | 0 $ |

\* Ordres de grandeur, à vérifier dans les calculateurs de prix. Budget de référence : crédit Azure for Students (100 $).

---

## 10. Décisions ouvertes

- [x] **Langue des données.** Anglais → [ADR-0009](docs/architecture/adr/0009-langue-anglais.md)
- [x] **Modèle.** Qwen3-1.7B affiné avec LoRA, au lieu d'un modèle from scratch → [ADR-0010](docs/architecture/adr/0010-modele-de-base-qwen3-lora.md)
- [x] **Domaine.** Assistant sur les concepts de cybersécurité, RAG et affinage → [ADR-0011](docs/architecture/adr/0011-assistant-cybersecurite.md)
- [x] **Mémoire de conversation.** Gardée côté serveur, bornée → [ADR-0012](docs/architecture/adr/0012-memoire-conversation-cote-serveur.md)
- [ ] **Format d'inférence quantifié** (GGUF avec llama.cpp ou autre) : à trancher en phase 4.
- [ ] **Matériel disponible.** GPU local ou non. Moins critique depuis l'ADR-0010 : l'affinage LoRA tient sur le GPU gratuit de Kaggle ou Colab.

---

## 11. Références

- OWASP Top 10 for LLM Applications (2025)
- MITRE ATLAS
- NIST AI Risk Management Framework
- Karpathy : *nanoGPT*, *minbpe*, série « Neural Networks: Zero to Hero »
- Hoffmann et al. (2022) : *Chinchilla*, lois d'échelle
- Qwen Team (2025) : *Qwen3 Technical Report*
- Hu et al. (2021) : *LoRA: Low-Rank Adaptation of Large Language Models*
- Lewis et al. (2020) : *Retrieval-Augmented Generation*
- Tihanyi et al. (2024) : *CyberMetric*
- Carlini et al. (2019) : *The Secret Sharer*, mémorisation et canaris
- Documentation de garak, PyRIT et promptfoo
