# ADR-0005 — Authentification anonyme : Turnstile puis JWT de session court

- **Statut :** Accepté
- **Date :** 2026-12-03
- **Composants concernés :** gateway, widget
- **Phase de la feuille de route :** Phase 0

## Contexte

Les visiteurs du portfolio (recruteurs) n'ont pas de compte et ne doivent rencontrer aucune friction. Il faut pourtant distinguer les humains des robots, rattacher les quotas à une session et pouvoir tracer les abus.

## Options envisagées

### Option A — Aucune authentification, limite de débit par IP seulement
- ✅ Zéro friction.
- ❌ Contournable par rotation d'IP. Aucune notion de session pour les quotas ou la traçabilité.

### Option B — Clé d'API dans le code du widget
- ❌ La clé est publique de fait (visible dans le JavaScript) : c'est une fausse sécurité.

### Option C — Comptes utilisateurs (OAuth GitHub/Google)
- ✅ Identité forte, quotas par utilisateur.
- ❌ Friction rédhibitoire pour un recruteur. Gestion de données personnelles (RGPD). Hors sujet.

### Option D — Cloudflare Turnstile, puis JWT anonyme de 15 min émis par la gateway
- ✅ Turnstile est quasi invisible pour l'humain et vérifié côté serveur.
- ✅ Le JWT (session aléatoire, expiration courte, audience fixée) porte les quotas. Il est envoyé dans l'en-tête `Authorization`, pas dans un cookie : pas de CSRF.
- ❌ Un attaquant peut obtenir des jetons via des services de résolution de captcha (coût pour lui, qui limite l'abus).

| Critère | A — IP seule | B — Clé publique | C — OAuth | D — Turnstile + JWT |
|---|---|---|---|---|
| Sécurité | Faible | Nulle | ✅✅ | ✅ |
| Valeur éducative | Faible | Nulle | ✅ | ✅✅ |
| Coût | ✅ | ✅ | ✅ | ✅ (gratuit) |
| Complexité | Faible | Faible | Élevée | Moyenne |
| Expérience visiteur | ✅✅ | ✅✅ | ❌ | ✅ |

## Décision

**Option D.** Déroulé : le widget obtient un jeton Turnstile, `POST /session` le vérifie côté serveur et émet un JWT de 15 min. Paramètres du JWT : algorithme fixé (HS256, émetteur et vérificateur identiques), `exp`, `iat`, `aud`, `jti` aléatoire. Le secret est dans Azure Key Vault. Les quotas s'appliquent **à la fois** par IP, par session (`jti`) et en budget global de tokens générés. Toute requête sans JWT valide est refusée avec une réponse 401 sans détail.

## Conséquences

- **Positives :** aucune friction pour le visiteur. Session traçable dans les logs sans donnée personnelle.
- **Négatives / dette acceptée :** pas d'identité forte. Un abus distribué reste possible (couvert par Cloudflare et le budget global).
- **Impact sécurité :** réduit T-012, T-013, T-014 et T-037, ainsi que T-031 (traçabilité par `jti`). Le JWT ne doit jamais être stocké dans un endroit lisible par un script tiers : CSP stricte sur le widget.
- **Impact coût :** aucun (Turnstile est gratuit).

## Liens

- ADR liés : ADR-0001, ADR-0003
- Menaces : T-012, T-013, T-014, T-031, T-037
- Références externes : documentation Cloudflare Turnstile (vérification côté serveur), RFC 8725 (JWT Best Current Practices)
