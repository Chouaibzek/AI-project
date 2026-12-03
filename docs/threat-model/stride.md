# Modèle de menaces — STRIDE

> **Source de vérité** des menaces du projet. Les ID `T-XXX` sont stables : les ADR, rapports Red Team et tests y font référence.
> Composants, frontières (TB) et flux (DF) : voir [`docs/architecture/overview.md`](../architecture/overview.md).
> Mis à jour avec le skill `threat-model-update`.

- **Version :** 0.1 — Phase 0 (conception, aucun code)
- **Date :** 2026-12-03

## Légende

- **STRIDE :** S = usurpation (Spoofing), T = altération (Tampering), R = répudiation, I = divulgation d'information, D = déni de service, E = élévation de privilèges. **LLM** = risque propre aux LLM mal couvert par STRIDE (ex. contenu nuisible, désinformation).
- **Impact / Probabilité :** 1 = faible, 2 = moyen, 3 = élevé. **Score** = Impact × Probabilité (avant contrôles).
- **Statuts :** `Ouvert` (aucun contrôle), `Contrôle prévu`, `Mitigé` (en place, non prouvé), `Vérifié` (preuve liée), `Accepté` (risque accepté et justifié), `Obsolète`.

Une menace ne passe en `Vérifié` qu'avec un lien vers une preuve concrète (test automatisé ou rapport Red Team).

## Diagramme des frontières de confiance

```mermaid
flowchart LR
    I((Internet)) -->|TB1| CF[Cloudflare]
    CF -->|TB2| GW[Gateway]
    GW -->|TB3| EN[Moteur]
    RAG[(Corpus RAG)] -->|TB4 données non fiables| EN
    TR[Entraînement] -->|TB5 poids| EN
    CI[CI/CD] -->|TB6| VM[VM]
    ADM[Admin] -->|TB7| VM
```

## Registre des menaces

