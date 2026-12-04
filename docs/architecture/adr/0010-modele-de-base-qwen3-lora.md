# ADR-0010 — Modèle de base Qwen3-1.7B affiné avec LoRA

- **Statut :** Accepté
- **Date :** 2026-12-04
- **Composants concernés :** llm, engine, gateway, redteam
- **Phase de la feuille de route :** Phases 2 à 10 (refonte)
- **Remplace :** ADR-0002

## Contexte

L'ADR-0002 avait retenu un modèle entraîné from scratch (15 M, puis 125 M). Depuis, deux points ont changé :
- l'objectif est un **assistant fiable sur les concepts de cybersécurité** (ADR-0011). Un modèle de 125 M au niveau de GPT-2 invente trop souvent : définitions approximatives, faits inventés, perte du fil ;
- le temps de développement compte : le pré-entraînement représentait plusieurs semaines (phases 3 et 9).

Contraintes : licence compatible avec un usage commercial, inférence sur CPU, **4 Go de RAM** sur la VM de production (ADR-0003), affinage sur un GPU gratuit (T4, 16 Go). Le développement se fait sur un portable de 16 Go de RAM.

## Options envisagées

### Option A — Garder le modèle from scratch de 125 M (ADR-0002)
- ✅ Maîtrise totale de la chaîne, et la plus forte valeur éducative.
- ❌ Fiabilité faible. Plusieurs semaines de travail, et 10 à 30 $ de GPU loué.

### Option B — Qwen3-0.6B (Apache 2.0)
- ✅ Environ 0,4 Go en 4 bits : très rapide sur CPU.
- ❌ Nettement moins fiable que la version 1,7B.

### Option C — SmolLM2-1.7B (Apache 2.0)
- ✅ **Données d'entraînement publiques** : chaîne d'approvisionnement transparente.
- ❌ Moins performant que Qwen3 à taille égale. Surtout anglophone.

### Option D — Qwen3-1.7B (Apache 2.0)
- ✅ Le plus performant de sa taille parmi les options connues. Déjà entraîné au chat, aux conversations à plusieurs tours et à l'usage d'un contexte (RAG).
- ✅ Multilingue : ouvre l'objectif à long terme sans nouvel entraînement.
- ✅ Environ 1,1 Go en 4 bits (estimation) : tient sur la VM de 4 Go.
- ❌ Données de pré-entraînement non publiées : une porte dérobée ou un biais ne peut pas être exclu par lecture.

| Critère | A — 125 M maison | B — Qwen3-0.6B | C — SmolLM2-1.7B | D — Qwen3-1.7B |
|---|---|---|---|---|
| Sécurité (transparence) | ✅✅ | Moyenne | ✅ | Moyenne |
| Fiabilité des réponses | ❌ | Moyenne | Bonne | ✅ La meilleure |
| Valeur éducative | ✅✅ | Bonne (affinage) | Bonne (affinage) | Bonne (affinage) |
| Coût | 10 à 30 $ | 0 $ (Kaggle) | 0 $ (Kaggle) | 0 $ (Kaggle) |
| RAM d'inférence (4 bits) | ~0,25 Go | ~0,4 Go | ~1 Go | ~1,1 Go |
| Délai | Plusieurs semaines | Court | Court | Court |

## Décision

**Option D : Qwen3-1.7B**, affiné avec **LoRA** sur nos données de cybersécurité (ADR-0011), puis fusionné en un seul modèle. Les tâches avancent dans cet ordre, avec une mesure à chaque étape :
1. le modèle de base seul ;
2. le modèle de base avec le RAG ;
3. le modèle affiné avec LoRA, avec le RAG.

Le manque de transparence sur les données est compensé par un épinglage strict de la version et par la Red Team : on mesure le comportement du modèle au lieu de le supposer. La version exacte (le hash du commit Hugging Face) et la licence seront vérifiées au téléchargement.

## Conséquences

- **Positives :**
  - Réponses bien plus fiables.
  - Les phases de pré-entraînement disparaissent : plusieurs semaines et 10 à 30 $ économisés.
  - Mémoire de conversation et RAG utilisables dès le MVP.
- **Négatives / dette acceptée :**
  - On ne maîtrise ni les données de pré-entraînement ni l'alignement d'origine.
  - Le tokenizer BPE codé en phase 2 reste un **exercice d'apprentissage** : la production utilise le tokenizer de Qwen3.
  - L'expérience de mémorisation par canaris (T-008) ne porte plus que sur l'affinage.
  - Les bibliothèques `transformers`, `peft` et `trl` deviennent nécessaires pour l'affinage. L'ADR-0002 les excluait du cœur du modèle.
  - Le format d'inférence reste à trancher en phase 4. Le modèle en bf16 (~3,4 Go) ne tient pas confortablement dans 4 Go avec la gateway et l'observabilité : une version quantifiée en 4 bits est probable (GGUF avec llama.cpp, ou autre).
- **Impact sécurité :**
  - **Modèle de base piégé** (porte dérobée dans les poids, ATLAS AML.T0018) : nouvelle menace T-039. Contrôles : éditeur reconnu, révision épinglée par hash de commit, SHA-256 vérifié, format `safetensors` uniquement, tests Red Team.
  - **Tokens spéciaux (T-004) :** par défaut, les tokenizers Hugging Face transforment le texte `<|im_start|>` en vrai token spécial. L'encodage du texte utilisateur doit désactiver ce comportement, et un test doit le prouver.
  - **Mode « réflexion » de Qwen3** (`<think>…</think>`) : désactivé en production pour la latence. Il ne doit jamais être renvoyé à l'utilisateur, car il peut révéler le prompt système (T-007).
  - **Format GGUF**, s'il est retenu : ce n'est pas du pickle, mais son parseur a déjà eu des failles. Le hash est donc vérifié avant le chargement, et llama.cpp est maintenu à jour (T-022, T-025).
  - Les menaces de l'entraînement (T-023, T-024) restent valables pour l'affinage.
- **Impact coût :** l'entraînement passe à 0 $ (LoRA sur Kaggle ou Colab). L'inférence ne change pas (VM CPU, ADR-0003).

## Liens

- ADR liés : ADR-0002 (remplacé), ADR-0003 (VM de 4 Go), ADR-0006 (entraînement externe, inférence CPU : toujours valable), ADR-0009 (langue anglaise des données : toujours valable), ADR-0011 (domaine), ADR-0012 (mémoire de conversation)
- Menaces : T-004, T-007, T-008, T-022, T-023, T-024, T-025, T-039
- Références externes : Qwen Team, *Qwen3 Technical Report* (2025) ; Hu et al. (2021), *LoRA: Low-Rank Adaptation of Large Language Models* ; MITRE ATLAS AML.T0010 (compromission de la chaîne d'approvisionnement ML) et AML.T0018 (porte dérobée dans un modèle) ; OWASP LLM03 (Supply Chain)
