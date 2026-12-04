# Correspondance avec l'OWASP Top 10 for LLM Applications (2025)

> Relie chaque risque OWASP aux menaces du registre ([`stride.md`](stride.md)), aux contrôles et aux preuves. Statuts identiques au registre.

| OWASP | Risque | Menaces | Contrôles principaux | Preuve | Statut |
|---|---|---|---|---|---|
| **LLM01** | Prompt Injection | T-001, T-002, T-003, T-004, T-005, T-040 | Guard d'entrée 3 couches (ADR-0004), template de chat strict et tokens spéciaux interdits, historique gardé côté serveur (ADR-0012), délimitation du contexte RAG, affinage sécurité | — | Contrôle prévu |
| **LLM02** | Sensitive Information Disclosure | T-008, T-030, T-033 | Aucune donnée sensible dans les données d'entraînement ni dans le prompt système, DLP en sortie (canaris, motifs de secrets), logs masqués | — | Contrôle prévu |
| **LLM03** | Supply Chain | T-022, T-024, T-025, T-026, T-027, T-039 | Modèle de base épinglé par révision et hash (ADR-0010), `trust_remote_code` interdit, `safetensors` et hash, dépendances épinglées et auditées, SBOM, images signées, CI via OIDC | — | Contrôle prévu |
| **LLM04** | Data and Model Poisoning | T-006, T-023, T-039 | Provenance et hash des datasets, relecture des données d'affinage, Red Team sur le modèle de base, corpus RAG versionné et en lecture seule, Red Team après chaque entraînement | [`llm/tests/test_sources.py`](../../llm/tests/test_sources.py) (provenance et hash des sources, ADR-0013) | Mitigé (partiel) |
| **LLM05** | Improper Output Handling | T-010 | Rendu texte seul dans le widget, Markdown assaini, CSP stricte, guard de sortie | — | Contrôle prévu |
| **LLM06** | Excessive Agency | — | **Réduit par conception** : le chatbot n'a ni outils, ni actions, ni droits d'écriture (voir `overview.md` §6). À réévaluer si des outils sont ajoutés | Revue d'architecture | Contrôle prévu |
| **LLM07** | System Prompt Leakage | T-007 | Prompt système sans secret ni logique de sécurité (la sécurité est dans la gateway, pas dans le prompt), mode réflexion de Qwen3 désactivé et filtré, DLP par similarité | — | Contrôle prévu |
| **LLM08** | Vector and Embedding Weaknesses | T-005, T-006 | Corpus contrôlé (pas d'ingestion de contenu utilisateur), index en lecture seule, pas de données multi-locataires | — | Contrôle prévu |
| **LLM09** | Misinformation | T-011 | RAG sur des sources de référence affichées, « je ne sais pas » appris à l'affinage, avertissement « modèle expérimental », jeu d'évaluation d'environ 100 questions | — | Contrôle prévu |
| **LLM10** | Unbounded Consumption | T-014, T-015, T-016, T-035, T-036 | Quotas IP/session/global, `max_new_tokens`, sémaphore, timeouts, Cloudflare, alertes de budget | — | Contrôle prévu |

## Remarques

- **La sécurité ne repose pas sur le prompt système.** Une consigne du type « ne révèle pas… » n'est pas un contrôle (LLM07). Les contrôles sont dans la gateway, le tokenizer et l'architecture.
- **LLM06** est le meilleur exemple d'une réduction de risque obtenue par l'architecture plutôt que par la détection : à mettre en avant dans le portfolio.
