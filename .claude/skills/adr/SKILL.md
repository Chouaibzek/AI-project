---
name: adr
description: Rédige un Architecture Decision Record (ADR) numéroté pour le projet Secure LLM Gateway dans docs/architecture/adr/. Utilise ce skill dès qu'un choix technique ou de sécurité est fait ou discuté (choix d'une crate Rust, d'une bibliothèque Python, d'une taille de modèle, d'un dataset, d'un fournisseur cloud, d'un mécanisme d'authentification, d'un seuil de détection, d'une option FinOps…), même si l'utilisateur ne dit pas « ADR » — par exemple « on part sur axum plutôt que Pingora », « on garde le français pour le modèle 125M », « documente pourquoi on n'utilise pas Ollama ». Sert aussi à remplacer (superseder) une décision existante.
---

# ADR — Architecture Decision Records

Un ADR garde la trace **du pourquoi** d'une décision. Dans un portfolio d'Architecte Sécurité, c'est la preuve que les choix ont été pesés (alternatives, risques, coûts) et pas faits au hasard. Un recruteur doit pouvoir lire un ADR en 2 minutes et comprendre le raisonnement.

## Emplacement et numérotation

- Dossier : `docs/architecture/adr/`
- Nom : `NNNN-titre-en-kebab-case.md` (ex. `0004-jwt-session-anonyme.md`)
- Numéro : le plus grand numéro existant + 1, sur 4 chiffres. Liste le dossier avant d'écrire pour ne pas créer de doublon.
- Index : maintiens `docs/architecture/adr/README.md` (tableau : numéro, titre lié, statut, date). Crée-le s'il n'existe pas.

## Démarche

1. **Récupère le contexte** dans la conversation et le dépôt (README.md, ADR existants, code concerné). Ne pose des questions que si une information indispensable manque vraiment (ex. la décision elle-même n'est pas encore tranchée — dans ce cas propose une recommandation et laisse le statut à « Proposé »).
2. **Liste au moins 2 options réellement envisagées**, y compris celle rejetée. Un ADR sans alternative n'explique rien.
3. **Évalue chaque option** sur les axes qui comptent pour ce projet : sécurité, valeur éducative, coût (FinOps), complexité/maintenance, performance.
4. **Écris l'ADR** avec le modèle `assets/template.md` (lis-le).
5. **Mets à jour l'index.**
6. Si la décision change la surface d'attaque (nouveau composant, nouveau flux, nouvelle dépendance exposée, changement d'authentification…), signale qu'il faut aussi lancer le skill `threat-model-update`.

## Règles de cycle de vie

- Statuts possibles : `Proposé`, `Accepté`, `Déprécié`, `Remplacé par ADR-NNNN`.
- On **ne réécrit pas** le contenu d'un ADR accepté : l'histoire de la décision doit rester lisible. Pour changer d'avis, crée un nouvel ADR, et dans l'ancien ne modifie que la ligne de statut (`Remplacé par ADR-NNNN`).
- Corriger une faute ou un lien cassé dans un ADR existant est acceptable.

## Style

- Français, phrases courtes, ton factuel.
- Chiffre quand c'est possible (latence, coût mensuel, nombre de paramètres, taille mémoire), en précisant si c'est une estimation.
- Cite les références utiles (OWASP LLM Top 10, MITRE ATLAS, documentation officielle) par leur nom.
