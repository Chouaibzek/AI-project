# ADR-0002 — LLM maison entraîné from scratch

- **Statut :** Remplacé par ADR-0010
- **Date :** 2026-12-03
- **Composants concernés :** llm, engine
- **Phase de la feuille de route :** Phase 0

## Contexte

Le projet a deux objectifs : **comprendre** le fonctionnement d'un LLM de bout en bout, et **sécuriser** son exposition. Le chatbot doit répondre correctement à des questions sur le portfolio, sans viser le niveau des modèles commerciaux.

## Options envisagées

### Option A — Modèle pré-entraîné open-source servi par Ollama (ex. Qwen2.5-1.5B)
- ✅ Bonne qualité de réponse immédiatement, RAG efficace.
- ❌ Boîte noire : données d'entraînement et alignement inconnus.
- ❌ Peu d'apprentissage sur les algorithmes. Nécessite 2 à 4 Go de RAM en inférence.

### Option B — API d'un fournisseur (modèle propriétaire)
- ✅ Qualité maximale, zéro infrastructure d'inférence.
- ❌ Coût à l'usage, données envoyées à un tiers, aucun contrôle sur le modèle.
- ❌ Hors de l'objectif éducatif.

### Option C — Modèle décodeur entraîné from scratch (15 M → ~100-125 M de paramètres)
- ✅ Maîtrise totale : tokenizer, données, entraînement, alignement, inférence.
- ✅ Permet des expériences de sécurité impossibles autrement : mémorisation de canaris, effet mesurable de l'affinage sécurité, injection de tokens spéciaux.
- ✅ Inférence légère sur CPU (environ 0,5 Go en fp32 pour 125 M).
- ❌ Qualité limitée : hallucinations fréquentes, connaissances faibles.
- ❌ Temps de développement important.

| Critère | A — Ollama | B — API | C — From scratch |
|---|---|---|---|
| Sécurité (maîtrise) | Moyenne | Faible | ✅✅ |
| Valeur éducative | Faible | Nulle | ✅✅ |
| Coût | Moyen (RAM) | À l'usage | ✅ Faible |
| Complexité | Faible | Faible | Élevée |
| Qualité des réponses | ✅✅ | ✅✅✅ | Limitée |

## Décision

**Option C.** Le modèle est entraîné from scratch avec une progression 1 M → 15 M → ~100-125 M de paramètres. L'architecture est décodeur seul et compatible Llama (RoPE, RMSNorm, SwiGLU). La qualité limitée est compensée par l'affichage des sources RAG et un avertissement dans l'interface. La compatibilité Llama permet plus tard une comparaison avec un modèle pré-entraîné (option A) sans changer l'architecture du service.

## Conséquences

- **Positives :** toute la chaîne est connue et documentée. Le modèle est publiable. L'inférence sur CPU coûte peu.
- **Négatives / dette acceptée :** réponses moins fiables (risque OWASP LLM09). Le modèle ne sera pas bon en RAG sans un affinage SFT dédié.
- **Impact sécurité :** nouvelles menaces dans la chaîne d'entraînement : empoisonnement des données (T-023), mémorisation (T-008), poids piégés (T-022). En revanche, aucune donnée ne part chez un tiers.
- **Impact coût :** entraînement estimé entre 5 et 40 $ au total (voir ADR-0006). Inférence sur une petite VM CPU.

## Liens

- ADR liés : ADR-0006 (entraînement hors cloud)
- Menaces : T-008, T-011, T-022, T-023, T-024
- Références externes : Karpathy *nanoGPT*, Eldan & Li *TinyStories*, Hoffmann et al. *Chinchilla*
- Décision ouverte : langue du modèle final (anglais ou français), qui fera l'objet d'un ADR dédié
