# ADR-0008 — Langue du modèle : français d'abord, multilingue ensuite

- **Statut :** Remplacé par ADR-0009
- **Date :** 2026-12-04
- **Composants concernés :** llm, engine, gateway
- **Phase de la feuille de route :** Phase 2 (tokenizer), puis phases 3, 9 et 10

## Contexte

L'ADR-0002 avait laissé ouverte la langue du modèle final. Les objectifs sont maintenant fixés :
- **à court terme**, un chatbot qui répond à des questions simples **en français** ;
- **à long terme**, un modèle **multilingue**.

Il faut décider maintenant, car le tokenizer BPE (phase 2) est entraîné sur un corpus, et il fixe le vocabulaire du modèle. On ne peut pas changer de tokenizer sans **ré-entraîner le modèle**. Un tokenizer appris sur de l'anglais découpe mal le français : plus de tokens par mot, et des accents morcelés. Le contexte du modèle contient donc moins de texte utile, et l'entraînement coûte plus cher pour la même quantité de texte.

Contraintes : petit modèle (~125 M de paramètres), budget d'entraînement de 10 à 30 $ (ADR-0006), objectif éducatif.

## Options envisagées

### Option A — Anglais uniquement (TinyStories, puis FineWeb-Edu)
- ✅ Les corpus les plus propres et les mieux documentés. Résultats comparables aux tutoriels (nanoGPT).
- ❌ Ne répond pas au besoin : le chatbot doit parler français.

### Option B — Multilingue dès maintenant (français, anglais et autres langues)
- ✅ Un seul tokenizer pour l'objectif final.
- ❌ Avec 16k tokens et ~125 M de paramètres, la capacité est diluée entre plusieurs langues : moins bon en français, l'objectif prioritaire.
- ❌ Corpus plus complexes à préparer et à vérifier (provenance, données personnelles).
- ❌ La surface d'attaque s'élargit tout de suite : attaques dans des langues que le guard et le SFT de refus ne couvrent pas (T-003).

### Option C — Français d'abord, avec un tokenizer BPE au niveau des octets (byte-level)
- ✅ Le tokenizer est optimisé pour le français, donc meilleur rapport tokens/mot sur la langue cible.
- ✅ Byte-level : **tout** texte reste encodable, dans n'importe quelle langue, sans token « inconnu ». Il est seulement moins compact hors du français.
- ✅ Une petite part d'anglais (~10 %, estimation) couvre le vocabulaire technique du portfolio (Rust, Docker, prompt injection…).
- ❌ Passer au multilingue demandera un nouveau tokenizer et un nouveau pré-entraînement.

| Critère | A — Anglais | B — Multilingue | C — Français d'abord |
|---|---|---|---|
| Sécurité | Guard plus simple (anglais) | ❌ Surface large dès le départ | ✅ Surface limitée à 2 langues, à tester |
| Valeur éducative | Bonne | Bonne | ✅ Bonne, et le passage au multilingue est une étape de plus |
| Coût | Faible | ❌ Plus de données pour une qualité égale | ✅ Faible |
| Complexité | ✅ Faible | ❌ Élevée | Moyenne |
| Qualité en français | ❌ Mauvaise | Moyenne | ✅ La meilleure possible à cette taille |

## Décision

**Option C.** Le tokenizer de la phase 2 est un **BPE byte-level de 16 000 tokens**, entraîné sur un corpus **majoritairement français (~90 %)** avec une petite part d'anglais (~10 %). Ces proportions sont une estimation de départ, à ajuster selon les mesures de compression. Le modèle de 125 M est pré-entraîné sur **FineWeb-2 `fra_Latn`**. Le multilingue fera l'objet d'un ADR dédié : nouveau tokenizer (vocabulaire probablement plus grand, 32k ou plus) et nouveau pré-entraînement. Ce coût est accepté, car un pré-entraînement de 125 M reste dans l'ordre de 10 à 30 $.

## Conséquences

- **Positives :** meilleure qualité possible en français pour un petit modèle. Le format byte-level n'empêche pas d'accepter d'autres langues en entrée.
- **Négatives / dette acceptée :**
  - Le multilingue impliquera un nouveau modèle, pas une simple mise à jour.
  - Phase 3 (15 M) : TinyStories est en anglais. Il faudra choisir entre valider le code sur TinyStories avec un tokenizer temporaire, ou trouver un corpus français simple équivalent. Ce point sera tranché au début de la phase 3.
  - Le jeu de questions-réponses du portfolio, les exemples de refus (SFT) et les prompts de Red Team doivent être rédigés en français.
- **Impact sécurité :**
  - **Normalisation Unicode :** un « é » peut s'écrire avec un ou deux points de code. Le texte doit être normalisé (NFC) avant la tokenisation, sinon un même mot donne plusieurs suites de tokens. Cela facilite aussi l'obfuscation (T-003).
  - **Guard d'entrée (ADR-0004) :** le classifieur ONNX doit être évalué sur des prompts **français**. Beaucoup de classifieurs d'injection sont entraînés surtout en anglais. Mesurer l'ASR et le FPR en français est obligatoire avant la mise en production.
  - **Attaques par changement de langue** (demande en anglais ou dans une langue rare pour contourner les refus appris en français) : le scénario doit être ajouté aux campagnes Red Team (T-002, T-003).
  - **Corpus web :** FineWeb-2 contient des données personnelles possibles (T-008). Chaque fichier du corpus est vérifié par son SHA-256 (T-023).
- **Impact coût :** aucun surcoût à court terme. Le passage au multilingue coûtera un second pré-entraînement (~10 à 30 $, estimation).

## Liens

- ADR liés : ADR-0002 (cette décision tranche son point ouvert), ADR-0004 (guard d'entrée), ADR-0006 (budget d'entraînement)
- Menaces : T-002, T-003, T-004, T-008, T-023
- Références externes : Penedo et al., *FineWeb-2* (Hugging Face) ; Sennrich et al. (2016), *Neural Machine Translation of Rare Words with Subword Units* (BPE) ; Karpathy, *minbpe* ; OWASP LLM01 (Prompt Injection)