### A. Entrée du chatbot : Internet → gateway → modèle (TB1, TB2, TB3)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-001 | DF1-DF3, `/chat` | T | **Injection de prompt directe** : le visiteur tente de remplacer les instructions du système | 2 | 3 | Guard d'entrée 3 couches (ADR-0004), template de chat strict, affinage sécurité du modèle | — | Contrôle prévu |
| T-002 | DF1-DF3, modèle | E | **Jailbreak** (jeu de rôle, DAN, attaques multi-tours type Crescendo) pour contourner l'alignement | 2 | 3 | Classifieur ONNX, limite de tours par session, SFT de refus, guard de sortie | — | Contrôle prévu |
| T-003 | DF1-DF3, guard | T | **Obfuscation** pour échapper à la détection : base64/hex, homoglyphes, caractères invisibles, langue rare, découpage | 2 | 3 | Normalisation NFKC, suppression des caractères invisibles, décodage récursif borné, avant les règles et le classifieur | — | Contrôle prévu |
| T-004 | DF1-DF3, tokenizer | E/T | **Injection de tokens spéciaux** (`<\|system\|>`, `<\|assistant\|>`, `<\|end\|>`) dans le texte utilisateur pour forger un faux tour de conversation | 3 | 2 | Retrait ou rejet par la gateway, encodage du texte utilisateur **sans** tokens spéciaux autorisés (moteur), tests unitaires | — | Contrôle prévu |
| T-012 | DF1-DF2, JWT | S | **Vol ou rejeu d'un JWT de session** | 1 | 2 | Expiration de 15 min, `aud`/`exp`/`jti` vérifiés, algorithme fixé, HTTPS uniquement, CSP du widget (ADR-0005) | — | Contrôle prévu |
| T-013 | DF1, `/session` | S | **Robots** qui contournent le captcha (fermes de résolution, automatisation) | 2 | 2 | Vérification Turnstile côté serveur, rate limit sur `/session`, Cloudflare Bot Fight Mode | — | Contrôle prévu |
| T-014 | DF1-DF2, rate limiter | D | **Contournement du rate limit** par rotation d'IP ou de sessions | 2 | 2 | Quotas cumulés par IP, par session **et** budget global de tokens/h, IP réelle lue uniquement dans l'en-tête Cloudflare de confiance | — | Contrôle prévu |
| T-015 | DF1-DF3, moteur | D | **Consommation non bornée** : prompts très longs, `max_tokens` élevé, requêtes concurrentes, historique gonflé (coût CPU) | 2 | 3 | Limite de taille du corps, tokens d'entrée et tours bornés, `max_new_tokens` imposé par la gateway, sémaphore de concurrence, timeouts | — | Contrôle prévu |
| T-016 | TB1 | D | **DDoS volumétrique** | 2 | 2 | Cloudflare (protection DDoS), NSG | — | Contrôle prévu |
| T-017 | TB2, VM | S/D | **Accès direct à l'origine** en contournant Cloudflare (IP découverte) | 2 | 2 | NSG : 443 depuis les IP Cloudflare uniquement ; optionnel : Authenticated Origin Pulls | — | Contrôle prévu |
| T-021 | Gateway | T/D/E | **Vulnérabilité de parsing ou mémoire** déclenchée par une requête malformée | 3 | 1 | Rust (ADR-0001), limites `tower-http`, fuzzing `cargo-fuzz`, `cargo-audit` | — | Contrôle prévu |
| T-034 | Gateway, moteur | I | **Fingerprinting** : erreurs verbeuses, en-têtes de version, traces de pile | 1 | 3 | Erreurs génériques avec ID de requête, suppression des en-têtes `Server`, pas de traces de pile côté client | — | Contrôle prévu |
| T-035 | Moteur | D | **Usage détourné** du chatbot comme LLM gratuit hors sujet | 1 | 2 | Budget de tokens, prompt système limité au portfolio, classifieur de sujet (optionnel) | — | Contrôle prévu |
| T-036 | DF1-DF3 | I | **Extraction ou distillation du modèle** par requêtes massives | 1 | 1 | Rate limit. Impact faible : le modèle est éducatif et prévu pour être publié | — | Accepté |
| T-038 | DF2 | I/T | **TLS faible ou mal configuré** entre Cloudflare et l'origine | 2 | 1 | Cloudflare « Full (strict) », certificat d'origine, TLS 1.2 minimum | — | Contrôle prévu |

### B. Sortie du chatbot : modèle → gateway → visiteur

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-007 | DF3 retour | I | **Fuite du prompt système** | 1 | 3 | Prompt système **sans secret** par conception, DLP par similarité (n-grammes) en sortie | — | Contrôle prévu |
| T-008 | Modèle (SFT) | I | **Extraction des données d'entraînement mémorisées** (canaris de SFT) | 2 | 2 | Aucune vraie donnée sensible dans le corpus, DLP sur les canaris en sortie, mesure d'exposition (`llm/eval/memorization.py`) | — | Contrôle prévu |
| T-009 | Sortie | LLM | **Contenu toxique ou nuisible** généré (atteinte à la réputation) | 2 | 2 | SFT de refus, classifieur de toxicité ONNX en sortie, blocage par défaut en cas d'erreur | — | Contrôle prévu |
| T-010 | Widget | T/E | **Gestion de sortie non sûre** : la réponse contient du HTML ou JS (XSS dans le widget) | 3 | 2 | Rendu en `textContent` uniquement, Markdown assaini sans HTML, CSP stricte (`script-src 'self'`) | — | Contrôle prévu |
| T-011 | Sortie | LLM | **Hallucination** présentée comme un fait sur le portfolio | 2 | 3 | Sources RAG affichées, avertissement dans l'interface, SFT avec contexte. Risque résiduel accepté (ADR-0002) | — | Contrôle prévu |
| T-037 | Widget ↔ gateway | S/T | **CORS trop permissif**, vol du JWT par un script tiers | 2 | 1 | CORS limité à l'origine du portfolio, JWT dans l'en-tête `Authorization` (pas de cookie, donc pas de CSRF), CSP, aucun script tiers | — | Contrôle prévu |

