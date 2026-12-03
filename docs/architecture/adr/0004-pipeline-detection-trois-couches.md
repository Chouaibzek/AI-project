# ADR-0004 — Pipeline de détection en 3 couches avec classifieur ONNX dans la gateway

- **Statut :** Accepté
- **Date :** 2026-12-03
- **Composants concernés :** gateway
- **Phase de la feuille de route :** Phase 0

## Contexte

La gateway doit détecter en entrée les injections de prompt, les jailbreaks et les tentatives d'obfuscation. En sortie, elle doit repérer les fuites (prompt système, canaris, secrets) et les contenus toxiques. Contraintes : latence ajoutée ≤ 50 ms au p95 sur CPU, faux positifs ≤ 2 %, budget mémoire d'une petite VM.

## Options envisagées

### Option A — Règles seules (regex, listes de motifs)
- ✅ Très rapide, explicable, aucune dépendance de modèle.
- ❌ Facile à contourner : paraphrase, encodage, autre langue, homoglyphes.

### Option B — 3 couches dans la gateway : normalisation, puis règles, puis classifieur ONNX dans le même processus
- ✅ La normalisation (NFKC, caractères invisibles, décodage base64/hex) neutralise l'obfuscation avant les autres couches.
- ✅ Les règles rapides arrêtent les cas évidents, le classifieur (type Prompt-Guard ou deberta-v3-prompt-injection, quantifié en INT8) couvre les paraphrases.
- ✅ Pas d'appel réseau supplémentaire. Latence estimée de 5 à 30 ms sur CPU selon le modèle.
- ❌ Il faut exporter le modèle en ONNX et gérer `ort` en Rust. Le classifieur est surtout entraîné sur l'anglais.

### Option C — Service « guard » séparé en Python
- ✅ Accès direct à l'écosystème Hugging Face.
- ❌ Un service et un saut réseau de plus. La logique de sécurité se retrouve dans le même langage que le moteur.

### Option D — LLM juge (type Llama Guard) pour chaque requête
- ✅ Bonne compréhension sémantique, couvre la toxicité.
- ❌ 1 Md de paramètres ou plus : latence de plusieurs secondes sur CPU, mémoire incompatible avec la VM. De plus, un juge LLM est lui-même vulnérable à l'injection.

| Critère | A — Règles | B — 3 couches | C — Service Python | D — LLM juge |
|---|---|---|---|---|
| Sécurité (détection) | Faible | ✅✅ | ✅✅ | ✅✅ |
| Valeur éducative | Moyenne | ✅✅ | ✅ | ✅ |
| Coût | ✅✅ | ✅ | ✅ | ❌ |
| Complexité | Faible | Moyenne | Moyenne | Élevée |
| Performance | ✅✅ | ✅ | Moyenne | ❌ |

## Décision

**Option B.** Le pipeline produit un **verdict scoré** (`allow`, `sanitize`, `block`) avec la catégorie et les scores de chaque couche, pour pouvoir l'expliquer. En sortie, même logique : DLP par motifs (canaris, secrets, similarité avec le prompt système) et classifieur de toxicité ONNX. **En cas d'erreur d'une couche, la requête est bloquée (fail-closed).** Les seuils seront calibrés sur le jeu bénin et le jeu d'attaques pour respecter FPR ≤ 2 %.

## Conséquences

- **Positives :** défense en profondeur dans un seul binaire. Chaque couche est mesurable séparément dans les rapports Red Team.
- **Négatives / dette acceptée :** les classifieurs sont moins bons en français, à mesurer. La mémoire augmente d'environ 100 à 400 Mo selon les modèles choisis.
- **Impact sécurité :** contrôle principal de T-001, T-002, T-003, T-004, T-005 (en sortie), T-007, T-008 et T-009. Le guard devient lui-même une cible d'attaques adversariales (exemples conçus pour passer sous le seuil) : à tester en Red Team.
- **Impact coût :** aucun coût direct. Peut demander de passer en B2ms si la mémoire ne suffit pas.

## Liens

- ADR liés : ADR-0001
- Menaces : T-001 à T-005, T-007 à T-009
- Références externes : OWASP LLM01, LLM02, LLM05, LLM07 ; MITRE ATLAS (prompt injection, jailbreak) ; documentation ONNX Runtime
