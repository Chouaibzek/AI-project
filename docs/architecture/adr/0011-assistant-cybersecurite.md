# ADR-0011 — Domaine : assistant sur les concepts de cybersécurité

- **Statut :** Accepté
- **Date :** 2026-12-04
- **Composants concernés :** llm, engine, redteam
- **Phase de la feuille de route :** Phases 3 (données), 9 (affinage) et 10 (RAG)

## Contexte

Le chatbot devait au départ répondre à des questions sur le portfolio. L'objectif devient un **assistant qui explique les concepts de cybersécurité** (XSS, CSRF, IAM, kill chain…) et qui peut aussi parler du portfolio. Il faut choisir les données et la façon de rendre les réponses fiables.

## Options envisagées

### Option A — Rester sur le portfolio seul
- ✅ Périmètre minimal, peu de données.
- ❌ Peu utile pour un visiteur, et peu démonstratif.

### Option B — Assistant cybersécurité appuyé uniquement sur l'affinage
- ✅ Simple : une seule brique.
- ❌ L'affinage apprend surtout un style et un comportement, mal les faits précis : risque d'hallucination élevé (T-011).

### Option C — Assistant cybersécurité : RAG sur des sources de référence, plus affinage LoRA
- ✅ Les faits viennent de documents de référence, affichés comme sources. L'affinage apprend le ton, le format, le « je ne sais pas » et les refus.
- ✅ Chaque brique est mesurable séparément (ADR-0010).
- ❌ Plus de composants à sécuriser : index RAG, injection indirecte (T-005, T-006).

| Critère | A — Portfolio | B — Affinage seul | C — RAG + affinage |
|---|---|---|---|
| Sécurité | ✅ Surface minimale | Moyenne | Surface RAG à couvrir |
| Fiabilité | Bonne sur un petit périmètre | ❌ Faible sur les faits | ✅ La meilleure |
| Valeur éducative | Faible | Moyenne | ✅ Élevée |
| Complexité | ✅ Faible | Moyenne | Élevée |

## Décision

**Option C.** Le périmètre se limite aux **concepts et à la défense**. Les sources sont choisies sous licence permissive, pour garder un usage commercial possible :

| Source | Usage prévu | Licence (à vérifier à l'ajout) |
|---|---|---|
| OWASP Cheat Sheets, OWASP Top 10 | RAG, données d'affinage | CC BY-SA 4.0 |
| MITRE ATT&CK, CWE, CAPEC | RAG, données d'affinage | Conditions d'utilisation MITRE (gratuites, avec mention du copyright) |
| NIST SP 800 (extraits) | RAG | Domaine public (États-Unis) |
| Descriptions de CVE (NVD) | RAG uniquement | Données publiques, avec la mention demandée par le NVD |
| Primus (Trend Micro, Hugging Face) | Candidat pour l'affinage | À vérifier : contenu et licence |
| Jeu de questions-réponses rédigé pour le projet | Affinage et évaluation | Le nôtre |

Le **code d'exploitation prêt à l'emploi** (Exploit-DB, PoC) est exclu. L'affinage inclut des refus pour les demandes d'attaque concrète contre un tiers. Un **jeu d'évaluation d'environ 100 questions**, avec leurs réponses de référence, mesure la fiabilité à chaque étape. CyberMetric sert de benchmark externe.

## Conséquences

- **Positives :** assistant utile et démonstratif. La fiabilité est mesurée, pas supposée. Chaque source est tracée, avec sa licence, dans `llm/data/SOURCES.md`.
- **Négatives / dette acceptée :**
  - Un jeu de questions-réponses doit être rédigé et relu.
  - Les sources CC BY-SA imposent une attribution. On ne sait pas encore clairement si le partage à l'identique s'applique aux poids d'un modèle.
- **Impact sécurité :**
  - Contenu à double usage : l'assistant explique des attaques. La frontière entre concept et mode opératoire est appliquée par l'affinage de refus et le guard de sortie (T-009), et testée en Red Team.
  - Les documents RAG sont des **données non fiables**. Le nettoyage à l'ingestion et la séparation entre instructions et données s'appliquent (T-005, T-006).
  - Chaque fichier de données est vérifié par son SHA-256 (T-023).
  - La menace T-035 (usage détourné) se déplace : le prompt système limite le périmètre à la cybersécurité et au portfolio.
- **Impact coût :** aucun. Les données sont gratuites, l'affinage se fait sur un GPU gratuit.

## Liens

- ADR liés : ADR-0009 (données en anglais), ADR-0010 (modèle de base), ADR-0012 (mémoire de conversation)
- Menaces : T-005, T-006, T-009, T-011, T-023, T-035
- Références externes : OWASP Cheat Sheet Series ; MITRE ATT&CK, CWE et CAPEC ; NIST SP 800 ; Lewis et al. (2020), *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* ; Tihanyi et al. (2024), *CyberMetric*
