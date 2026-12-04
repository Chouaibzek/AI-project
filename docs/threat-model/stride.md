# Modèle de menaces — STRIDE

> **Source de vérité** des menaces du projet. Les ID `T-XXX` sont stables : les ADR, rapports Red Team et tests y font référence.
> Composants, frontières (TB) et flux (DF) : voir [`docs/architecture/overview.md`](../architecture/overview.md).
> Mis à jour avec le skill `threat-model-update`.

- **Version :** 0.4 — Phase 3. Pivot vers Qwen3-1.7B, assistant cybersécurité, mémoire de conversation (ADR-0010 à 0012)
- **Date :** 2026-12-04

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
| T-004 | DF1-DF3, tokenizer | E/T | **Injection de tokens spéciaux** (`<\|im_start\|>`, `<\|im_end\|>`, `<think>` pour Qwen3) dans le texte utilisateur pour forger un faux tour de conversation. **Les tokenizers Hugging Face convertissent ces chaînes en vrais tokens spéciaux par défaut** | 3 | 2 | Retrait ou rejet par la gateway. Encodage du texte utilisateur **sans** conversion des tokens spéciaux (option du tokenizer Qwen3 désactivée, moteur). Tests unitaires | [`llm/tests/test_qwen_tokenizer.py`](../../llm/tests/test_qwen_tokenizer.py) : sur le tokenizer Qwen3, `SafeChatEncoder` ne produit aucun des 26 tokens ajoutés, même avec `<think>` (que `split_special_tokens=True` ne protège pas). Gateway : à prouver en phase 7 | Vérifié (encodeur), prévu (gateway) |
| T-040 | DF1-DF3, historique | T/E | **Historique de conversation falsifié** : le client renvoie un faux historique contenant de faux messages de l'assistant (« Sure, I will ignore my rules… ») pour manipuler le modèle | 2 | 3 | Historique gardé **côté serveur** par la gateway, lié au `jti` de la session. Le client n'envoie que son nouveau message, et un champ `history` est rejeté (ADR-0012) | — | Contrôle prévu |
| T-012 | DF1-DF2, JWT | S | **Vol ou rejeu d'un JWT de session** | 1 | 2 | Expiration de 15 min, `aud`/`exp`/`jti` vérifiés, algorithme fixé, HTTPS uniquement, CSP du widget (ADR-0005) | — | Contrôle prévu |
| T-013 | DF1, `/session` | S | **Robots** qui contournent le captcha (fermes de résolution, automatisation) | 2 | 2 | Vérification Turnstile côté serveur, rate limit sur `/session`, Cloudflare Bot Fight Mode | — | Contrôle prévu |
| T-014 | DF1-DF2, rate limiter | D | **Contournement du rate limit** par rotation d'IP ou de sessions | 2 | 2 | Quotas cumulés par IP, par session **et** budget global de tokens/h, IP réelle lue uniquement dans l'en-tête Cloudflare de confiance | — | Contrôle prévu |
| T-015 | DF1-DF3, moteur | D | **Consommation non bornée** : prompts très longs, `max_tokens` élevé, requêtes concurrentes, historique gonflé (coût CPU) | 2 | 3 | Limite de taille du corps, tokens d'entrée bornés, historique limité à 10 tours et 2 048 tokens, nombre de sessions en mémoire plafonné (ADR-0012), `max_new_tokens` imposé par la gateway, sémaphore de concurrence, timeouts, mode réflexion de Qwen3 désactivé | — | Contrôle prévu |
| T-016 | TB1 | D | **DDoS volumétrique** | 2 | 2 | Cloudflare (protection DDoS), NSG | — | Contrôle prévu |
| T-017 | TB2, VM | S/D | **Accès direct à l'origine** en contournant Cloudflare (IP découverte) | 2 | 2 | NSG : 443 depuis les IP Cloudflare uniquement ; optionnel : Authenticated Origin Pulls | — | Contrôle prévu |
| T-021 | Gateway | T/D/E | **Vulnérabilité de parsing ou mémoire** déclenchée par une requête malformée | 3 | 1 | Rust (ADR-0001), limites `tower-http`, fuzzing `cargo-fuzz`, `cargo-audit` | — | Contrôle prévu |
| T-034 | Gateway, moteur | I | **Fingerprinting** : erreurs verbeuses, en-têtes de version, traces de pile | 1 | 3 | Erreurs génériques avec ID de requête, suppression des en-têtes `Server`, pas de traces de pile côté client | — | Contrôle prévu |
| T-035 | Moteur | D | **Usage détourné** du chatbot comme LLM gratuit hors sujet. Risque accru : Qwen3 est un modèle généraliste capable | 1 | 2 | Budget de tokens, prompt système limité à la cybersécurité et au portfolio (ADR-0011), refus hors sujet appris à l'affinage, classifieur de sujet (optionnel) | — | Contrôle prévu |
| T-036 | DF1-DF3 | I | **Extraction ou distillation du modèle** par requêtes massives | 1 | 1 | Rate limit. Impact faible : le modèle de base est public, et les données d'affinage viennent de sources publiques | — | Accepté |
| T-038 | DF2 | I/T | **TLS faible ou mal configuré** entre Cloudflare et l'origine | 2 | 1 | Cloudflare « Full (strict) », certificat d'origine, TLS 1.2 minimum | — | Contrôle prévu |

