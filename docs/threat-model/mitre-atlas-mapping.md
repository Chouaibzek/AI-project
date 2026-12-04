# Correspondance avec MITRE ATLAS

> Relie les techniques d'attaque ATLAS aux menaces du registre ([`stride.md`](stride.md)) et aux contrôles.
>
> ⚠️ **Les ID et noms ATLAS évoluent entre versions.** Les ID ci-dessous sont à **revérifier sur [atlas.mitre.org](https://atlas.mitre.org)** avant publication. Ceux marqués *(à vérifier)* sont les moins sûrs. Ne jamais inventer un ID : en cas de doute, laisser *(à vérifier)*.

| Technique ATLAS | ID | Menaces | Contrôles | Statut |
|---|---|---|---|---|
| LLM Prompt Injection — Direct | AML.T0051.000 | T-001, T-003, T-004, T-040 | Guard d'entrée 3 couches, tokens spéciaux interdits, historique côté serveur | Contrôle prévu |
| LLM Prompt Injection — Indirect | AML.T0051.001 | T-005 | Nettoyage à l'ingestion, délimitation du contexte, canaris, guard de sortie | Contrôle prévu |
| LLM Jailbreak | AML.T0054 | T-002 | Classifieur, SFT de refus, guard de sortie | Contrôle prévu |
| Extraction du prompt système (LLM Meta Prompt Extraction) | AML.T0056 *(à vérifier)* | T-007 | Prompt sans secret, DLP par similarité | Contrôle prévu |
| LLM Data Leakage | AML.T0057 | T-008 | Données d'entraînement sans données sensibles, DLP sur les canaris, mesure de mémorisation | Contrôle prévu |
| Poison Training Data | AML.T0020 | T-023 | Provenance et hash (registre `llm/sources/`, ADR-0013, testé), relecture SFT (à faire) | Mitigé (partiel) |
| Empoisonnement d'une base RAG (RAG Poisoning) | AML.T0070 *(à vérifier)* | T-006 | Corpus versionné, lecture seule | Contrôle prévu |
| ML Supply Chain Compromise | AML.T0010 | T-022, T-025, T-027, T-039 | Modèle de base épinglé et vérifié par hash, `safetensors`, audit des dépendances, images signées | Contrôle prévu |
| User Execution — Unsafe ML Artifacts | AML.T0011.000 *(à vérifier)* | T-022 | Pickle interdit, `weights_only=True`, hash | Contrôle prévu |
| Backdoor ML Model | AML.T0018 | T-023, T-024, T-039 | Provenance du modèle de base, hash des poids, Red Team sur le modèle de base et après chaque affinage | Contrôle prévu |
| ML Model Inference API Access | AML.T0040 | T-012, T-013 | Turnstile + JWT, rate limit | Contrôle prévu |
| Exfiltration via ML Inference API | AML.T0024 | T-036 | Rate limit (risque accepté : modèle publiable) | Accepté |
| Denial of ML Service | AML.T0029 | T-014, T-015, T-016 | Quotas, `max_new_tokens`, Cloudflare | Contrôle prévu |
| Cost Harvesting | AML.T0034 | T-015, T-035 | Budget de tokens global, alertes de budget Azure | Contrôle prévu |
| Craft Adversarial Data (contournement du classifieur) | AML.T0043 | T-003 | Normalisation, combinaison de couches, Red Team adversariale sur le guard | Contrôle prévu |

## Usage dans les rapports Red Team

Chaque attaque d'une campagne (`redteam-campaign`) est étiquetée avec l'ID ATLAS correspondant. Cela permet de présenter les résultats dans le langage des équipes SOC et Threat Intelligence.
