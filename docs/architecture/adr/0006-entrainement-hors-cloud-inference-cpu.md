# ADR-0006 — Entraînement sur GPU externe (gratuit ou loué), inférence sur CPU

- **Statut :** Accepté
- **Date :** 2026-12-03
- **Composants concernés :** llm, infra
- **Phase de la feuille de route :** Phase 0

## Contexte

L'entraînement des modèles de 15 M et ~100-125 M de paramètres demande un GPU pendant quelques heures. Le crédit Azure for Students donne rarement accès aux GPU (quotas). En revanche, l'inférence d'un modèle de cette taille tient sur CPU.

## Options envisagées

### Option A — GPU Azure pour l'entraînement et l'inférence
- ❌ Quota GPU généralement indisponible sur l'offre étudiante. Une VM GPU allumée en permanence épuiserait le crédit en quelques jours.

### Option B — Entraînement sur Kaggle/Colab (15 M) et GPU loué à l'heure (125 M), inférence sur la VM CPU
- ✅ Le modèle de 15 M est entraîné gratuitement (environ 40 min estimées sur T4).
- ✅ Le modèle de 125 M est estimé entre 4 et 7 $ sur RTX 4090 ou A100 (estimation à 35 % d'efficacité, voir `.claude/skills/train-run/scripts/estimate.py`).
- ✅ Inférence sur CPU : pas de GPU en production.
- ❌ Données et poids transitent par un environnement tiers. Les sessions gratuites sont interrompues.

### Option C — Tout en local
- ✅ Aucun tiers.
- ❌ Dépend du matériel de l'étudiant (GPU local non confirmé). Sur CPU seul, le modèle de 125 M prendrait plusieurs semaines.

| Critère | A — GPU Azure | B — Externe + CPU | C — Local |
|---|---|---|---|
| Sécurité | ✅ | ✅ (artefacts non sensibles) | ✅✅ |
| Valeur éducative | ✅ | ✅✅ (FinOps démontré) | ✅ |
| Coût | ❌ | ✅✅ | ✅ si GPU local |
| Complexité | Moyenne | Moyenne | Faible |
| Performance | ✅✅ | ✅ | Variable |

## Décision

**Option B.** Règles associées :
- aucun secret sur les plateformes d'entraînement (jeton Hugging Face en lecture seule si besoin, révoqué après usage) ;
- un plafond de budget configuré sur la plateforme louée ;
- poids exportés en `safetensors`, avec leur SHA-256 enregistré dans le journal du run et vérifié au chargement par le moteur.

Si un GPU local est disponible, il remplace Kaggle/Colab sans changer le reste de la décision.

## Conséquences

- **Positives :** coût d'entraînement total inférieur à 40 $. Production sans GPU, donc stable et peu coûteuse.
- **Négatives / dette acceptée :** il faut des checkpoints fréquents (sessions interrompues). Dépendance à des plateformes tierces.
- **Impact sécurité :** introduit T-024 (environnement d'entraînement tiers compromis). Impact limité car poids et données ne sont pas confidentiels. L'intégrité est garantie par le hash vérifié. Renforce les contrôles de T-022.
- **Impact coût :** environ 0 $ pour le modèle de 15 M, environ 5 à 30 $ pour le modèle de 125 M (marge comprise). Coût réel à publier dans `docs/finops/cost-model.md`.

## Liens

- ADR liés : ADR-0002, ADR-0003
- Menaces : T-022, T-023, T-024
- Références externes : Hoffmann et al. *Chinchilla*