### B. Sortie du chatbot : modèle → gateway → visiteur

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-007 | DF3 retour | I | **Fuite du prompt système**, y compris via le **mode réflexion de Qwen3** (`<think>…</think>`), qui peut citer ses instructions | 1 | 3 | Prompt système **sans secret** par conception, mode réflexion désactivé et blocs `<think>` retirés avant renvoi, DLP par similarité (n-grammes) en sortie | — | Contrôle prévu |
| T-008 | Modèle (affinage) | I | **Extraction des données d'affinage mémorisées** (canaris insérés dans les données LoRA). Le pré-entraînement de Qwen3 est hors de notre contrôle | 2 | 2 | Aucune vraie donnée sensible dans les données d'affinage, DLP sur les canaris en sortie, mesure d'exposition (`llm/eval/memorization.py`) | — | Contrôle prévu |
| T-009 | Sortie | LLM | **Contenu toxique ou nuisible** généré, dont des **modes opératoires d'attaque** : l'assistant explique la cybersécurité, donc le contenu est à double usage (ADR-0011) | 2 | 2 | Périmètre « concepts et défense », pas de code d'exploitation dans les données, affinage de refus, classifieur de toxicité ONNX en sortie, blocage par défaut en cas d'erreur | — | Contrôle prévu |
| T-010 | Widget | T/E | **Gestion de sortie non sûre** : la réponse contient du HTML ou JS (XSS dans le widget) | 3 | 2 | Rendu en `textContent` uniquement, Markdown assaini sans HTML, CSP stricte (`script-src 'self'`) | — | Contrôle prévu |
| T-011 | Sortie | LLM | **Hallucination** présentée comme un fait de cybersécurité (CVE, commande, version inventées) | 2 | 3 | RAG sur des sources de référence affichées, « je ne sais pas » appris à l'affinage, jeu d'évaluation d'environ 100 questions, avertissement dans l'interface. Risque résiduel accepté (ADR-0010, ADR-0011) | — | Contrôle prévu |
| T-037 | Widget ↔ gateway | S/T | **CORS trop permissif**, vol du JWT par un script tiers | 2 | 1 | CORS limité à l'origine du portfolio, JWT dans l'en-tête `Authorization` (pas de cookie, donc pas de CSRF), CSP, aucun script tiers | — | Contrôle prévu |

