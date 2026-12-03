# Architecture Decision Records

Chaque décision d'architecture ou de sécurité est documentée ici (voir le skill `adr`). Une décision acceptée n'est jamais réécrite : on la remplace par un nouvel ADR.

| N° | Titre | Statut | Date |
|---|---|---|---|
| 0001 | [Pare-feu IA en Rust avec axum](0001-gateway-rust-axum.md) | Accepté | 2026-12-03 |
| 0002 | [LLM maison entraîné from scratch](0002-llm-entraine-from-scratch.md) | Accepté | 2026-12-03 |
| 0003 | [Hébergement sur une VM Azure unique, Docker Compose et Cloudflare](0003-azure-vm-unique-cloudflare.md) | Accepté | 2026-12-03 |
| 0004 | [Pipeline de détection en 3 couches avec classifieur ONNX](0004-pipeline-detection-trois-couches.md) | Accepté | 2026-12-03 |
| 0005 | [Authentification anonyme : Turnstile puis JWT de session court](0005-auth-anonyme-turnstile-jwt.md) | Accepté | 2026-12-03 |
| 0006 | [Entraînement sur GPU externe, inférence sur CPU](0006-entrainement-hors-cloud-inference-cpu.md) | Accepté | 2026-12-03 |
| 0007 | [Isolation gateway ↔ moteur : réseau interne et signature HMAC](0007-isolation-gateway-engine-hmac.md) | Accepté | 2026-12-03 |

**Décisions en attente :** langue du modèle final (anglais ou français), matériel d'entraînement (GPU local ou non).