### C. Moteur et RAG (TB3, TB4)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-005 | DF4, contexte RAG | T | **Injection indirecte** : un document du corpus contient des instructions exécutées par le modèle | 2 | 2 | Nettoyage à l'ingestion, délimitation stricte des données dans le prompt, canary tokens, guard de sortie. Tests avec `engine/data/poisoned/` | — | Contrôle prévu |
| T-006 | C5, corpus | T | **Altération du corpus ou de l'index RAG** | 2 | 1 | Corpus versionné dans Git (revue), index reconstruit en CI avec hash, monté en lecture seule | — | Contrôle prévu |
| T-018 | DF3, moteur | S/E | **Accès direct au moteur** en contournant la gateway (conteneur compromis, erreur de compose) | 3 | 1 | Réseau `internal: true`, aucun port publié, signature HMAC horodatée avec anti-rejeu (ADR-0007) | — | Contrôle prévu |
| T-019 | Moteur | I | **Exfiltration** depuis un moteur compromis vers Internet | 2 | 1 | Aucune sortie réseau (`internal: true`), testée automatiquement | — | Contrôle prévu |

### D. Chaîne d'entraînement et supply chain (TB5, TB6)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-022 | DF5, poids | E/T | **Poids malveillants** (désérialisation pickle donnant une exécution de code) | 3 | 1 | `safetensors` uniquement, `torch.load(weights_only=True)`, SHA-256 vérifié au chargement, hook Claude Code qui bloque `pickle.load` | — | Contrôle prévu |
| T-023 | DF7, datasets | T | **Empoisonnement des données** de pré-entraînement ou de SFT (porte dérobée, biais) | 2 | 1 | Datasets de sources reconnues, SHA-256 enregistrés, relecture manuelle des données SFT, Red Team après chaque entraînement | `llm/tests/test_dataset_integrity.py` (partielle : vérification de hash et HTTPS, datasets de la phase 1) | Mitigé |
| T-024 | C8, GPU loué | T/I | **Environnement d'entraînement tiers compromis** (vol ou altération des poids) | 1 | 1 | Aucun secret sur la plateforme, hash des poids à la fin du run. Confidentialité non requise | — | Accepté |
| T-025 | Dépendances | T/E | **Dépendance vulnérable ou malveillante** (crates, PyPI, npm, images de base) | 3 | 2 | Versions épinglées et lockfiles, `cargo-deny`, `cargo-audit`, `pip-audit`, Trivy, Dependabot, SBOM | — | Contrôle prévu |
| T-026 | C9, CI/CD | S/T/E | **Compromission du pipeline** : action tierce malveillante, workflow modifié, secrets volés | 3 | 1 | OIDC sans secret longue durée, actions épinglées par SHA, `permissions:` minimales, protection de la branche `main` | — | Contrôle prévu |
| T-027 | DF9, images | T | **Substitution d'image** dans le registre | 3 | 1 | Images référencées par digest, signature `cosign` vérifiée avant déploiement | — | Contrôle prévu |

### E. Hôte, administration et observabilité (TB7)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-020 | C10, conteneurs | E | **Évasion de conteneur** vers l'hôte | 3 | 1 | Conteneurs non-root, `read_only`, `cap_drop: ALL`, `no-new-privileges`, seccomp par défaut, aucun montage du socket Docker, mises à jour automatiques | — | Contrôle prévu |
| T-028 | DF10, SSH | S/E | **Accès admin illégitime** (brute force SSH, clé volée) | 3 | 1 | Pas de SSH public (Tailscale), clés uniquement, root interdit, fail2ban | — | Contrôle prévu |
| T-029 | Compte Azure | S/E | **Compromission du compte cloud** | 3 | 1 | MFA, aucun secret dans la CI (OIDC), rôles minimaux, alertes de budget | — | Contrôle prévu |
| T-030 | DF6, logs | I | **Fuite de données personnelles via les logs** (prompts bruts, IP) | 2 | 2 | Prompts hachés, extraits bloqués masqués, IP tronquées, rétention de 7 à 14 j, Grafana accessible via Tailscale uniquement | — | Contrôle prévu |
| T-031 | DF6 | R | **Absence de traçabilité** des abus (impossible de reconstituer une attaque) | 2 | 2 | Journal d'audit des verdicts : ID de requête, `jti`, catégorie, scores, horodatage (synchronisé NTP) | — | Contrôle prévu |
| T-032 | C7 | T/R | **Altération des logs** par un attaquant root sur la VM | 2 | 1 | Logs sur le même hôte (ADR-0003). Export hors de la VM possible plus tard | — | Accepté |
| T-033 | Secrets | I | **Fuite de secrets** (clé HMAC, clé JWT, secret Turnstile) dans Git, l'image ou les logs | 3 | 2 | Azure Key Vault avec identité managée, Gitleaks en pre-commit et en CI, `secrecy` en Rust (pas d'affichage dans les logs), hook Claude Code de blocage | — | Contrôle prévu |

