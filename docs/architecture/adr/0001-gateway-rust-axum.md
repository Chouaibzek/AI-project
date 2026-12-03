# ADR-0001 — Pare-feu IA en Rust avec axum

- **Statut :** Accepté
- **Date :** 2026-12-03
- **Composants concernés :** gateway
- **Phase de la feuille de route :** Phase 0

## Contexte

Le pare-feu IA est le **seul service exposé** sur Internet. Il doit authentifier, limiter le débit, analyser le contenu JSON des requêtes et des réponses (guard d'entrée, DLP de sortie) et relayer le flux vers le moteur. Le langage et le framework conditionnent la sûreté mémoire, la latence ajoutée et la facilité à manipuler le contenu.

## Options envisagées

### Option A — Rust + axum (tokio, tower)
- ✅ Sûreté mémoire sans ramasse-miettes, latence faible et stable.
- ✅ Écosystème `tower` : timeouts, limites de taille, traces sous forme de couches réutilisables.
- ✅ Manipulation du JSON simple (`serde`), inférence ONNX possible dans le même processus (`ort`).
- ❌ Courbe d'apprentissage de Rust, temps de développement plus long.

### Option B — Rust + Pingora (Cloudflare)
- ✅ Proxy de niveau production, très performant, gestion fine des connexions.
- ❌ Pensé pour le relais HTTP, pas pour réécrire des corps JSON : plus de code pour le guard.
- ❌ Documentation et exemples moins nombreux, API plus complexe.

### Option C — NGINX/Envoy + filtres (Lua, Wasm)
- ✅ Briques éprouvées.
- ❌ Logique de détection éclatée entre configuration et scripts. Peu démonstratif pour un portfolio.

### Option D — Python (FastAPI) comme gateway
- ✅ Même langage que le moteur, développement rapide.
- ❌ Pas de diversité technologique entre les couches : une même classe de vulnérabilité peut toucher la gateway et le moteur.
- ❌ Latence et débit moins bons.

| Critère | A — axum | B — Pingora | C — NGINX/Envoy | D — FastAPI |
|---|---|---|---|---|
| Sécurité | ✅✅ | ✅✅ | ✅ | ✅ |
| Valeur éducative | ✅✅ | ✅ | ❌ | ✅ |
| Coût | ✅ | ✅ | ✅ | ✅ |
| Complexité | Moyenne | Élevée | Moyenne | Faible |
| Performance | ✅✅ | ✅✅ | ✅✅ | ✅ |

## Décision

**Option A : Rust avec axum.** C'est le meilleur compromis entre sûreté mémoire, performance et facilité à analyser et réécrire du JSON. Pingora reste une piste si le relais pur devient un goulot d'étranglement (peu probable vu le trafic d'un portfolio).

## Conséquences

- **Positives :** service exposé écrit dans un langage sûr en mémoire. Les contrôles sont composables (couches `tower`). Guard ONNX dans le même processus, sans appel réseau supplémentaire.
- **Négatives / dette acceptée :** plus de temps de développement. Il faut écrire soi-même le relais streaming.
- **Impact sécurité :** réduit T-021 (vulnérabilités mémoire et parsing). Toujours en place : bugs logiques et `unsafe` des dépendances. Réponse : `cargo-deny`, `cargo-audit`, fuzzing.
- **Impact coût :** faible empreinte mémoire (quelques dizaines de Mo hors modèle ONNX), compatible avec une petite VM.

## Liens

- ADR liés : ADR-0004 (pipeline de détection), ADR-0007 (isolation gateway ↔ engine)
- Menaces : `docs/threat-model/stride.md` T-001, T-015, T-021
- Références externes : documentation axum, tower-http, Pingora
