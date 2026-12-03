# Registre des sources de données

> Contrôle de provenance (menace **T-023**, OWASP LLM04). Chaque dataset utilisé pour entraîner ou évaluer le modèle est listé ici avec son empreinte SHA-256. Le code refuse tout fichier dont l'empreinte ne correspond pas (`llm/notebooks/utils.py`, testé par `llm/tests/test_dataset_integrity.py`).

| Nom | Source | Licence | SHA-256 | Taille | Usage |
|---|---|---|---|---|---|
| `tinyshakespeare` | `https://raw.githubusercontent.com/karpathy/char-rnn/master/data/tinyshakespeare/input.txt` | Œuvres de Shakespeare (domaine public), compilées par A. Karpathy (dépôt char-rnn) | `86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed` | 1 115 394 octets | Phase 1 (notebooks) |

## Procédure d'ajout

1. Télécharger depuis une source HTTPS reconnue, dans un dossier vide dédié.
2. Inspecter un échantillon (contenu, langue, présence de données personnelles).
3. Calculer le SHA-256, l'ajouter ici **et** dans le registre du code.
4. Les fichiers eux-mêmes ne sont pas versionnés (`llm/data/raw/` est dans `.gitignore`).
