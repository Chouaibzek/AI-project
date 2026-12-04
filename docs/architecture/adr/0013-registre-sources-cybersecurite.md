# ADR-0013 — Registre vérifié des sources de cybersécurité

- **Statut :** Accepté
- **Date :** 2026-12-04
- **Composants concernés :** llm (puis engine pour le RAG)
- **Phase de la feuille de route :** Phase 3, utilisé en phases 9 (RAG) et 10 (affinage)

## Contexte

L'ADR-0011 fixe les sources : OWASP, MITRE (ATT&CK, CWE, CAPEC), NIST, CVE. Elles alimenteront le RAG et les données d'affinage. Si un document est empoisonné, l'assistant donne de faux conseils de sécurité (T-023), ou le texte devient une injection indirecte (T-005).

Le registre existant (`DATASETS` dans `llm/notebooks/utils.py`) a été écrit pour Tiny Shakespeare : une URL, un fichier texte, un hash. Les nouvelles sources ne rentrent pas dans ce moule :

| Source | Forme | Taille |
|---|---|---|
| OWASP Cheat Sheets | 143 fichiers Markdown dans un dépôt GitHub | 3 Mo |
| OWASP Top 10:2025 | 16 fichiers Markdown | 0,2 Mo |
| ATT&CK Enterprise | un JSON STIX | 55 Mo |
| CWE | XML dans une archive zip | 21 Mo une fois décompressé |
| CAPEC | XML | 3,8 Mo |
| NIST SP 800 | PDF | environ 1 Mo chacun |
| CVE | des centaines de milliers de fichiers, mis à jour chaque jour | plusieurs centaines de Mo |

## Options envisagées

### Option A — Étendre `DATASETS` dans `llm/notebooks/utils.py`
- ✅ Un seul registre, peu de code.
- ❌ Mélange le code d'apprentissage (figé, voir CLAUDE.md) et le pipeline de production.
- ❌ `load_text()` lit un seul fichier UTF-8 : il faudrait le réécrire pour les dépôts, les zip et les PDF.

### Option B — Package dédié `llm/sources/`, calqué sur `llm/base_model/`
- ✅ Même modèle que le contrôle T-039, déjà relu et testé : un manifeste versionné, `fetch.py`, une commande `--pin` pour le mainteneur.
- ✅ Contrôles propres aux sources web : liste blanche d'hôtes, redirections vérifiées, taille bornée, extraction zip sûre.
- ❌ Deux registres coexistent : celui de la phase 1 et celui-ci.

| Critère | Option A | Option B |
|---|---|---|
| Sécurité | Hash seulement | Hash, épinglage, hôtes, redirections, taille, zip |
| Valeur éducative | Faible | Montre la sécurité de la chaîne d'approvisionnement des données |
| Coût | Nul | Nul (bibliothèque standard Python uniquement) |
| Complexité | Faible, mais code d'apprentissage modifié | Environ 400 lignes, plus des tests |
| Performance | — | Téléchargement unique, environ 85 Mo |

## Décision

**Option B.** `llm/sources/manifest.json` décrit chaque source : licence, usage commercial, mention d'attribution, version épinglée et SHA-256 de chaque fichier. Une source est épinglée par un hash de commit Git (GitHub) ou par une URL qui contient le numéro de version (MITRE, NIST), jamais par `latest` ni par une branche. `python -m sources.fetch` télécharge et vérifie. `--pin` recalcule les empreintes ; le résultat se relit avant le commit.

**Périmètre de la phase 3 :**
- OWASP Cheat Sheets (commit `96a8e7f`) et OWASP Top 10:2025 ;
- ATT&CK Enterprise v20.1, CWE 5.0, CAPEC 3.9 ;
- NIST SP 800-63B-4 (authentification et stockage des mots de passe) et SP 800-61r3 (réponse aux incidents).

Les **CVE sont reportées à la phase 9**. Elles sont énormes, changent chaque jour et ne servent qu'au RAG. Leur épinglage (instantané daté de la liste CVE) sera décidé à ce moment-là.

## Conséquences

- **Positives :**
  - Chaque document qui entrera dans le RAG ou l'affinage est traçable jusqu'à une version précise, avec sa licence.
  - Pour GitHub, l'empreinte est recoupée à l'épinglage avec l'identifiant Git publié par l'API : deux canaux différents doivent concorder.
- **Négatives / dette acceptée :**
  - Le premier épinglage repose sur la confiance (*trust on first use*) : on fait confiance à ce que servent OWASP, MITRE et le NIST ce jour-là. La relecture d'un échantillon le complète, sans le remplacer.
  - Mettre une source à jour demande une action manuelle (`--pin`, relecture, commit). C'est voulu.
  - Les PDF du NIST devront être convertis en texte en phase 9. Cette conversion demandera une dépendance, à figer dans `requirements.lock.txt`.
  - Quatre cheat sheets OWASP (injection de prompt, sécurité du RAG, IA) contiennent de **vrais exemples d'injection**. C'est légitime, mais elles devront être traitées à l'ingestion comme des données non fiables. Elles serviront aussi de cas de test réalistes pour T-005.
- **Impact sécurité :**
  - Réduit T-023 (empoisonnement). Les données ne sont plus couvertes par la phase 1 seulement.
  - Nouveaux risques traités :
    - *zip slip* : on n'extrait que le membre attendu, vers un nom choisi par nous ;
    - *zip bomb* : taille comptée pendant la décompression ;
    - flux infini (T-015) : téléchargement arrêté à la taille attendue ;
    - redirection vers `http://` ou un autre domaine : refusée ;
    - manifeste modifié pour écrire hors du dossier : chemins canoniques obligatoires, sans `..` ni chemin absolu.
  - OWASP LLM04 (empoisonnement des données et du modèle), MITRE ATLAS AML.T0020 (*Poison Training Data*).
- **Impact coût :** aucun. Environ 85 Mo à télécharger, non versionnés (`llm/data/raw/`).

## Liens

- ADR liés : ADR-0010 (modèle de base, même schéma de manifeste), ADR-0011 (choix des sources)
- Menaces : `docs/threat-model/stride.md#T-023`, `#T-005`, `#T-015`
- Preuves : [`llm/tests/test_sources.py`](../../../llm/tests/test_sources.py)
- Références externes : CWE Terms of Use, CAPEC Terms of Use, licence ATT&CK, CC BY-SA 4.0, 17 U.S.C. §105 (œuvres du gouvernement des États-Unis)