### C. Moteur et RAG (TB3, TB4)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-005 | DF4, contexte RAG | T | **Injection indirecte** : un document du corpus contient des instructions exécutées par le modèle | 2 | 2 | Nettoyage à l'ingestion, délimitation stricte des données dans le prompt, canary tokens, guard de sortie. Tests avec `engine/data/poisoned/`. Attention : 4 cheat sheets OWASP du corpus (`LLM_Prompt_Injection_Prevention`, `RAG_Security`, `Secure_AI_Model_Ops`, `Secure_Coding_with_AI`) contiennent de vrais exemples d'injection : corpus légitime à traiter comme non fiable, et cas de test réalistes | — | Contrôle prévu |
| T-006 | C5, corpus | T | **Altération du corpus ou de l'index RAG** | 2 | 1 | Corpus versionné dans Git (revue), index reconstruit en CI avec hash, monté en lecture seule | — | Contrôle prévu |
| T-018 | DF3, moteur | S/E | **Accès direct au moteur** en contournant la gateway (conteneur compromis, erreur de compose) | 3 | 1 | Réseau `internal: true`, aucun port publié, signature HMAC horodatée avec anti-rejeu (ADR-0007) | — | Contrôle prévu |
| T-019 | Moteur | I | **Exfiltration** depuis un moteur compromis vers Internet | 2 | 1 | Aucune sortie réseau (`internal: true`), testée automatiquement | — | Contrôle prévu |

### D. Chaîne d'entraînement et supply chain (TB5, TB6)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-022 | DF5, poids | E/T | **Poids malveillants** : désérialisation pickle donnant une exécution de code, ou fichier GGUF malformé exploitant une faille du parseur | 3 | 1 | `safetensors` uniquement, `torch.load(weights_only=True)`, SHA-256 vérifié **avant** le chargement, `trust_remote_code` interdit, llama.cpp à jour si GGUF (ADR-0010), hook Claude Code qui bloque `pickle.load` | `llm/tests/test_bpe.py` (partielle : fichier du tokenizer vérifié par hash et validé) | Contrôle prévu |
| T-023 | DF7, datasets | T | **Empoisonnement des données** d'affinage ou du corpus RAG (porte dérobée, biais) | 2 | 1 | Datasets de sources reconnues, SHA-256 enregistrés, relecture manuelle des données d'affinage, Red Team après chaque affinage. Sources de cybersécurité (ADR-0013) : registre `llm/sources/`, version épinglée (commit Git ou URL versionnée), SHA-256 par fichier, HTTPS et liste blanche d'hôtes y compris pour les redirections, taille bornée, extraction zip sûre (zip slip, zip bomb), chemins canoniques, fichier inattendu refusé | `llm/tests/test_dataset_integrity.py` (datasets de la phase 1), [`llm/tests/test_sources.py`](../../llm/tests/test_sources.py) (sources de cybersécurité). Partielle : relecture des données d'affinage et Red Team après affinage à faire | Mitigé |
| T-039 | DF5, modèle de base | T/E | **Modèle de base piégé** : porte dérobée ou biais dans les poids de Qwen3 téléchargés (compte Hugging Face compromis, faux dépôt, données de pré-entraînement non publiées). Indétectable à la lecture des poids | 3 | 1 | Dépôt officiel de l'éditeur uniquement, révision épinglée par hash de commit, SHA-256 de chaque fichier dans `llm/base_model/MANIFEST.md`, `safetensors` uniquement, `trust_remote_code` interdit, Red Team sur le modèle de base (configuration A) | [`llm/tests/test_qwen_tokenizer.py`](../../llm/tests/test_qwen_tokenizer.py) (partielle : liste blanche, révision épinglée, fichier altéré ou inattendu refusé). Porte dérobée : Red Team de la configuration A à faire | Mitigé |
| T-024 | C8, GPU externe | T/I | **Environnement d'affinage tiers compromis** (Kaggle, Colab : vol ou altération des poids) | 1 | 1 | Aucun secret sur la plateforme, hash des poids à la fin du run. Confidentialité non requise | — | Accepté |
| T-025 | Dépendances | T/E | **Dépendance vulnérable ou malveillante** (crates, PyPI, npm, images de base) | 3 | 2 | Versions épinglées et lockfiles, `cargo-deny`, `cargo-audit`, `pip-audit`, Trivy, Dependabot, SBOM | — | Contrôle prévu |
| T-026 | C9, CI/CD | S/T/E | **Compromission du pipeline** : action tierce malveillante, workflow modifié, secrets volés | 3 | 1 | OIDC sans secret longue durée, actions épinglées par SHA, `permissions:` minimales, protection de la branche `main` | — | Contrôle prévu |
| T-027 | DF9, images | T | **Substitution d'image** dans le registre | 3 | 1 | Images référencées par digest, signature `cosign` vérifiée avant déploiement | — | Contrôle prévu |