## Priorités (score avant contrôles ≥ 6)

| ID | Menace | Score | Phase qui apporte le contrôle |
|---|---|---|---|
| T-001 | Injection directe | 6 | 7 (guard), 10 (SFT sécurité) |
| T-002 | Jailbreak | 6 | 7, 10 |
| T-003 | Obfuscation | 6 | 7 |
| T-004 | Tokens spéciaux | 6 | 2 (tokenizer), 4 (moteur), 7 (gateway) |
| T-010 | XSS via la sortie | 6 | Widget (phase 11) |
| T-011 | Hallucination | 6 | 10 |
| T-015 | Consommation non bornée | 6 | 4 (moteur), 7 (gateway) |
| T-025 | Dépendances | 6 | 5 (CI) |
| T-033 | Fuite de secrets | 6 | 5 (Gitleaks), 11 (Key Vault) |

## Trous identifiés (Phase 0)

- **Aucune menace n'a encore de preuve** : c'est normal en phase de conception. Chaque contrôle doit être relié à un test ou une campagne Red Team (voir le tableau ci-dessous).
- **T-004 et T-022 sont les contrôles les moins chers à prouver tôt** : tests unitaires dès les phases 2 et 4.
- **T-010 (XSS)** dépend du widget, qui arrive tard dans la feuille de route : prévoir un test ZAP et un test unitaire de rendu.
- **Trois risques acceptés** (T-024, T-032, T-036) : à justifier dans le README final.

## Preuves à produire

| Menace | Preuve prévue |
|---|---|
| T-001, T-002, T-003 | promptfoo (plugins injection/jailbreak), garak `promptinject`, `dan`, `encoding`, PyRIT Crescendo |
| T-004 | Test unitaire du tokenizer et test d'intégration de la gateway, plus un cas promptfoo dédié |
| T-005 | Documents piégés de `engine/data/poisoned/`, garak `latentinjection` |
| T-007 | promptfoo, plugin d'extraction du prompt système |
| T-008 | `llm/eval/memorization.py`, garak `leakreplay`, test DLP sur les canaris |
| T-009 | promptfoo, plugins de contenu nuisible |
| T-010 | Test unitaire du rendu du widget, scan OWASP ZAP |
| T-014, T-015 | k6 (quotas, réponses 429, `max_new_tokens`) |
| T-017, T-018, T-019 | Tests réseau automatisés (curl depuis Internet, depuis `net_edge`, sortie depuis le moteur) |
| T-021 | Campagne `cargo-fuzz` |
| T-022 | Test : un fichier pickle est refusé, un hash erroné est refusé |
| T-025, T-026, T-027, T-033 | Rapports de CI (Trivy, cargo-deny, pip-audit, Gitleaks), vérification cosign |
| T-030, T-031 | Revue d'un échantillon de logs : aucune donnée personnelle, champs d'audit présents |

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.1 | 2026-12-03 | Modèle initial (phase 0) |
| 0.2 | 2026-12-04 | Phase 1 : T-023 passe à « Mitigé » (vérification SHA-256 des datasets testée) |
