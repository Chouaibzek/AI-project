# ADR-0003 — Hébergement sur une VM Azure unique, Docker Compose et Cloudflare

- **Statut :** Accepté
- **Date :** 2026-12-03
- **Composants concernés :** infra
- **Phase de la feuille de route :** Phase 0

## Contexte

Le budget est le crédit Azure for Students (100 $). Il faut une segmentation réseau stricte entre gateway et moteur, des logs centralisés et une protection contre les attaques volumétriques. Le trafic attendu est faible (portfolio).

## Options envisagées

### Option A — VM unique (B2s) + Docker Compose + Cloudflare gratuit
- ✅ Coût prévisible (~30 $/mois à temps plein, moins avec arrêt automatique), maîtrise complète.
- ✅ Segmentation par réseaux Docker (`internal: true` pour le moteur).
- ✅ Cloudflare gratuit : DDoS, WAF de base, Turnstile, IP de l'origine masquée.
- ❌ Un seul hôte : sa compromission expose tous les conteneurs. Pas de haute disponibilité.

### Option B — Azure Kubernetes Service (AKS)
- ✅ Network Policies, montée en charge, très recherché sur un CV.
- ❌ Coût (nœuds et équilibreur de charge) incompatible avec le budget. Complexité opérationnelle élevée pour un seul service.

### Option C — Azure Container Apps
- ✅ Mise à l'échelle jusqu'à zéro, possiblement moins cher en faible trafic.
- ❌ Contrôle réseau moins fin, comportement à froid gênant pour charger le modèle, moins démonstratif sur la segmentation.

### Option D — AWS (EC2 + CloudFront)
- ✅ Équivalent fonctionnel.
- ❌ L'offre gratuite (t3.micro, 1 Go) est insuffisante pour le modèle. Pas de crédit étudiant équivalent disponible ici.

| Critère | A — VM + Compose | B — AKS | C — Container Apps | D — AWS |
|---|---|---|---|---|
| Sécurité | ✅ (durcissement manuel) | ✅✅ | ✅ | ✅ |
| Valeur éducative | ✅✅ | ✅✅ | ✅ | ✅ |
| Coût | ✅✅ | ❌ | ✅ | ✅ |
| Complexité | Faible | Élevée | Moyenne | Moyenne |
| Performance | Suffisante | ✅✅ | Démarrage à froid | Suffisante |

## Décision

**Option A.** Une VM Azure B2s sous Ubuntu durci, déployée par Terraform, avec Docker Compose et trois réseaux (`net_edge`, `net_internal` en `internal: true`, `net_obs`). Cloudflare est placé devant, et le NSG n'accepte le port 443 que depuis les IP de Cloudflare. L'accès admin passe par Tailscale, sans SSH public. Un ADR remplaçant pourra documenter une migration vers Kubernetes (k3s ou AKS) si le budget le permet.

## Conséquences

- **Positives :** coût faible, architecture simple à expliquer, infrastructure reproductible (Terraform).
- **Négatives / dette acceptée :** un seul point de défaillance. Les logs sont sur le même hôte : un attaquant root pourrait les altérer (T-032, risque accepté).
- **Impact sécurité :**
  - Réduit T-016 et T-017 (DDoS, accès direct à l'origine), T-019 (exfiltration depuis le moteur), T-028 (SSH).
  - Risque accepté : T-020 (évasion de conteneur vers l'hôte). Réponse : conteneurs non-root, `read_only`, `cap_drop: ALL`, `no-new-privileges`, aucun montage du socket Docker.
- **Impact coût :** environ 30 $/mois à temps plein, à réduire avec un arrêt automatique la nuit. Alertes de budget à 50, 80 et 100 %.

## Liens

- ADR liés : ADR-0006, ADR-0007
- Menaces : T-016, T-017, T-019, T-020, T-028, T-029, T-032
- Références externes : plages d'IP Cloudflare, CIS Ubuntu Benchmark, CIS Docker Benchmark
