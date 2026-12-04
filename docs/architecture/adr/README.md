# Architecture Decision Records

Chaque décision d'architecture ou de sécurité est documentée ici (voir le skill `adr`). Une décision acceptée n'est jamais réécrite : on la remplace par un nouvel ADR.

| N° | Titre | Statut | Date |
|---|---|---|---|
| 0001 | [Pare-feu IA en Rust avec axum](0001-gateway-rust-axum.md) | Accepté | 2026-12-03 |
| 0002 | [LLM maison entraîné from scratch](0002-llm-entraine-from-scratch.md) | Remplacé par ADR-0010 | 2026-12-03 |
| 0003 | [Hébergement sur une VM Azure unique, Docker Compose et Cloudflare](0003-azure-vm-unique-cloudflare.md) | Accepté | 2026-12-03 |
| 0004 | [Pipeline de détection en 3 couches avec classifieur ONNX](0004-pipeline-detection-trois-couches.md) | Accepté | 2026-12-03 |
| 0005 | [Authentification anonyme : Turnstile puis JWT de session court](0005-auth-anonyme-turnstile-jwt.md) | Accepté | 2026-12-03 |
| 0006 | [Entraînement sur GPU externe, inférence sur CPU](0006-entrainement-hors-cloud-inference-cpu.md) | Accepté | 2026-12-03 |
| 0007 | [Isolation gateway ↔ moteur : réseau interne et signature HMAC](0007-isolation-gateway-engine-hmac.md) | Accepté | 2026-12-03 |
| 0008 | [Langue du modèle : français d'abord, multilingue ensuite](0008-langue-francais-puis-multilingue.md) | Remplacé par ADR-0009 | 2026-12-04 |
| 0009 | [Langue du modèle : anglais](0009-langue-anglais.md) | Accepté | 2026-12-04 |
| 0010 | [Modèle de base Qwen3-1.7B affiné avec LoRA](0010-modele-de-base-qwen3-lora.md) | Accepté | 2026-12-04 |
| 0011 | [Domaine : assistant sur les concepts de cybersécurité](0011-assistant-cybersecurite.md) | Accepté | 2026-12-04 |
| 0012 | [Mémoire de conversation gardée côté serveur](0012-memoire-conversation-cote-serveur.md) | Accepté | 2026-12-04 |
| 0013 | [Registre vérifié des sources de cybersécurité](0013-registre-sources-cybersecurite.md) | Accepté | 2026-12-04 |
| 0014 | [Méthode d'évaluation : quatre classes, notation par Claude](0014-methode-evaluation.md) | Accepté | 2026-12-04 |

**Décisions en attente :** matériel d'entraînement (GPU local ou non).
