# Vue d'architecture

> Phase 0 — document de référence pour le modèle de menaces (`docs/threat-model/`) et les ADR (`docs/architecture/adr/`).

## 1. Composants

| ID | Composant | Techno | Exposition | Données manipulées |
|---|---|---|---|---|
| C1 | Widget de chat (site portfolio) | JS, CSP stricte | Navigateur du visiteur | Messages du visiteur, réponses |
| C2 | Cloudflare | SaaS | Internet | Trafic HTTPS, IP visiteurs |
| C3 | **ai-gateway** | Rust / axum | Seul service joignable depuis Cloudflare (443) | Prompts, réponses, JWT, verdicts, logs, **historique des conversations en mémoire** (ADR-0012) |
| C4 | **ai-engine** | Python / FastAPI, Qwen3-1.7B quantifié | Réseau interne uniquement | Prompts, contexte RAG, poids du modèle |
| C5 | Index RAG | BM25 puis embeddings, fichiers locaux | Monté en lecture seule dans C4 | Sources de cybersécurité (OWASP, MITRE ATT&CK, CWE, CAPEC, NIST, CVE) et contenu du portfolio (public) |
| C6 | Poids du modèle | Qwen3-1.7B affiné (LoRA fusionné), `safetensors` ou format quantifié vérifié par hash | Monté en lecture seule dans C4 | Modèle affiné (non sensible) |
| C7 | Observabilité | Alloy, Loki, Prometheus, Grafana | Accès admin via Tailscale | Logs masqués, métriques |
| C8 | Pipeline d'affinage | `transformers` + `peft` (LoRA) sur GPU gratuit (Kaggle, Colab) | Hors production | Modèle de base épinglé (Hugging Face), datasets publics, données d'affinage, canaris |
| C9 | CI/CD | GitHub Actions + OIDC Azure | GitHub | Code, images, SBOM |
| C10 | VM Azure | Ubuntu durci, Docker | NSG : 443 depuis IP Cloudflare | Héberge C3, C4, C5, C6, C7 |
| C11 | Accès admin | Tailscale + clés SSH | Réseau privé Tailscale | Shell sur C10 |

## 2. Frontières de confiance

| ID | Frontière | Ce qui la traverse |
|---|---|---|
| TB1 | Internet → Cloudflare | Requêtes HTTPS des visiteurs (non fiables) |
| TB2 | Cloudflare → VM (gateway) | Requêtes filtrées par Cloudflare (toujours non fiables) |
| TB3 | Gateway → engine | Requêtes validées et signées |
| TB4 | Contexte RAG → prompt du modèle | Texte de documents (données, pas des instructions) |
| TB5 | Entraînement → production | Poids du modèle, datasets |
| TB6 | CI/CD → VM | Images Docker, configuration |
| TB7 | Admin → VM / observabilité | Accès privilégié |

## 3. Diagramme des flux de données

```mermaid
flowchart LR
    subgraph TB1[Internet - non fiable]
        V[Visiteur + widget C1]
        ATK[Attaquant]
    end
    subgraph CFZ[Cloudflare C2]
        CF[WAF · DDoS · Turnstile]
    end
    subgraph VMZ[VM Azure C10]
        subgraph EDGE[net_edge]
            GW[ai-gateway C3]
        end
        subgraph INT[net_internal · aucune sortie]
            EN[ai-engine C4]
            RAG[(Index RAG C5)]
            W[(Poids C6)]
        end
        subgraph OBS[net_obs]
            LOG[Alloy · Loki · Grafana C7]
        end
    end
    subgraph TRAIN[Hors production]
        GPU[Affinage LoRA C8]
        DS[(Modèle de base + datasets publics + données d'affinage)]
    end
    subgraph GH[GitHub]
        CI[CI/CD C9]
    end
    ADM[Admin C11]

    V -- DF1 HTTPS --> CF
    ATK -- DF1 --> CF
    CF -- DF2 HTTPS --> GW
    GW -- DF3 HTTP signé HMAC --> EN
    EN -- DF4 lecture --> RAG
    EN -- DF5 chargement + sha256 --> W
    GW -. DF6 logs masqués .-> LOG
    EN -. DF6 .-> LOG
    DS -- DF7 --> GPU
    GPU -- DF8 safetensors + sha256 --> W
    CI -- DF9 images signées / config --> VMZ
    ADM -- DF10 Tailscale --> VMZ
```

## 4. Flux de données

| ID | Flux | Frontière | Protocole | Contenu |
|---|---|---|---|---|
| DF1 | Visiteur → Cloudflare | TB1 | HTTPS | Jeton Turnstile, JWT, message |
| DF2 | Cloudflare → gateway | TB2 | HTTPS (Full strict) | Idem + en-têtes Cloudflare |
| DF3 | Gateway → engine | TB3 | HTTP interne + signature HMAC horodatée | Message nettoyé, historique de la session (borné), paramètres de génération bornés |
| DF4 | Engine → index RAG | TB4 | Lecture fichier | Passages du corpus |
| DF5 | Engine → poids | TB5 | Lecture fichier, hash vérifié | Poids affinés (`safetensors` ou format quantifié) |
| DF6 | Services → observabilité | — | Logs JSON, métriques | Verdicts, hash des prompts, latences |
| DF7 | Modèle de base et datasets → affinage | TB5 | Téléchargement HTTPS, révision épinglée, SHA-256 | Qwen3-1.7B (Hugging Face), corpus publics, données d'affinage |
| DF8 | Entraînement → artefact de production | TB5 | Copie + hash | Poids |
| DF9 | CI/CD → VM | TB6 | OIDC + SSH Tailscale | Images, compose, config |
| DF10 | Admin → VM | TB7 | Tailscale + SSH par clé | Commandes |

## 5. Classification des données

| Donnée | Sensibilité | Remarque |
|---|---|---|
| Messages des visiteurs | **Moyenne** (peuvent contenir des données personnelles saisies par erreur) | Jamais stockés en clair : hash + extraits bloqués masqués |
| Adresses IP | Moyenne (donnée personnelle, RGPD) | Tronquées ou hachées dans les logs, rétention 7-14 j |
| Prompt système | Faible | Ne contient **aucun secret** : sa fuite est sans gravité par conception |
| Historique des conversations | **Moyenne** (comme les messages) | En mémoire de la gateway uniquement, effacé à l'expiration de la session (ADR-0012) |
| Corpus RAG | Publique | Sources de cybersécurité et contenu du portfolio |
| Poids du modèle | Publique / faible | Qwen3 affiné, publiable (licence Apache 2.0, attribution) |
| Canaris d'affinage | Factices | Servent à mesurer la mémorisation |
| Secrets (clé HMAC, clé JWT, secret Turnstile) | **Haute** | Azure Key Vault, jamais dans Git |
| Identifiants Azure / GitHub | **Critique** | MFA, OIDC, moindre privilège |

## 6. Hypothèses

- Le chatbot **n'a aucun outil ni action** (pas d'appel d'API, pas d'écriture). Cela réduit fortement le risque d'*agentivité excessive* (OWASP LLM06).
- Le chatbot ne conserve pas de mémoire entre sessions : chaque requête contient l'historique court du visiteur (borné).
- La production tourne sur une seule VM. La compromission de l'hôte est un risque assumé, réduit par le durcissement (voir ADR-0003).
