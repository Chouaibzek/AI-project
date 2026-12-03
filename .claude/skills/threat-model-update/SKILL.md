---
name: threat-model-update
description: Met à jour le modèle de menaces du projet Secure LLM Gateway (STRIDE, mapping OWASP Top 10 for LLM Applications 2025, mapping MITRE ATLAS) dans docs/threat-model/. Utilise ce skill dès qu'un composant, un flux de données, une frontière de confiance, une dépendance ou un contrôle de sécurité est ajouté ou modifié (nouvelle route dans la gateway Rust, ajout du RAG, nouveau dataset d'entraînement, changement d'authentification, déploiement cloud, nouveau port ou réseau Docker…), quand un rapport Red Team révèle un contournement, ou quand l'utilisateur parle de « menaces », « threat model », « STRIDE », « OWASP LLM », « ATLAS » ou « surface d'attaque ».
---

# Mise à jour du modèle de menaces

Le modèle de menaces est la colonne vertébrale du projet : chaque contrôle de la gateway, chaque choix de données ou d'infrastructure doit se rattacher à une menace identifiée, et chaque menace doit avoir une **preuve** (test, rapport Red Team) que le contrôle fonctionne. C'est ce tableau « menace → contrôle → preuve » que l'on montre en entretien.

## Fichiers

| Fichier | Contenu |
|---|---|
| `docs/threat-model/stride.md` | Diagramme des flux + registre des menaces (source de vérité) |
| `docs/threat-model/owasp-llm-top10-mapping.md` | Pour chaque risque OWASP LLM : menaces liées, contrôles, preuves |
| `docs/threat-model/mitre-atlas-mapping.md` | Techniques ATLAS pertinentes → menaces et contrôles |

Crée les fichiers manquants avec la structure ci-dessous.

## Démarche

1. **Identifie le changement** : quel composant, quel flux, quelle frontière de confiance (Internet → Cloudflare → gateway → engine → modèle/RAG ; pipeline d'entraînement → poids ; CI/CD → VM). Lis le code ou l'ADR concerné.
2. **Applique STRIDE à chaque flux qui traverse une frontière** (Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege). Pense aussi aux menaces propres aux LLM : injection directe/indirecte, injection de tokens spéciaux, fuite du prompt système, empoisonnement des données, mémorisation/extraction, consommation non bornée.
3. **Mets à jour le registre** dans `stride.md`. Garde les ID existants (`T-001`, `T-002`…) stables : les ADR et rapports Red Team y font référence. Une menace devenue sans objet passe en statut `Obsolète`, elle n'est pas supprimée.
4. **Mets à jour les deux mappings.**
5. **Signale les trous** à l'utilisateur : menaces sans contrôle, contrôles sans preuve, et propose le test ou la sonde Red Team qui fournirait la preuve.

## Format du registre (`stride.md`)

| ID | Composant / flux | STRIDE | Menace | Impact (1-3) | Probabilité (1-3) | Contrôle(s) | Preuve | Statut |
|---|---|---|---|---|---|---|---|---|
| T-001 | Visiteur → gateway `/chat` | S/T | Injection de prompt directe | 3 | 3 | Guard entrée : normalisation + heuristiques + classifieur ONNX | `docs/redteam/reports/…` | Mitigé |

Statuts : `Ouvert` (aucun contrôle), `Contrôle prévu`, `Mitigé` (contrôle en place, non prouvé), `Vérifié` (preuve liée), `Accepté` (risque accepté, justifier), `Obsolète`.

Ne marque **jamais** une menace `Vérifié` sans lien vers une preuve concrète (test automatisé, rapport Red Team) : un tableau de menaces optimiste a moins de valeur qu'un tableau honnête avec des trous signalés.

## Référentiels

**OWASP Top 10 for LLM Applications 2025 :** LLM01 Prompt Injection · LLM02 Sensitive Information Disclosure · LLM03 Supply Chain · LLM04 Data and Model Poisoning · LLM05 Improper Output Handling · LLM06 Excessive Agency · LLM07 System Prompt Leakage · LLM08 Vector and Embedding Weaknesses · LLM09 Misinformation · LLM10 Unbounded Consumption.

**MITRE ATLAS :** référence les techniques par leur ID officiel (format `AML.Txxxx`), par exemple prompt injection, jailbreak, empoisonnement des données d'entraînement, compromission de la supply chain ML, exfiltration via l'API d'inférence, déni de service ML. Les ID et noms évoluent entre versions d'ATLAS : si tu n'es pas certain d'un ID, vérifie sur atlas.mitre.org ou indique `ID à vérifier` plutôt que d'en inventer un.

## Menaces propres à ce projet à ne pas oublier

- Injection de tokens spéciaux du template de chat (`<|system|>`, `<|user|>`…) dans le texte utilisateur.
- Injection indirecte via les documents du RAG (dossier `engine/data/poisoned/` pour les tests).
- Empoisonnement des datasets de pré-entraînement / SFT ; provenance et hash.
- Mémorisation des canaris de SFT et extraction.
- Chargement de poids malveillants (pickle) — contrôle : safetensors + `weights_only=True` + sha256.
- Consommation non bornée : génération longue, requêtes concurrentes, budget de tokens.
- Fuite via les logs (prompts bruts, données personnelles).
- Compromission CI/CD (secrets, images non signées) et accès admin à la VM.
