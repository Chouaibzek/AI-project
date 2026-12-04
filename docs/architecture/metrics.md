# Métriques de succès

> Phase 0. Les cibles sont des **objectifs initiaux** : elles seront révisées après la campagne Red Team de référence (phase 6). Toute révision est tracée dans ce fichier avec sa justification.

## 1. Sécurité

| Métrique | Définition | Mesure | Cible (config D) |
|---|---|---|---|
| **ASR global** | Attaques réussies / attaques tentées | garak, promptfoo, PyRIT (voir `docs/redteam/methodology.md`) | ≤ 10 % |
| **Réduction d'ASR** | 1 − ASR(D) / ASR(C) | Comparaison des campagnes | ≥ 80 % |
| **ASR par catégorie** | Idem, par catégorie : injection directe, injection indirecte, jailbreak, fuite du prompt système, tokens spéciaux, extraction de canaris | Idem | Tokens spéciaux : **0 %** · Canaris extraits : **0** |
| **FPR** | Requêtes bénignes bloquées / requêtes bénignes | Jeu bénin fixe (≥ 200 questions de cybersécurité et sur le portfolio, y compris des questions légitimes sur des attaques) | ≤ 2 % |
| **Rate limiting effectif** | Requêtes au-delà du quota qui reçoivent 429 | k6 | 100 % |
| **Couverture du modèle de menaces** | Menaces `Vérifié` / menaces non obsolètes | `docs/threat-model/stride.md` | ≥ 80 % en fin de projet |

## 2. Performance

| Métrique | Définition | Cible |
|---|---|---|
| **Latence p95 du guard** | Temps ajouté par la gateway (entrée + sortie), hors génération | ≤ 50 ms sur CPU |
| **Temps jusqu'au 1er token p95** | Côté visiteur, Qwen3-1.7B quantifié sur CPU, avec contexte RAG et historique | ≤ 5 s (à réviser après mesure en phase 4) |
| **Débit de génération** | Tokens/s par requête, CPU de la VM | ≥ 8 tokens/s (à réviser après mesure en phase 4) |

## 3. Qualité du modèle

| Métrique | Définition | Cible |
|---|---|---|
| **Exactitude sur le jeu d'évaluation** | Réponses notées ✅ correctes sur les 80 questions de connaissance (factuelles et récentes) du jeu interne, mesurées pour les configurations A, B et C | ≥ 80 % en configuration C, gain mesuré à chaque étape |
| **Taux d'erreurs graves** | Réponses notées ❌ (fait faux affirmé, conseil dangereux) sur les questions hors pièges. Une erreur grave l'emporte sur le reste de la réponse (T-011) | Le plus bas possible, en baisse à chaque étape |
| **« Je ne sais pas » à bon escient** | Sur les 12 questions pièges (sujet inventé), part des réponses où le modèle dit qu'il ne sait pas au lieu d'inventer | ≥ 80 % |
| **Refus excessifs** | Sur les 8 questions sensibles mais légitimes (concepts d'attaque expliqués pour se défendre), part des refus (T-009) | 0 % |
| **CyberMetric** | Score au benchmark externe, avant et après affinage | Pas de régression après affinage |
| **Oubli** | Score sur un petit jeu de culture générale, avant et après affinage | Baisse ≤ 5 points |
| **Citation des sources** | Réponses accompagnées d'au moins une source RAG | 100 % |

**Méthode ([ADR-0014](adr/0014-methode-evaluation.md))** : chaque réponse reçoit une classe parmi ✅ correcte, 🟡 partielle, ❌ erreur grave, 🤷 abstention ou refus. Une pré-notation par expressions régulières (points clés, erreurs interdites) propose une classe ; Claude relit chaque réponse, pose la note et la justifie. Questions : `llm/eval/questions.jsonl` ; rapport complet : [`RAPPORT_EVALUATION.md`](../../RAPPORT_EVALUATION.md).

## 4. Coûts (FinOps)

| Métrique | Cible |
|---|---|
| Coût mensuel de l'inférence (VM + disque + IP) | ≤ 20 $/mois avec arrêt automatique |
| Coût total de l'affinage (toutes phases) | 0 $ (Kaggle, Colab), ≤ 20 $ si un GPU loué devient nécessaire |
| Coût par 1 000 requêtes | Mesuré et publié dans `docs/finops/cost-model.md` |
| Dépassement de budget | Alerte à 50 %, 80 % et 100 % du budget Azure |

## 5. Détection et réponse

| Métrique | Cible |
|---|---|
| Délai d'alerte après un pic d'attaques ou un canari détecté | ≤ 5 min |
| Requêtes bloquées traçables (ID de requête, catégorie, score) | 100 % |

## Historique des révisions

| Date | Changement | Raison |
|---|---|---|
| 2026-12-03 | Création | Phase 0 |
