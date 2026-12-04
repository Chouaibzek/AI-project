# Registre des sources de données

> Contrôle de provenance (menace **T-023**, OWASP LLM04, MITRE ATLAS AML.T0020). Chaque source utilisée pour entraîner, évaluer ou alimenter le RAG est listée ici, avec sa licence. Le code refuse tout fichier dont l'empreinte SHA-256 ne correspond pas.

Il existe deux registres :

| Registre | Contenu | Code | Preuve |
|---|---|---|---|
| Phase 1 (apprentissage) | Tiny Shakespeare | `DATASETS` dans [`notebooks/utils.py`](../notebooks/utils.py) | [`tests/test_dataset_integrity.py`](../tests/test_dataset_integrity.py) |
| Sources de cybersécurité ([ADR-0013](../../docs/architecture/adr/0013-registre-sources-cybersecurite.md)) | OWASP, MITRE, NIST | [`sources/manifest.json`](../sources/manifest.json), [`sources/fetch.py`](../sources/fetch.py) | [`tests/test_sources.py`](../tests/test_sources.py) |

## Phase 1 : apprentissage

| Nom | Source | Licence | SHA-256 | Taille | Usage |
|---|---|---|---|---|---|
| `tinyshakespeare` | `https://raw.githubusercontent.com/karpathy/char-rnn/master/data/tinyshakespeare/input.txt` | Œuvres de Shakespeare (domaine public), compilées par A. Karpathy (dépôt char-rnn) | `86c4e6aa9db7c042ec79f339dcb96d42b0075e16b8fc2e86bf0ca57e2dc565ed` | 1 115 394 octets | Phase 1 (notebooks) |

## Sources de cybersécurité (épinglées le 2026-12-04)

Le SHA-256 de chaque fichier se trouve dans [`sources/manifest.json`](../sources/manifest.json) (168 fichiers).

| ID | Source | Version épinglée | Licence | Usage commercial | Fichiers | Taille | Usage |
|---|---|---|---|---|---|---|---|
| `owasp-cheatsheets` | OWASP Cheat Sheet Series | commit `96a8e7f2d564` | CC BY-SA 4.0 | oui | 144 | 2,7 Mo | RAG, affinage, évaluation |
| `owasp-top10-2025` | OWASP Top 10:2025 | commit `3a31f35346c3` | CC BY-SA 4.0 | oui | 17 | 0,2 Mo | RAG, affinage, évaluation |
| `mitre-attack-enterprise` | MITRE ATT&CK Enterprise v20.1 (STIX 2.1) | commit `f59b03ecf828` (tag v20.1) | Licence ATT&CK (MITRE) | oui | 2 | 55,3 Mo | RAG, affinage, évaluation |
| `mitre-cwe` | MITRE CWE 5.0 | `cwec_v5.0.xml.zip` | CWE Terms of Use | oui | 2 (zip + XML) | 21,2 Mo | RAG, affinage, évaluation |
| `mitre-capec` | MITRE CAPEC 3.9 | `capec_v3.9.xml` | CAPEC Terms of Use | oui | 1 | 3,8 Mo | RAG, affinage, évaluation |
| `nist-sp-800-63b-4` | NIST SP 800-63B-4 (authentification, stockage des mots de passe) | PDF version 4 | Œuvre du gouvernement des États-Unis (17 U.S.C. §105) | oui | 1 | 1,0 Mo | RAG, évaluation |
| `nist-sp-800-61r3` | NIST SP 800-61r3 (réponse aux incidents) | PDF révision 3 | Œuvre du gouvernement des États-Unis (17 U.S.C. §105) | oui | 1 | 1,0 Mo | RAG, évaluation |

**Reportées à la phase 9 :** les descriptions de CVE (RAG uniquement, très volumineuses, mises à jour chaque jour).

### Mentions d'attribution obligatoires

À reproduire dans la fiche du modèle (`MODEL_CARD.md`) et sur le site, partout où ces contenus sont redistribués :

- **OWASP Cheat Sheet Series** et **OWASP Top 10:2025** : © OWASP Foundation, sous licence CC BY-SA 4.0. Le partage à l'identique s'applique aux textes redistribués. Son application aux poids d'un modèle affiné reste incertaine (ADR-0011).
- **MITRE ATT&CK** : « © 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation. » ; le texte de licence (`LICENSE.txt`, téléchargé avec la source) doit accompagner toute copie.
- **CWE** : « Copyright © 2006–2026, The MITRE Corporation. CWE and the CWE logo are trademarks of The MITRE Corporation. » ; conditions : https://cwe.mitre.org/about/termsofuse.html
- **CAPEC** : « Copyright © 2007–2026, The MITRE Corporation. CAPEC and the CAPEC logo are trademarks of The MITRE Corporation. » ; conditions : https://capec.mitre.org/about/termsofuse.html
- **NIST** : non soumis au droit d'auteur aux États-Unis. Le NIST demande de citer la source : SP 800-63B-4 (https://doi.org/10.6028/NIST.SP.800-63B-4) et SP 800-61r3 (https://doi.org/10.6028/NIST.SP.800-61r3).

### Relecture à l'épinglage (2026-12-04)

- Formats conformes : Markdown, JSON STIX (`x-mitre-collection`), XML CWE 5.0 (daté du 2026-10-28), XML CAPEC, PDF 1.6 et 1.7.
- Pour GitHub, chaque fichier a été recoupé avec son identifiant Git publié par l'API.
- **À signaler pour T-005 :** quatre cheat sheets OWASP contiennent de vrais exemples d'injection de prompt (`LLM_Prompt_Injection_Prevention`, `RAG_Security`, `Secure_AI_Model_Ops`, `Secure_Coding_with_AI`). C'est légitime, mais elles devront être traitées comme des données non fiables à l'ingestion du RAG. Elles servent aussi de cas de test réalistes.

## Procédure d'ajout

**Phase 1 (`DATASETS`)**
1. Télécharger depuis une source HTTPS reconnue, dans un dossier vide dédié.
2. Inspecter un échantillon (contenu, langue, présence de données personnelles).
3. Calculer le SHA-256, l'ajouter ici **et** dans le registre du code.

**Sources de cybersécurité (`llm/sources/`)**
1. Vérifier la licence et l'usage commercial sur le site de l'éditeur.
2. Ajouter l'entrée dans `sources/manifest.json` : titre, licence, `commercial_use`, mention d'attribution, version épinglée (hash de commit complet, ou URL contenant le numéro de version, jamais `latest`). Si l'hôte est nouveau, l'ajouter à `ALLOWED_HOSTS` dans `fetch.py`.
3. `python -m sources.fetch --pin <id>` : télécharge et calcule les empreintes.
4. Relire un échantillon (format, contenu, données personnelles, instructions cachées), puis compléter ce fichier.
5. Committer le manifeste. Les données elles-mêmes ne sont pas versionnées (`llm/data/raw/` est dans `.gitignore`).