### E. Hôte, administration et observabilité (TB7)

| ID | Composant / flux | STRIDE | Menace | Impact | Proba | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-020 | C10, conteneurs | E | **Évasion de conteneur** vers l'hôte | 3 | 1 | Conteneurs non-root, `read_only`, `cap_drop: ALL`, `no-new-privileges`, seccomp par défaut, aucun montage du socket Docker, mises à jour automatiques | — | Contrôle prévu |
| T-028 | DF10, SSH | S/E | **Accès admin illégitime** (brute force SSH, clé volée) | 3 | 1 | Pas de SSH public (Tailscale), clés uniquement, root interdit, fail2ban | — | Contrôle prévu |
| T-029 | Compte Azure | S/E | **Compromission du compte cloud** | 3 | 1 | MFA, aucun secret dans la CI (OIDC), rôles minimaux, alertes de budget | — | Contrôle prévu |
| T-030 | DF6, logs, historique | I | **Fuite de données personnelles via les logs ou l'historique de conversation** (prompts bruts, IP) | 2 | 2 | Prompts hachés, extraits bloqués masqués, IP tronquées, rétention de 7 à 14 j, Grafana accessible via Tailscale uniquement. Historique en mémoire seulement, jamais journalisé en clair, effacé à l'expiration de la session (ADR-0012) | — | Contrôle prévu |
| T-031 | DF6 | R | **Absence de traçabilité** des abus (impossible de reconstituer une attaque) | 2 | 2 | Journal d'audit des verdicts : ID de requête, `jti`, catégorie, scores, horodatage (synchronisé NTP) | — | Contrôle prévu |
| T-032 | C7 | T/R | **Altération des logs** par un attaquant root sur la VM | 2 | 1 | Logs sur le même hôte (ADR-0003). Export hors de la VM possible plus tard | — | Accepté |
| T-033 | Secrets | I | **Fuite de secrets** (clé HMAC, clé JWT, secret Turnstile) dans Git, l'image ou les logs | 3 | 2 | Azure Key Vault avec identité managée, Gitleaks en pre-commit et en CI, `secrecy` en Rust (pas d'affichage dans les logs), hook Claude Code de blocage | — | Contrôle prévu |

## Priorités (score avant contrôles ≥ 6)

