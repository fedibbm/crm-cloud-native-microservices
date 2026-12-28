# CRM en microservices sur Kubernetes

Un CRM pour une petite équipe commerciale : clients, affaires, produits, factures, activités
et notifications. Huit microservices (six en Spring Boot, deux en FastAPI), chacun avec sa
propre base PostgreSQL. Ils communiquent en REST derrière une passerelle API et par
événements Kafka via Dapr. Le tout tourne sur un cluster kind avec Istio.

## Services

| Service | Langage | Données | Rôle |
|---|---|---|---|
| `api-gateway` | Spring Cloud Gateway | aucune | Point d'entrée `/api/*`, vérifie le jeton JWT |
| `auth-service` | Spring Boot | comptes en variables d'environnement | Émet les jetons JWT (HS256) |
| `customer-service` | Spring Boot | `customers` | Clients ; publie `customer-created` |
| `deal-service` | Spring Boot | `deals` | Affaires et étapes ; publie `deal-won` |
| `product-service` | Spring Boot | `products` | Catalogue |
| `invoice-service` | Spring Boot | `invoices` | Reçoit `deal-won`, crée la facture (TVA 19 %), publie `invoice-issued` |
| `activity-service` | FastAPI | `activities` | Appels et rendez-vous ; crée l'appel de bienvenue à chaque nouveau client |
| `notification-service` | FastAPI | Redis | Garde les 200 derniers événements, lisibles dans l'interface |
| `web-ui` | nginx | aucune | Interface en français |

Chaîne d'événements : un client créé donne un appel de bienvenue deux jours ouvrés plus tard ;
une affaire passée à « Gagnée » donne une facture, puis trois notifications.

## Lancer en local avec Docker Compose

```bash
cp .env.example .env            # puis remplacer chaque change-me
(cd services && mvn -q -DskipTests package)
docker compose up -d --build
```

Interface : http://localhost:8090. API : http://localhost:8080/api.

## Déployer sur Kubernetes

Outils : docker, kind, kubectl, istioctl 1.24, dapr CLI 1.14, Maven, Java 17, et k6 pour le test de charge.

```bash
cp .env.example .env            # si ce n'est pas déjà fait
tools/cluster.sh                # cluster kind « crm » + Istio, Dapr, metrics-server, Prometheus, Grafana, Kiali
tools/build.sh                  # 10 images, chargées dans kind
tools/deploy.sh                 # secrets depuis .env, puis tous les manifestes de k8s/
```

| Adresse | Contenu |
|---|---|
| http://localhost:8088 | Interface du CRM (via la passerelle d'entrée Istio) |
| http://localhost:8088/api | API, jeton obtenu par `POST /api/auth/login` |
| http://localhost:3000 | Grafana, tableau de bord « CRM – vue d'ensemble » dans le dossier `crm` |
| http://localhost:20001/kiali | Kiali, graphe du maillage |

Les comptes de démonstration sont ceux de `.env` (`ADMIN_USER`, `SALES_USER`).

