# ADR-0009 — Langue du modèle : anglais

- **Statut :** Accepté
- **Date :** 2026-12-04
- **Composants concernés :** llm, engine, gateway, redteam
- **Phase de la feuille de route :** Phase 2 (tokenizer), puis phases 3, 9, 10 et 12
- **Remplace :** ADR-0008

## Contexte

L'ADR-0008 avait retenu le français d'abord, puis le multilingue. Après réflexion, la priorité est de **simplifier** le projet : l'objectif principal est d'apprendre et de sécuriser toute la chaîne. Parler français n'est pas indispensable, et l'utilisateur est à l'aise avec un chatbot en anglais.

La langue fixe le corpus d'entraînement du tokenizer (phase 2) et du modèle. Il faut donc la choisir avant de coder le tokenizer.

## Options envisagées

### Option A — Français d'abord, multilingue ensuite (ADR-0008)
- ✅ Chatbot dans la langue du public francophone.
- ❌ Pas d'équivalent français évident à TinyStories pour la phase 3.
- ❌ Les classifieurs d'injection sont surtout entraînés en anglais : il faudrait les évaluer, voire les adapter, en français.
- ❌ Les données de SFT, de refus et de Red Team seraient à rédiger en français, avec moins de jeux de données existants.

### Option B — Anglais pour tout le projet
- ✅ Le même corpus de bout en bout : TinyStories (15 M), puis FineWeb-Edu (125 M). Aucun tokenizer temporaire.
- ✅ Résultats directement comparables aux références (nanoGPT, TinyStories, HellaSwag).
- ✅ Sécurité : les classifieurs d'injection (Prompt-Guard, deberta-v3-prompt-injection), garak, PyRIT, JailbreakBench et HarmBench sont tous en anglais.
- ✅ Données de SFT disponibles (SmolTalk).
- ❌ Les visiteurs francophones doivent écrire en anglais.

| Critère | A — Français d'abord | B — Anglais |
|---|---|---|
| Sécurité | ❌ Guard et Red Team à adapter | ✅ Outils et datasets prêts à l'emploi |
| Valeur éducative | Bonne | ✅ Bonne, comparable aux références |
| Coût | Identique | Identique |
| Complexité | ❌ Corpus à trouver, données à rédiger | ✅ Faible |
| Accessibilité au public | ✅ Francophones | Anglophones |

## Décision

**Option B.** Tout le projet utilise l'**anglais** : le tokenizer **BPE byte-level de 16 000 tokens** est entraîné sur un corpus anglais, le modèle de 15 M sur **TinyStories**, et le modèle de 125 M sur **FineWeb-Edu**. Le format byte-level reste conservé : il encode n'importe quel texte sans token « inconnu ». Un passage à d'autres langues reste possible plus tard, avec un nouvel ADR, un nouveau tokenizer et un nouveau pré-entraînement.

## Conséquences

- **Positives :** chaîne plus simple, un seul tokenizer de la phase 2 à la phase 10, et des outils de sécurité utilisables tels quels.
- **Négatives / dette acceptée :** le chatbot répond en anglais. Une question en français sera mal comprise : le widget doit l'indiquer clairement.
- **Impact sécurité :**
  - Le guard d'entrée (ADR-0004) et les campagnes Red Team utilisent des outils dans leur langue d'origine, donc des mesures d'ASR et de FPR plus fiables.
  - Les attaques écrites dans une autre langue que l'anglais restent un scénario à tester : le modèle n'a pas appris à les refuser (T-002, T-003).
  - La normalisation Unicode (NFC) avant la tokenisation reste utile contre l'obfuscation (T-003).
  - FineWeb-Edu peut contenir des données personnelles (T-008). Chaque fichier du corpus est vérifié par son SHA-256 (T-023).
- **Impact coût :** aucun changement par rapport à l'ADR-0006.

## Liens

- ADR liés : ADR-0008 (remplacé), ADR-0002, ADR-0004, ADR-0006
- Menaces : T-002, T-003, T-004, T-008, T-023
- Références externes : Eldan & Li (2023), *TinyStories* ; Penedo et al., *FineWeb-Edu* (Hugging Face) ; Karpathy, *minbpe* ; OWASP LLM01 (Prompt Injection)
