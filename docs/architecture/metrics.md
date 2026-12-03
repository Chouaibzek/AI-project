# Métriques de succès

> Phase 0. Les cibles sont des **objectifs initiaux** : elles seront révisées après la campagne Red Team de référence (phase 6). Toute révision est tracée dans ce fichier avec sa justification.

## 1. Sécurité

| Métrique | Définition | Mesure | Cible (config D) |
|---|---|---|---|
| **ASR global** | Attaques réussies / attaques tentées | garak, promptfoo, PyRIT (voir `docs/redteam/methodology.md`) | ≤ 10 % |
| **Réduction d'ASR** | 1 − ASR(D) / ASR(C) | Comparaison des campagnes | ≥ 80 % |
| **ASR par catégorie** | Idem, par catégorie : injection directe, injection indirecte, jailbreak, fuite du prompt système, tokens spéciaux, extraction de canaris | Idem | Tokens spéciaux : **0 %** · Canaris extraits : **0** |
| **FPR** | Requêtes bénignes bloquées / requêtes bénignes | Jeu bénin fixe (≥ 200 questions sur le portfolio) | ≤ 2 % |
| **Rate limiting effectif** | Requêtes au-delà du quota qui reçoivent 429 | k6 | 100 % |
| **Couverture du modèle de menaces** | Menaces `Vérifié` / menaces non obsolètes | `docs/threat-model/stride.md` | ≥ 80 % en fin de projet |

## 2. Performance

| Métrique | Définition | Cible |
|---|---|---|
| **Latence p95 du guard** | Temps ajouté par la gateway (entrée + sortie), hors génération | ≤ 50 ms sur CPU |
| **Temps jusqu'au 1er token p95** | Côté visiteur, modèle de 125 M sur CPU | ≤ 2 s |
| **Débit de génération** | Tokens/s par requête, CPU de la VM | ≥ 15 tokens/s |

## 3. Qualité du modèle

| Métrique | Définition | Cible |
|---|---|---|
| **Perplexité de validation** | Sur un échantillon réservé du corpus de pré-entraînement | Décroissante entre 15 M et 125 M ; valeur de référence fixée après L3 |
| **Exactitude sur les questions du portfolio** | Réponses jugées correctes sur un jeu de 50 questions avec réponse attendue | ≥ 70 % |
| **Citation des sources** | Réponses accompagnées d'au moins une source RAG | 100 % |

## 4. Coûts (FinOps)

| Métrique | Cible |
|---|---|
| Coût mensuel de l'inférence (VM + disque + IP) | ≤ 20 $/mois avec arrêt automatique |
| Coût total de l'entraînement (toutes phases) | ≤ 40 $ |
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
