# ADR-0007 — Isolation gateway ↔ moteur : réseau interne et signature HMAC

- **Statut :** Accepté
- **Date :** 2026-12-03
- **Composants concernés :** gateway, engine, infra
- **Phase de la feuille de route :** Phase 0

## Contexte

Le moteur ne doit être joignable **que** par la gateway, et ne doit rien pouvoir envoyer vers Internet (exfiltration). Ne compter que sur le réseau est risqué : une erreur dans le fichier compose, ou un conteneur compromis sur le même réseau, suffirait à contourner tous les contrôles de la gateway.

## Options envisagées

### Option A — Isolation réseau seule (`internal: true`)
- ✅ Simple et efficace contre l'accès depuis Internet et l'exfiltration.
- ❌ Confiance implicite dans tout ce qui est sur le réseau interne : aucune défense en profondeur.

### Option B — Réseau interne + signature HMAC-SHA256 de chaque requête (horodatage + identifiant unique)
- ✅ Le moteur vérifie que la requête vient de la gateway et n'a pas été modifiée. Une fenêtre de 30 s et le suivi des identifiants déjà vus empêchent le rejeu.
- ✅ Simple à écrire des deux côtés (`hmac`/`sha2` en Rust, `hmac` en Python standard).
- ❌ Secret partagé à protéger et à faire tourner. Pas de chiffrement du trafic interne.

### Option C — Réseau interne + mTLS
- ✅ Authentification mutuelle et chiffrement.
- ❌ Gestion d'une petite autorité de certification et du renouvellement des certificats : plus lourd pour un seul lien entre deux conteneurs sur le même hôte.

| Critère | A — Réseau seul | B — Réseau + HMAC | C — Réseau + mTLS |
|---|---|---|---|
| Sécurité | Moyenne | ✅✅ | ✅✅✅ |
| Valeur éducative | Faible | ✅✅ | ✅✅ |
| Coût | ✅ | ✅ | ✅ |
| Complexité | Faible | Faible | Élevée |
| Performance | ✅✅ | ✅✅ | ✅ |

## Décision

**Option B** dans un premier temps, avec une évolution prévue vers mTLS (option C) dans un ADR ultérieur une fois le MVP stable. Le moteur n'expose aucun port sur l'hôte. Il est rattaché uniquement à `net_internal` (`internal: true`), et sa sortie Internet est vérifiée par un test automatisé. Le secret HMAC est généré aléatoirement (≥ 32 octets), stocké dans Key Vault et injecté au démarrage.

## Conséquences

- **Positives :** un contournement de la gateway exige à la fois un accès au réseau interne **et** le secret.
- **Négatives / dette acceptée :** trafic interne en clair sur l'hôte (acceptable sur un seul hôte, à revoir si l'architecture devient multi-nœuds).
- **Impact sécurité :** réduit T-018 et T-019. Introduit le secret HMAC dans le périmètre de T-033.
- **Impact coût :** aucun.

## Liens

- ADR liés : ADR-0001, ADR-0003
- Menaces : T-018, T-019, T-033
- Références externes : RFC 2104 (HMAC), documentation Docker sur les réseaux `internal`
