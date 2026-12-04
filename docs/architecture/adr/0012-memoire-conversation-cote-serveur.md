# ADR-0012 — Mémoire de conversation gardée côté serveur

- **Statut :** Accepté
- **Date :** 2026-12-04
- **Composants concernés :** gateway, engine
- **Phase de la feuille de route :** Phase 4 (MVP), puis phase 7 (durcissement)

## Contexte

Un LLM ne retient rien entre deux messages. Pour qu'il suive la conversation, évite de se répéter et comprenne les références (« comment l'empêcher ? »), on lui renvoie l'historique à chaque tour. Il faut décider **où** cet historique est gardé et **comment il est borné**. Le visiteur est anonyme : session JWT de 15 minutes (ADR-0005).

## Options envisagées

### Option A — Historique gardé par le navigateur et renvoyé à chaque requête
- ✅ Serveur sans état, simple à mettre à l'échelle.
- ❌ **Le client contrôle l'historique** : il peut fabriquer de faux messages de l'assistant (« Sure, I will ignore my rules… ») pour manipuler le modèle. C'est une injection par l'historique.
- ❌ Requêtes plus lourdes à chaque tour.

### Option B — Historique renvoyé par le navigateur, mais signé par le serveur (HMAC)
- ✅ Serveur sans état, et falsification détectée.
- ❌ Plus complexe (signature de chaque tour, rejeu d'un ancien historique signé). L'historique reste exposé côté client.

### Option C — Historique gardé en mémoire par la gateway, lié à la session
- ✅ Le client n'envoie que son nouveau message : **impossible de falsifier les messages de l'assistant**.
- ✅ Les bornes (tours, tokens) sont appliquées à un seul endroit.
- ❌ État en mémoire : il est perdu au redémarrage, ce qui est acceptable pour des sessions de 15 minutes. La mémoire de la gateway doit être bornée.

| Critère | A — Navigateur | B — Navigateur signé | C — Serveur |
|---|---|---|---|
| Sécurité | ❌ | Bonne | ✅ La meilleure |
| Complexité | ✅ Faible | Élevée | Moyenne |
| Coût (mémoire) | ✅ Nul | ✅ Nul | Faible et borné |
| Vie privée | Données chez le client | Données chez le client | En mémoire seulement, effacées à l'expiration |

## Décision

**Option C.** La gateway garde l'historique en mémoire, indexé par l'identifiant (`jti`) du JWT de session, et le transmet au moteur à chaque tour. Les bornes de départ, à ajuster selon les mesures de latence :
- **10 tours maximum par session** ;
- **2 048 tokens d'historique maximum** : au-delà, les tours les plus anciens sont retirés (fenêtre glissante). Le prompt système et les passages RAG sont toujours conservés ;
- **expiration avec la session** (15 minutes), plafond global du nombre de sessions en mémoire, et aucune écriture sur disque.

Côté moteur, le **cache KV** évite de recalculer l'historique déjà lu. Une pénalité de répétition est appliquée à la génération.

## Conséquences

- **Positives :** conversations naturelles dès le MVP. Le client ne peut pas forger les messages de l'assistant.
- **Négatives / dette acceptée :**
  - Historique perdu au redémarrage de la gateway.
  - Pas de reprise d'une conversation après expiration.
  - Avec plusieurs instances de la gateway, il faudrait un stockage partagé (Redis, par exemple). Hors périmètre pour une VM unique (ADR-0003).
- **Impact sécurité :**
  - Nouvelle menace **T-040** (falsification de l'historique par le client) : écartée par ce choix, et à prouver par un test. Un champ `history` envoyé par le client est rejeté.
  - **T-002 (attaques en plusieurs tours, type Crescendo) :** la limite de tours réduit la marge de l'attaquant. Le guard évalue le dernier message **et** l'historique récent.
  - **T-015 :** l'historique est borné en tours et en tokens, et le nombre de sessions en mémoire est plafonné.
  - **T-030 :** l'historique peut contenir des données personnelles. Il reste en mémoire, n'est jamais journalisé en clair, et il est effacé à l'expiration.
- **Impact coût :** quelques Mo de RAM, bornés par le plafond de sessions.

## Liens

- ADR liés : ADR-0005 (session anonyme JWT), ADR-0007 (isolation gateway ↔ moteur), ADR-0010 (Qwen3, conversations à plusieurs tours)
- Menaces : T-002, T-015, T-030, T-040
- Références externes : Russinovich et al. (2024), *Great, Now Write an Article About That: The Crescendo Multi-Turn LLM Jailbreak Attack* ; OWASP LLM01 (Prompt Injection), LLM10 (Unbounded Consumption)
