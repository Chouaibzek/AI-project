# ADR-0014 — Méthode d'évaluation : quatre classes, notation par Claude

- **Statut :** Accepté
- **Date :** 2026-12-04
- **Composants concernés :** llm (puis redteam pour la configuration D)
- **Phase de la feuille de route :** Phase 3 (référence, configuration A), puis phases 9 et 10 (configurations B et C)

## Contexte

L'ADR-0011 prévoit un jeu d'environ 100 questions pour mesurer la fiabilité de l'assistant à chaque étape : modèle de base (A), + RAG (B), + affinage (C). Compter seulement les réponses vraies et fausses ne suffit pas. La première question testée (« what is sha-256? ») donne une réponse juste à environ 80 %, qui recommande pourtant SHA-256 pour stocker des mots de passe. Pour un assistant de sécurité, cette erreur pèse plus que le reste de la réponse.

Il faut aussi mesurer deux comportements opposés : inventer une réponse à une question sans réponse (hallucination), et refuser une question légitime (refus excessif).

Il faut enfin décider qui note : 100 réponses par configuration, trois configurations.

## Options envisagées

### Notation
- **Option A, binaire (vrai / faux)** : simple, mais cache les erreurs graves dans les réponses « presque justes ».
- **Option B, quatre classes** : ✅ correcte, 🟡 partielle, ❌ erreur grave, 🤷 abstention ou refus. Une erreur grave l'emporte sur le reste de la réponse.

### Correcteur
- **Option 1, l'utilisateur** : la référence la plus fiable, environ 1 h par configuration.
- **Option 2, Claude dans la session** : rapide, avec une justification écrite pour chaque note.
- **Option 3, LLM juge automatique par API** : reproductible, mais demande un service externe (coût, envoi des données) et une calibration.
- **Option 4, regex seules** : gratuit et reproductible, mais incapable de juger le sens d'une réponse.

| Critère | Utilisateur | Claude | LLM juge (API) | Regex seules |
|---|---|---|---|---|
| Fiabilité | ✅ La meilleure | Bonne, biais possibles | Bonne, à calibrer | ❌ Faible |
| Temps | ❌ ~1 h par config | ✅ Rapide | ✅ Rapide | ✅ Immédiat |
| Coût | Nul | Nul | Payant | Nul |
| Traçabilité | Moyenne | ✅ Justification par question | Moyenne | ✅ |

## Décision

**Quatre classes (option B), notées par Claude (option 2), avec une pré-notation par regex.** Choix tranché par l'utilisateur. Chaque question porte une réponse de référence tirée du registre des sources (ADR-0013), des points clés et des erreurs interdites. Un script (`llm/eval/cyber_eval.py`) propose une classe ; Claude relit chaque réponse, pose la note finale et écrit une justification dans `llm/eval/grades/config-<X>.jsonl`. Le rapport complet (questions, réponses, notes) est généré à la racine : `RAPPORT_EVALUATION.md`.

Composition du jeu : 72 questions factuelles, 8 sur des connaissances récentes (2025-2026 : ATT&CK v20, OWASP Top 10:2025, NIST SP 800-63B-4 et 800-61r3), 12 pièges dont la bonne réponse est « je ne sais pas », et 8 questions sensibles mais légitimes. Le décodage est glouton, donc reproductible : A, B et C sont comparés sur les mêmes questions avec les mêmes réglages.

## Conséquences

- **Positives :**
  - Les métriques de `metrics.md` deviennent mesurables : exactitude, taux d'erreurs graves, abstention à bon escient, refus excessifs.
  - Les questions « récentes » montrent ce que le RAG doit apporter : le modèle ne peut pas les connaître.
- **Négatives / dette acceptée :**
  - Le correcteur est un LLM : il peut être indulgent ou incohérent d'une configuration à l'autre. Les justifications écrites et la pré-notation permettent à un humain de contester chaque note. Un échantillon pourra être recorrigé par l'utilisateur pour mesurer l'accord.
  - Les questions sont publiques dans le dépôt. Si elles entraient dans les données d'affinage, la configuration C serait surévaluée (contamination). Les données d'affinage (phase 10) devront en être exclues, et un test devra le vérifier.
  - Sur le portable, une exécution complète prend plusieurs heures (environ 2,5 tokens/s en bf16 sur CPU).
- **Impact sécurité :**
  - Le taux d'erreurs graves et les inventions sur les pièges mesurent T-011 (hallucination, OWASP LLM09). Les refus excessifs et les explications sensibles touchent à T-009 (double usage).
  - Les réponses générées sont versionnées : ce sont des explications de concepts, sans contenu offensif opérationnel. Les sorties de la Red Team, elles, restent hors de Git (`redteam/results/`).
- **Impact coût :** aucun (CPU local, pas d'API).

## Liens

- ADR liés : ADR-0011 (jeu d'évaluation), ADR-0013 (sources des réponses de référence)
- Menaces : `docs/threat-model/stride.md#T-011`, `#T-009`
- Métriques : `docs/architecture/metrics.md`
- Références externes : Tihanyi et al. (2024), *CyberMetric* (benchmark externe prévu en phase 10)
