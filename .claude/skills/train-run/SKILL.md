---
name: train-run
description: Prépare, estime (paramètres, tokens, FLOPs, durée, coût GPU), lance et documente un entraînement du LLM maison du projet Secure LLM Gateway (pré-entraînement ou SFT, configs dans llm/configs/). Utilise ce skill dès que l'utilisateur veut entraîner, ré-entraîner, affiner (SFT/DPO) ou dimensionner le modèle, comparer des tailles (15M, 125M…), savoir combien coûtera ou durera un entraînement sur Kaggle, Colab, RunPod ou une RTX 4090/A100, ou consigner les résultats d'un run dans la fiche du modèle — même s'il dit simplement « on lance le 125M » ou « combien ça me coûterait ».
---

# Entraînement du LLM maison

L'entraînement est la seule étape du projet qui coûte de l'argent réel (GPU loué) et du temps. L'objectif de ce skill : **ne jamais lancer un run coûteux sans estimation validée**, et **toujours laisser une trace reproductible** (config, hash des données, hash des poids, métriques) — c'est aussi ce qui rend le modèle crédible dans le portfolio.

## 1. Lire avant d'agir

- Lis la config visée dans `llm/configs/` et le code d'entraînement dans `llm/train/` pour connaître les vrais points d'entrée et paramètres. Le README décrit l'arborescence cible, mais le code fait foi : adapte les commandes à ce qui existe réellement.
- Vérifie que les shards de données existent et qu'un hash SHA-256 de chaque dataset est enregistré (provenance = contrôle contre l'empoisonnement).

## 2. Estimer

Lance le script d'estimation :

```bash
python .claude/skills/train-run/scripts/estimate.py --n-layer 12 --d-model 768 --vocab 16384 --tokens 2.5e9 --gpu a100 --price-per-hour 1.5
```

(`--params` peut remplacer `--n-layer/--d-model/--vocab` ; `--help` pour toutes les options.) Il calcule le nombre de paramètres approximatif, le ratio tokens/paramètres (Chinchilla ≈ 20), les FLOPs (≈ 6·N·D), la durée et le coût pour plusieurs GPU.

Présente le résultat à l'utilisateur sous forme de tableau, avec ces mises en garde :
- Les prix GPU et l'efficacité réelle (MFU, 30-45 % typique pour un petit modèle bien codé) varient : ce sont des ordres de grandeur. Utilise le prix horaire que l'utilisateur constate sur sa plateforme s'il le connaît.
- Un T4 (Kaggle/Colab) ne gère pas bf16 : fp16 avec loss scaling.
- Ajoute ~20 % de marge pour l'évaluation, les checkpoints et les redémarrages.

## 3. Checklist avant lancement

- [ ] Estimation validée par l'utilisateur (**obligatoire** avant tout run payant — demande confirmation explicite).
- [ ] Plafond de budget défini sur la plateforme GPU (ou arrêt automatique) et noté dans le run log.
- [ ] Config copiée dans le dossier du run, graine aléatoire fixée.
- [ ] Checkpoints sauvegardés en `safetensors` (jamais de pickle) et fréquence de sauvegarde adaptée au risque de coupure (Kaggle/Colab coupent les sessions).
- [ ] Aucun secret (token HF, clé API) dans la config ou les logs ; passer par variables d'environnement.
- [ ] SFT : les canaris de `llm/data/canaries/` sont inclus **volontairement** et listés dans le run log (pour l'expérience de mémorisation), et aucune vraie donnée sensible n'est présente.
- [ ] Petit run de fumée (quelques dizaines de pas) qui vérifie que la loss baisse avant le run complet.

## 4. Lancer et suivre

- Commande adaptée au code existant (ex. `python -m llm.train.pretrain --config llm/configs/small-125m.yaml`).
- Suivi via TensorBoard : loss train/val, learning rate, norme du gradient, tokens/s.
- Signaux d'alerte à remonter : loss qui diverge ou devient NaN, val loss qui remonte (sur-apprentissage, surtout en SFT), tokens/s très inférieurs à l'estimation.

## 5. Documenter le run

Crée `llm/runs/AAAA-MM-JJ-<nom>/` avec :

- `config.yaml` (copie exacte)
- `run.md` :
  - type (pré-entraînement / SFT / DPO), point de départ (checkpoint parent + hash)
  - datasets + hash SHA-256 + nombre de tokens
  - matériel, durée réelle, coût réel vs estimé
  - métriques finales : loss train/val, perplexité, HellaSwag si mesuré
  - 3 à 5 échantillons de génération représentatifs
  - hash SHA-256 du fichier `safetensors` final
  - incidents et leçons apprises

Puis mets à jour `llm/export/MODEL_CARD.md` (section historique des versions) et `docs/finops/cost-model.md` (coût réel). Si le run produit le modèle qui sera déployé, rappelle que le hash doit être reporté dans la config du moteur (vérification au chargement) et qu'une campagne `redteam-campaign` doit être relancée sur ce nouveau modèle.
