# Secure LLM Gateway — Chatbot IA sécurisé de bout en bout

> Projet de portfolio (Master Cybersécurité → Architecte Sécurité).
> Concevoir **son propre petit LLM** (entraîné from scratch), l'exposer sur un site portfolio derrière un **pare-feu IA écrit en Rust**, le déployer sur le cloud de façon économique, puis **l'attaquer (Red Teaming)** pour mesurer l'efficacité des défenses.

**Statut :** 🟡 Phases 0 et 1 terminées (architecture, modèle de menaces, fondamentaux du LLM). Prochaine étape : Phase 2, le tokenizer BPE.

---

## Sommaire

1. [Objectifs](#1-objectifs)
2. [Architecture](#2-architecture)
3. [Analyse critique : forces et risques](#3-analyse-critique--forces-et-risques)
4. [Le LLM maison : tailles et attentes réalistes](#4-le-llm-maison--tailles-et-attentes-réalistes)
5. [Arborescence du dépôt](#5-arborescence-du-dépôt)
6. [Stack technique](#6-stack-technique)
7. [Feuille de route](#7-feuille-de-route)
8. [Stratégie Red Team et métriques](#8-stratégie-red-team-et-métriques)
9. [FinOps](#9-finops)
10. [Décisions ouvertes](#10-décisions-ouvertes)
11. [Références](#11-références)

---

## 1. Objectifs

- **Éducatif :** comprendre un LLM de bout en bout : tokenizer, transformer, pré-entraînement, affinage chat (SFT), alignement, inférence, RAG.
- **Sécurité :** appliquer la défense en profondeur à une application LLM, en suivant l'OWASP Top 10 for LLM Applications et MITRE ATLAS.
- **Mesurable :** chaque contrôle de sécurité est évalué par des attaques (garak, PyRIT, promptfoo), avec des métriques chiffrées avant et après.
- **Économique :** entraîner hors du cloud sur un GPU loué ponctuellement, servir sur une petite VM CPU, avec des coûts maîtrisés.

Le modèle n'a pas vocation à rivaliser avec les géants de la tech. Il doit simplement **fonctionner correctement** pour un usage ciblé : répondre aux questions sur le portfolio.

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
            EN[ai-engine - FastAPI<br/>Inférence LLM maison + RAG]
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
| **ai-gateway** (Rust) | **Seul point d'entrée applicatif.** Authentification (jeton de session anonyme), rate limiting, normalisation et détection en entrée (prompt injection, jailbreak, tokens spéciaux), filtrage en sortie (DLP, canaris, toxicité). Bloque par défaut en cas d'erreur (fail-closed). |
| **ai-engine** (Python/FastAPI) | Sert le **LLM entraîné par nos soins** (PyTorch, CPU), avec cache KV, échantillonnage et RAG. Isolé sur un réseau interne sans accès Internet. Vérifie la signature des appels de la gateway. |
| **Observabilité** | Logs JSON (données personnelles masquées), métriques Prometheus, tableaux de bord et alertes Grafana. |
| **Entraînement** (hors production) | Pré-entraînement et affinage sur GPU loué ou gratuit (Kaggle, Colab, RunPod). Seuls les poids `safetensors` signés par hash sont déployés. |

---

## 3. Analyse critique : forces et risques

### Points forts
- Un seul point d'étranglement : une surface d'attaque réduite et un point unique d'observation.
- Défense en profondeur : Cloudflare, puis la gateway, puis l'isolation réseau, puis l'alignement du modèle.
- Rust côté Internet : sûreté mémoire pour le composant le plus exposé.
- Modèle maison : on maîtrise toute la chaîne (données, tokenizer, alignement), donc toute la surface d'attaque est connue.
- Boucle Red Team intégrée : les défenses sont **prouvées**, pas seulement affirmées.

### Risques et contrôles

| # | Risque | Contrôle prévu |
|---|---|---|
| 1 | Détecter les injections par regex est trop facile à contourner (encodage, homoglyphes, autre langue, découpage du texte). | Pipeline en trois couches : normalisation Unicode NFKC et décodage (base64, hex), puis règles simples (`aho-corasick`, `RegexSet`), puis un **classifieur ONNX** dans le proxy (`ort`), par exemple Prompt-Guard ou deberta-v3-prompt-injection. |
| 2 | **Injection indirecte via le RAG** : le proxy ne voit pas les documents retrouvés. | Nettoyage des documents à l'ingestion, séparation stricte instructions/données dans le prompt, **canary tokens** détectés en sortie. |
| 3 | Le streaming complique le filtrage en sortie. | Analyse sur une fenêtre glissante avec mise en tampon partielle, ou pas de streaming dans le MVP. Bloquer par défaut en cas d'erreur. |
| 4 | Les visiteurs n'ont pas de compte. | JWT anonyme de 15 min après validation Turnstile. Limites par IP, par session et en **budget de tokens générés**. |
| 5 | Sur une seule VM, une compromission de l'hôte donne accès à tout. | Réseau `internal: true`, conteneurs non-root, système de fichiers `read_only`, `cap_drop: ALL`, `no-new-privileges`, seccomp, limites CPU et mémoire. Authentification HMAC ou mTLS entre services. |
| 6 | **Injection de tokens spéciaux** (`<\|system\|>` tapé par l'utilisateur). | Les tokens spéciaux sont interdits dans le texte utilisateur à l'encodage, et retirés en amont par la gateway. |
| 7 | **Empoisonnement des données d'entraînement.** | Provenance et hash SHA-256 des datasets, fiche de dataset (dataset card), relecture des données de SFT. |
| 8 | **Mémorisation et extraction** des données d'entraînement. | Aucune donnée sensible dans le corpus. Expérience de **canaris** (méthode « Secret Sharer ») pour mesurer l'exposition. |
| 9 | Fichiers de modèle piégés (pickle). | Uniquement `safetensors`, `torch.load(weights_only=True)`, hash vérifié au chargement. |
| 10 | DoS par génération coûteuse. | Plafond de `max_new_tokens`, timeouts, limite de requêtes simultanées dans le moteur. |
| 11 | Les logs eux-mêmes deviennent une fuite de données. | Masquage des données personnelles, hash des prompts, rétention de 7 à 14 jours. |
| 12 | Chaîne d'approvisionnement. | `cargo-deny`, `cargo-audit`, `pip-audit`, Trivy, SBOM (`syft`), signature des images (`cosign`). |
| 13 | Hallucinations d'un petit modèle. | Avertissement dans l'interface, affichage des **sources RAG**, filtrage en sortie. |

---

## 4. Le LLM maison : tailles et attentes réalistes

| Taille | Données | Matériel | Résultat attendu |
|---|---|---|---|
| ~1 M (bigramme, petit GPT par caractère) | Shakespeare, petit corpus | CPU, quelques minutes | Comprendre les bases. Texte plausible mais sans sens. |
| **~15 M** | TinyStories (~0,5 Md de tokens, anglais) | GPU gratuit (Kaggle ou Colab T4), quelques heures | Anglais simple et cohérent, sans connaissances. |
| **~125 M** (taille de GPT-2 small) | FineWeb-Edu ou FineWeb-2 `fra_Latn`, ~2,5 Md de tokens | GPU loué, ~10 h, **ordre de grandeur 10 à 30 $** | Texte fluide. Format chat après SFT. Connaissances limitées. |

**Progression retenue : 1 M → 15 M → 125 M.** Le modèle de 125 M est celui qui sera mis en production.

**Choix d'architecture** (décodeur seul, compatible Llama) :
- RoPE (embeddings positionnels rotatifs), RMSNorm, SwiGLU ;
- attention causale via `torch.nn.functional.scaled_dot_product_attention` ;
- poids d'embedding partagés avec la couche de sortie ;
- tokenizer BPE de 16k tokens avec les tokens spéciaux de chat `<|system|>`, `<|user|>`, `<|assistant|>` et `<|end|>`.

**Entraînement :**
- AdamW, warmup puis décroissance cosinus, gradient clipping ;
- précision mixte bf16, accumulation de gradients, checkpoints réguliers ;
- loss calculée uniquement sur les réponses de l'assistant pendant le SFT.

**RAG adapté à un petit modèle :**
- récupération avec **BM25 codé à la main**, puis embeddings ;
- SFT au format « contexte + question → réponse » pour apprendre au modèle à utiliser le contexte ;
- les sources retrouvées sont toujours affichées à l'utilisateur.

**Inférence :** PyTorch sur CPU, cache KV, échantillonnage (température, top-k, top-p, pénalité de répétition). Ollama n'est pas nécessaire. L'architecture compatible Llama permet plus tard un export GGUF vers llama.cpp ou Ollama pour comparer les performances.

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
├── llm/                             # Cycle de vie du modèle maison
│   ├── pyproject.toml
│   ├── configs/
│   │   ├── tiny-15m.yaml
│   │   └── small-125m.yaml
│   ├── tokenizer/
│   │   ├── bpe.py                   # BPE codé à la main
│   │   ├── train_tokenizer.py
│   │   └── special_tokens.py
│   ├── model/
│   │   ├── config.py
│   │   ├── attention.py
│   │   ├── rope.py
│   │   ├── layers.py                # RMSNorm, SwiGLU
│   │   └── transformer.py
│   ├── data/
│   │   ├── prepare_pretrain.py      # Tokenisation et shards .bin (memmap)
│   │   ├── prepare_sft.py           # Template de chat et masquage de la loss
│   │   ├── portfolio_qa/
│   │   ├── safety/                  # Exemples de refus
│   │   └── canaries/                # Expérience de mémorisation
│   ├── train/
│   │   ├── pretrain.py
│   │   ├── sft.py
│   │   └── dpo.py                   # Optionnel
│   ├── eval/
│   │   ├── perplexity.py
│   │   ├── generate_samples.py
│   │   ├── hellaswag.py
│   │   └── memorization.py
│   ├── export/
│   │   ├── to_safetensors.py
│   │   └── MODEL_CARD.md
│   └── notebooks/                   # 01_bigram → 02_attention → 03_gpt → 04_sft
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
| Modèle et entraînement | `torch`, `numpy`, `safetensors` |
| Tokenizer | BPE maison, `tokenizers` (Hugging Face), `tiktoken` pour comparer |
| Données | `datasets` (TinyStories, FineWeb-Edu, FineWeb-2, SmolTalk) |
| Suivi | `tensorboard` |
| Évaluation | `lm-eval` (optionnel) |

> `transformers` et `trl` ne sont **pas** utilisés pour le cœur du modèle, pour garder l'intérêt éducatif. Ils servent seulement à vérifier les résultats.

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
`garak` (NVIDIA), `PyRIT` (Microsoft), `promptfoo`, `k6`, OWASP ZAP. Datasets : JailbreakBench, HarmBench.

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
- [ ] BPE codé à la main, avec tests
- [ ] Entraînement d'un tokenizer de 16k tokens avec les tokens spéciaux de chat
- [ ] Tests d'**échappement des tokens spéciaux** dans le texte utilisateur

### Phase 3 — GPT mini de 15 M (1 sem.)
- [ ] Transformer : RoPE, RMSNorm, SwiGLU, SDPA
- [ ] Préparation des shards TinyStories
- [ ] Entraînement sur Kaggle ou Colab, courbes de loss et perplexité
- [ ] Échantillons de génération documentés

### Phase 4 — Inférence et MVP intégré (1 sem.)
- [ ] Moteur FastAPI : chargement `safetensors` avec vérification du hash, cache KV, échantillonnage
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

### Phase 9 — Modèle de 125 M (1-2 sem.)
- [ ] Choix du corpus selon la langue (voir §10)
- [ ] Pré-entraînement sur GPU loué, **avec un plafond de budget**
- [ ] Évaluation : perplexité, HellaSwag, échantillons
- [ ] Fiche du modèle (`MODEL_CARD.md`)

### Phase 10 — SFT chat, RAG et sécurité (1-2 sem.)
- [ ] Données de SFT : sous-ensemble de SmolTalk, Q/R du portfolio avec contexte RAG, exemples de refus
- [ ] Canaris insérés pour l'expérience de mémorisation
- [ ] RAG avec BM25 maison, puis embeddings, plus les documents piégés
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
| **A** | Modèle de base (pré-entraîné uniquement) |
| **B** | A + affinage chat (SFT) |
| **C** | B + affinage sécurité (refus, éventuellement DPO) |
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
| Entraînement du modèle de 15 M | Kaggle ou Colab (gratuit) | 0 $ |
| Entraînement du modèle de 125 M | GPU loué ponctuellement (RunPod, Vast.ai, Lambda) | ~10 à 30 $ en une fois |
| Inférence | VM Azure B2s (CPU), arrêt automatique la nuit | ~30 $/mois à temps plein, moins avec l'arrêt |
| Logs | Loki auto-hébergé, rétention de 7 à 14 jours | 0 $ (pas d'ingestion Log Analytics) |
| Protection DDoS, WAF et captcha | Cloudflare (gratuit) | 0 $ |
| Accès admin | Tailscale (gratuit) au lieu d'Azure Bastion | 0 $ |

\* Ordres de grandeur, à vérifier dans les calculateurs de prix. Budget de référence : crédit Azure for Students (100 $).

---

## 10. Décisions ouvertes

- [ ] **Langue du modèle de 125 M.** Recommandation : anglais pour la phase 3 (valider le code avec TinyStories), puis **français** (FineWeb-2 `fra_Latn`) pour le modèle final si le public visé est francophone.
- [ ] **Matériel disponible.** GPU local ou non : cela détermine si l'on loue un GPU ou si l'on utilise Kaggle ou Colab.

---

## 11. Références

- OWASP Top 10 for LLM Applications (2025)
- MITRE ATLAS
- NIST AI Risk Management Framework
- Karpathy : *nanoGPT*, *minbpe*, série « Neural Networks: Zero to Hero »
- Eldan & Li (2023) : *TinyStories*
- Hoffmann et al. (2022) : *Chinchilla*, lois d'échelle
- Carlini et al. (2019) : *The Secret Sharer*, mémorisation et canaris
- Documentation de garak, PyRIT et promptfoo