Après une modification : `tools/redeploy.sh <service>` (pour un service Java, lancer d'abord `mvn package`).
Pour une nouvelle version, changer `VERSIONS` dans `tools/gen_k8s.py`, régénérer les manifestes, puis
`tools/redeploy.sh <service>` : la mise à jour est progressive, sans interruption.

## Administration

| Commande | Rôle |
| --- | --- |
| http://localhost:8088/jaeger/ | traces distribuées (Jaeger) |
| http://localhost:8088/control/ | salle de contrôle « Cassez mon CRM » : carte en direct, pannes provoquées, temps de réparation (compte ADMIN) |
| `tools/svc.sh status` | pods prêts, image et redémarrages de chaque service |
| `tools/svc.sh stop\|start\|restart <service>` | arrêter, démarrer, redémarrer sans interruption |
| `tools/svc.sh logs <service>` | journal de l'application |
| `tools/svc.sh certs` | expiration des certificats mTLS (à vérifier après une longue veille du poste) |
| `tools/renew_mesh.sh` | recrée les pods un par un pour obtenir des certificats neufs |
| `tools/test_sync.sh` | arrête `customer-service` et tente de créer une affaire |
| `tools/test_rollout.sh` | nouvelle version, retour arrière et retour en avant sous 20 req/s |
| `tools/test_pannes.py` | pannes provoquées (processus, pod) et temps de réparation |
| `tools/capacity.sh` | nombre de pods que la machine porte réellement |
| `tools/test_alertes.py` | quatre pannes provoquées et délai de détection par les alertes Prometheus |
| `tools/test_strategies.py` | canary, miroir, blue-green et retour arrière sur l'interface (v1 / v2), 200 requêtes par étape |
| `tools/canary_web_ui.py` | mise en production de l'interface 3.0.0 en canary : 10 %, 50 %, 100 % |
| `tools/seed_demo.py --reset` | vide les tables puis saisit, par l'API, 24 clients, 18 affaires et leurs factures (sauvegarder avant) |

Les résultats de chaque script sont dans `results/`.

Vidéo de démonstration : `docs/video/demo_crm.mp4`, enregistrée par `tools/video/record_demo.py`
puis montée par `tools/video/assemble.py` (images du screencast de Chrome, ffmpeg).

## Ce que montrent les manifestes

- `k8s/00-namespaces.yaml` : `crm` (injection Istio active) et `crm-data` (bases, Redis, Kafka).
- `k8s/10-data.yaml` : cinq StatefulSets PostgreSQL 17 avec un volume de 1 Gio chacun, Redis 7, Kafka 3.8 en mode KRaft.
- `k8s/20-dapr-pubsub.yaml` : composant Dapr `pubsub` relié à Kafka.
- `k8s/21-dapr-resiliency.yaml` : politique Dapr de l'appel `deal-service` → `customer-service` (délai 2 s, 2 nouvelles tentatives, disjoncteur).
- `k8s/30-38` : un Deployment et un Service par composant, mise à jour progressive (`maxSurge: 1`, `maxUnavailable: 0`), sondes de démarrage, de vivacité et de disponibilité, requêtes et limites de ressources.
- `k8s/50-hpa.yaml` : `customer-service` entre 1 et 5 pods, cible 60 % de CPU.
- `k8s/60-istio.yaml` : Gateway et VirtualService, mTLS en mode STRICT, nouvelles tentatives et éjection des instances en erreur pour `customer-service` et `deal-service`.

Les manifestes sont générés par `tools/gen_k8s.py` ; le tableau de bord Grafana par `tools/gen_dashboard.py`.

## Test de charge

```bash
set -a; . ./.env; set +a
tools/watch_hpa.sh > results/hpa.csv &            # nombre de pods toutes les 5 s
CRM_USER=$SALES_USER CRM_PASSWORD=$SALES_PASSWORD k6 run loadtest/customers.js
```

Le scénario monte de 10 à 150 requêtes par seconde en 60 s, tient 120 s, puis redescend.
Mesure du 26 décembre 2026 sur un portable (kind, un nœud) : 24 970 requêtes, aucune en
échec, p95 à 200,6 ms. L'HPA demande 3 pods à 60 s et 5 à 76 s (secondes depuis le début du
relevé) ; les cinq sont prêts à 103 s et le service revient à 1 pod à 317 s. Données brutes dans `results/`.

## Limites connues

- Un seul nœud : l'autoscaling ajoute des pods, pas des machines.
- Les comptes utilisateurs sont fixés par variables d'environnement ; pas d'inscription.
- Les messages de validation de FastAPI restent en anglais.

## Intégration continue

`.github/workflows/ci.yml` : à chaque push, `mvn verify` (10 tests JUnit), vérification des services Python,
contrôle que `k8s/` correspond à `tools/gen_k8s.py`, construction des 10 images et analyse Trivy
(vulnérabilités hautes et critiques). Le déploiement sur le cluster reste manuel (`tools/deploy.sh`).