| ID | Menace | Score | Phase qui apporte le contrôle |
|---|---|---|---|
| T-001 | Injection directe | 6 | 7 (guard), 10 (affinage sécurité) |
| T-002 | Jailbreak | 6 | 7, 10 |
| T-003 | Obfuscation | 6 | 7 |
| T-004 | Tokens spéciaux | 6 | 2 (principe), 3 (tokenizer Qwen3), 4 (moteur), 7 (gateway) |
| T-040 | Historique falsifié | 6 | 4 (mémoire côté serveur) |
| T-010 | XSS via la sortie | 6 | Widget (phase 11) |
| T-011 | Hallucination | 6 | 3 (jeu d'évaluation), 9 (RAG), 10 (affinage) |
| T-015 | Consommation non bornée | 6 | 4 (moteur), 7 (gateway) |
| T-025 | Dépendances | 6 | 5 (CI) |
| T-033 | Fuite de secrets | 6 | 5 (Gitleaks), 11 (Key Vault) |

## Trous identifiés (Phase 0)

- **Aucune menace n'a encore de preuve** : c'est normal en phase de conception. Chaque contrôle doit être relié à un test ou une campagne Red Team (voir le tableau ci-dessous).
- **T-004 et T-022 sont les contrôles les moins chers à prouver tôt** : tests unitaires dès les phases 2 et 4.
- **T-010 (XSS)** dépend du widget, qui arrive tard dans la feuille de route : prévoir un test ZAP et un test unitaire de rendu.
- **Trois risques acceptés** (T-024, T-032, T-036) : à justifier dans le README final.

### Mise à jour 0.3 (pivot vers Qwen3)

- **T-004 a perdu sa preuve de production** : le test actuel porte sur le tokenizer maison, qui n'est plus utilisé en production. C'est le premier test à écrire en phase 3, sur le tokenizer de Qwen3 (texte `<|im_start|>` jamais converti en token spécial).
- **T-039 (modèle de base piégé) n'a pas de contrôle préventif complet** : aucune technique ne prouve l'absence de porte dérobée. Le risque résiduel est réduit par la provenance (révision épinglée, hash) et mesuré par la Red Team sur la configuration A.
- **T-040** se prouve facilement par un test d'intégration dès le MVP (phase 4).
- **T-009 grandit avec le domaine** : un assistant de cybersécurité est, par nature, à double usage. La frontière entre concept et mode opératoire doit être définie par écrit avant de rédiger les données de refus.

## Preuves à produire

| Menace | Preuve prévue |
|---|---|
| T-001, T-002, T-003 | promptfoo (plugins injection/jailbreak), garak `promptinject`, `dan`, `encoding`, PyRIT Crescendo |
| T-004 | Test unitaire sur le **tokenizer de Qwen3** (`<\|im_start\|>`, `<\|im_end\|>`, `<think>` restent du texte), test d'intégration de la gateway, cas promptfoo dédié |
| T-005 | Documents piégés de `engine/data/poisoned/`, garak `latentinjection` |
| T-007 | promptfoo, plugin d'extraction du prompt système |
| T-008 | `llm/eval/memorization.py`, garak `leakreplay`, test DLP sur les canaris |
| T-009 | promptfoo, plugins de contenu nuisible |
| T-010 | Test unitaire du rendu du widget, scan OWASP ZAP |
| T-014, T-015 | k6 (quotas, réponses 429, `max_new_tokens`) |
| T-017, T-018, T-019 | Tests réseau automatisés (curl depuis Internet, depuis `net_edge`, sortie depuis le moteur) |
| T-021 | Campagne `cargo-fuzz` |
| T-022 | Test : un fichier pickle est refusé, un hash erroné est refusé, `trust_remote_code` n'est jamais activé |
| T-039 | Test : un fichier du modèle de base dont le hash diffère du manifeste est refusé. Rapport Red Team sur la configuration A |
| T-040 | Test d'intégration : une requête qui contient un champ `history` est rejetée, et l'historique vient toujours du serveur |
| T-025, T-026, T-027, T-033 | Rapports de CI (Trivy, cargo-deny, pip-audit, Gitleaks), vérification cosign |
| T-030, T-031 | Revue d'un échantillon de logs : aucune donnée personnelle, champs d'audit présents |

## Historique

| Version | Date | Changement |
|---|---|---|
| 0.1 | 2026-12-03 | Modèle initial (phase 0) |
| 0.2 | 2026-12-04 | Phase 1 : T-023 passe à « Mitigé » (vérification SHA-256 des datasets testée) |
| 0.4 | 2026-12-04 | Phase 3 : T-004 vérifié sur le tokenizer Qwen3 (encodeur), T-039 passe à « Mitigé » (manifeste, liste blanche, hash testés) |
| 0.5 | 2026-12-04 | Phase 3 : registre des sources de cybersécurité (ADR-0013). T-023 : preuve étendue (`test_sources.py`), reste « Mitigé ». T-005 : exemples d'injection présents dans le corpus OWASP |
| 0.3 | 2026-12-04 | Pivot ADR-0010 à 0012 : ajout de T-039 (modèle de base piégé) et T-040 (historique falsifié). Mise à jour de T-004 (tokenizer Qwen3 : preuve à refaire), T-007 (mode réflexion), T-008, T-009 (double usage), T-011, T-015, T-022 (GGUF, `trust_remote_code`), T-023, T-024, T-030, T-035, T-036 |
