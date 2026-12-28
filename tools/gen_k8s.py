#!/usr/bin/env python3
"""Génère les manifestes Kubernetes du CRM dans k8s/ (un fichier lisible par composant).

Deux espaces de noms :
  crm       : les 8 services, avec sidecar Istio (mTLS) et sidecar Dapr (événements)
  crm-data  : PostgreSQL x5, Redis, Kafka ; hors maillage, comme une couche de données gérée
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "k8s"
VERSION = "1.0.0"
# Version déployée par service ; les autres restent en VERSION.
# deal-service 1.1.0 : appel à customer-service par Dapr, 503 au lieu de « client inexistant » en cas de panne.
VERSIONS = {"deal-service": "1.1.0", "control-service": "1.1.0"}  # control-service 1.0.1 : PyJWT 2.14.0 (Trivy) ; 1.1.0 : simulation arrêtée au démarrage, fils bornés
# Interface : deux versions côte à côte ; Istio répartit le trafic (canary, blue-green, miroir).
# v1 et v2 servent aux tests de stratégies (tools/test_strategies.py) ; v3 = interface actuelle.
WEB_UI = {"v1": "1.0.0", "v2": "2.0.0", "v3": "3.0.0"}
WEB_UI_WEIGHTS = {"v1": 0, "v2": 0, "v3": 100}     # état final : v3 promue à 100 %

SERVICES = [
    # nom, langage, base, utilise Dapr, réplicas
    ("customer-service", "java", "customers", True, 1),
    ("deal-service", "java", "deals", True, 1),
    ("product-service", "java", "products", True, 1),
    ("invoice-service", "java", "invoices", True, 1),
    ("activity-service", "python", "activities", True, 1),
    ("notification-service", "python", None, True, 1),
    ("auth-service", "java", None, False, 1),
    ("api-gateway", "java", None, False, 1),
]
DATABASES = [s[2] for s in SERVICES if s[2]]


def write(name: str, text: str) -> None:
    (OUT / name).write_text(text.lstrip())
    print("écrit", name)


def namespaces() -> str:
    return """
apiVersion: v1
kind: Namespace
metadata:
  name: crm
  labels:
    istio-injection: enabled
---
apiVersion: v1
kind: Namespace
metadata:
  name: crm-data
"""


def postgres(db: str) -> str:
    return f"""
# Base PostgreSQL dédiée à un seul service (principe « une base par microservice »).
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: {db}-db
  namespace: crm-data
spec:
  serviceName: {db}-db
  replicas: 1
  selector:
    matchLabels: {{app: {db}-db}}
  template:
    metadata:
      labels: {{app: {db}-db, tier: data}}
    spec:
      containers:
        - name: postgres
          image: postgres:17
          ports: [{{containerPort: 5432}}]
          env:
            - {{name: POSTGRES_DB, value: {db}}}
            - {{name: POSTGRES_USER, value: crm}}
            - name: POSTGRES_PASSWORD
              valueFrom: {{secretKeyRef: {{name: crm-db, key: password}}}}
            - {{name: PGDATA, value: /var/lib/postgresql/data/pgdata}}
          readinessProbe:
            exec: {{command: [pg_isready, -U, crm]}}
            periodSeconds: 5
          resources:
            requests: {{cpu: 50m, memory: 96Mi}}
            limits: {{memory: 256Mi}}
          volumeMounts: [{{name: data, mountPath: /var/lib/postgresql/data}}]
  volumeClaimTemplates:
    - metadata: {{name: data}}
      spec:
        accessModes: [ReadWriteOnce]
        resources: {{requests: {{storage: 1Gi}}}}
---
apiVersion: v1
kind: Service
metadata:
  name: {db}-db
  namespace: crm-data
spec:
  selector: {{app: {db}-db}}
  ports: [{{port: 5432}}]
"""


def data_layer() -> str:
    parts = [postgres(db) for db in DATABASES]
    parts.append("""
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: crm-data
spec:
  replicas: 1
  selector:
    matchLabels: {app: redis}
  template:
    metadata:
      labels: {app: redis, tier: data}
    spec:
      containers:
        - name: redis
          image: redis:7-alpine
          ports: [{containerPort: 6379}]
          resources:
            requests: {cpu: 20m, memory: 32Mi}
            limits: {memory: 128Mi}
---
apiVersion: v1
kind: Service
metadata:
  name: redis
  namespace: crm-data
spec:
  selector: {app: redis}
  ports: [{port: 6379}]
---
# Kafka en mode KRaft (sans ZooKeeper), un seul broker : suffisant pour la démonstration.
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: kafka
  namespace: crm-data
spec:
  serviceName: kafka
  replicas: 1
  selector:
    matchLabels: {app: kafka}
  template:
    metadata:
      labels: {app: kafka, tier: data}
    spec:
      containers:
        - name: kafka
          image: apache/kafka:3.8.1
          ports: [{containerPort: 9092}, {containerPort: 9093}]
          env:
            - {name: KAFKA_NODE_ID, value: "1"}
            - {name: KAFKA_PROCESS_ROLES, value: "broker,controller"}
            - {name: KAFKA_LISTENERS, value: "PLAINTEXT://:9092,CONTROLLER://:9093"}
            - {name: KAFKA_ADVERTISED_LISTENERS, value: "PLAINTEXT://kafka.crm-data.svc.cluster.local:9092"}
            - {name: KAFKA_CONTROLLER_LISTENER_NAMES, value: CONTROLLER}
            - {name: KAFKA_LISTENER_SECURITY_PROTOCOL_MAP, value: "CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT"}
            - {name: KAFKA_CONTROLLER_QUORUM_VOTERS, value: "1@localhost:9093"}
            - {name: KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR, value: "1"}
            - {name: KAFKA_AUTO_CREATE_TOPICS_ENABLE, value: "true"}
            - {name: KAFKA_HEAP_OPTS, value: "-Xmx512m -Xms256m"}
          readinessProbe:
            tcpSocket: {port: 9092}
            initialDelaySeconds: 10
            periodSeconds: 5
          resources:
            requests: {cpu: 200m, memory: 512Mi}
            limits: {memory: 900Mi}
---
apiVersion: v1
kind: Service
metadata:
  name: kafka
  namespace: crm-data
spec:
  selector: {app: kafka}
  ports: [{name: tcp-kafka, port: 9092}]
""")
    return "---".join(parts)


def dapr_component() -> str:
    return """
# Bus d'événements : composant Dapr pub/sub sur Kafka. Les services ne connaissent que le nom « pubsub ».
apiVersion: dapr.io/v1alpha1
kind: Component
metadata:
  name: pubsub
  namespace: crm
spec:
  type: pubsub.kafka
  version: v1
  metadata:
    - {name: brokers, value: "kafka.crm-data.svc.cluster.local:9092"}
    - {name: consumerGroup, value: "{appID}"}
    - {name: authType, value: "none"}
    - {name: initialOffset, value: "oldest"}
"""


def control_service() -> str:
    return f"""
# Salle de contrôle « Cassez mon CRM » : provoque des pannes réelles et mesure la réparation.
# Droits limités à l'espace crm : lire et supprimer des pods, changer le nombre de pods,
# modifier le VirtualService de customer-service et créer une AuthorizationPolicy de coupure.
apiVersion: v1
kind: ServiceAccount
metadata:
  name: control-service
  namespace: crm
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: control-service
  namespace: crm
rules:
  - apiGroups: [""]
    resources: [pods]
    verbs: [get, list, watch, delete]
  - apiGroups: [apps]
    resources: [deployments, deployments/scale]
    verbs: [get, list, patch]
  - apiGroups: [networking.istio.io]
    resources: [virtualservices]
    verbs: [get, update]
  - apiGroups: [security.istio.io]
    resources: [authorizationpolicies]
    verbs: [get, create, delete]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: control-service
  namespace: crm
subjects: [{{kind: ServiceAccount, name: control-service, namespace: crm}}]
roleRef: {{apiGroup: rbac.authorization.k8s.io, kind: Role, name: control-service}}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: control-service
  namespace: crm
  labels: {{app: control-service, version: v1}}
spec:
  replicas: 1
  strategy:
    type: RollingUpdate
    rollingUpdate: {{maxSurge: 1, maxUnavailable: 0}}
  selector:
    matchLabels: {{app: control-service}}
  template:
    metadata:
      labels: {{app: control-service, version: v1}}
    spec:
      serviceAccountName: control-service
      containers:
        - name: control-service
          image: crm/control-service:{VERSIONS.get("control-service", VERSION)}
          imagePullPolicy: IfNotPresent
          ports: [{{name: http, containerPort: 8080}}]
          env:
            - name: JWT_SECRET
              valueFrom: {{secretKeyRef: {{name: crm-jwt, key: secret}}}}
            - name: SALES_USER
              valueFrom: {{secretKeyRef: {{name: crm-users, key: SALES_USER}}}}
            - name: SALES_PASSWORD
              valueFrom: {{secretKeyRef: {{name: crm-users, key: SALES_PASSWORD}}}}
          readinessProbe:
            httpGet: {{path: /control/health, port: http}}
            periodSeconds: 5
          resources:
            requests: {{cpu: 50m, memory: 128Mi}}
            limits: {{cpu: "1", memory: 384Mi}}
---
apiVersion: v1
kind: Service
metadata:
  name: control-service
  namespace: crm
  labels: {{app: control-service}}
spec:
  selector: {{app: control-service}}
  ports: [{{name: http, port: 8080, targetPort: http}}]
"""


def dapr_resiliency() -> str:
    return """
# Résilience de l'appel synchrone deal-service -> customer-service (invocation de service Dapr) :
# 2 s par tentative, 2 nouvelles tentatives à 500 ms, disjoncteur ouvert 30 s après 5 échecs de suite.
apiVersion: dapr.io/v1alpha1
kind: Resiliency
metadata:
  name: deal-to-customer
  namespace: crm
scopes: [deal-service]
spec:
  policies:
    timeouts:
      appel: 2s
    retries:
      reessai:
        policy: constant
        duration: 500ms
        maxRetries: 2
    circuitBreakers:
      disjoncteur:
        maxRequests: 1
        timeout: 30s
        trip: consecutiveFailures >= 5
  targets:
    apps:
      customer-service:
        timeout: appel
        retry: reessai
        circuitBreaker: disjoncteur
"""


def env_for(name: str, lang: str, db: str | None) -> list[str]:
    e = []
    if lang == "java" and db:
        e += [f"- {{name: DB_URL, value: \"jdbc:postgresql://{db}-db.crm-data.svc.cluster.local:5432/{db}\"}}",
              "- {name: DB_USER, value: crm}",
              "- name: DB_PASSWORD\n  valueFrom: {secretKeyRef: {name: crm-db, key: password}}"]
    if lang == "python" and db:
        e += ["- name: DB_PASSWORD\n  valueFrom: {secretKeyRef: {name: crm-db, key: password}}",
              f"- {{name: DATABASE_URL, value: \"postgresql+psycopg://crm:$(DB_PASSWORD)@{db}-db.crm-data.svc.cluster.local:5432/{db}\"}}"]
    if name == "notification-service":
        e.append("- {name: REDIS_URL, value: \"redis://redis.crm-data.svc.cluster.local:6379/0\"}")
    if name == "deal-service":
        e.append("- {name: CUSTOMER_SERVICE_URL, value: \"http://localhost:3500/v1.0/invoke/customer-service/method\"}")
    if name in ("auth-service", "api-gateway"):
        e.append("- name: JWT_SECRET\n  valueFrom: {secretKeyRef: {name: crm-jwt, key: secret}}")
    if name == "auth-service":
        for k in ("ADMIN_USER", "ADMIN_PASSWORD", "SALES_USER", "SALES_PASSWORD"):
            e.append(f"- name: {k}\n  valueFrom: {{secretKeyRef: {{name: crm-users, key: {k}}}}}")
    if name == "api-gateway":
        for svc, var in [("auth-service", "AUTH_URL"), ("customer-service", "CUSTOMER_URL"),
                         ("deal-service", "DEAL_URL"), ("product-service", "PRODUCT_URL"),
                         ("invoice-service", "INVOICE_URL"), ("activity-service", "ACTIVITY_URL"),
                         ("notification-service", "NOTIFICATION_URL")]:
            e.append(f"- {{name: {var}, value: \"http://{svc}:8080\"}}")
    if lang == "java":
        e.append("- {name: JAVA_OPTS, value: \"-XX:MaxRAMPercentage=70 -XX:+UseSerialGC -Xss512k\"}")
    return e


def app(name: str, lang: str, db: str | None, dapr: bool, replicas: int) -> str:
    java = lang == "java"
    live, ready = (("/actuator/health/liveness", "/actuator/health/readiness") if java else ("/health", "/health"))
    metrics_path = "/actuator/prometheus" if java else "/metrics"
    annotations = [f"prometheus.io/scrape: \"true\"", f"prometheus.io/port: \"8080\"",
                   f"prometheus.io/path: \"{metrics_path}\""]
    if dapr:
        annotations += ["dapr.io/enabled: \"true\"", f"dapr.io/app-id: \"{name}\"", "dapr.io/app-port: \"8080\"",
                        "dapr.io/sidecar-memory-limit: \"128Mi\"", "dapr.io/sidecar-cpu-request: \"20m\""]
    ann = "\n".join("        " + a for a in annotations)
    env = "\n".join("            " + line.replace("\n", "\n            ") for line in env_for(name, lang, db))
    cpu_req, mem_req, mem_lim = ("100m", "256Mi", "512Mi") if java else ("50m", "96Mi", "256Mi")
    return f"""
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: crm
  labels: {{app: {name}, version: v1}}
spec:
  replicas: {replicas}
  # Mise à jour progressive : le nouveau pod doit être prêt avant l'arrêt de l'ancien.
  strategy:
    type: RollingUpdate
    rollingUpdate: {{maxSurge: 1, maxUnavailable: 0}}
  selector:
    matchLabels: {{app: {name}}}
  template:
    metadata:
      labels: {{app: {name}, version: v1}}
      annotations:
{ann}
    spec:
      containers:
        - name: {name}
          image: crm/{name}:{VERSIONS.get(name, VERSION)}
          imagePullPolicy: IfNotPresent
          ports: [{{name: http, containerPort: 8080}}]
          env:
            - {{name: PORT, value: "8080"}}
{env}
          startupProbe:
            httpGet: {{path: {live}, port: http}}
            periodSeconds: 3
            failureThreshold: 60
          livenessProbe:
            httpGet: {{path: {live}, port: http}}
            periodSeconds: 10
          readinessProbe:
            httpGet: {{path: {ready}, port: http}}
            periodSeconds: 5
          resources:
            requests: {{cpu: {cpu_req}, memory: {mem_req}}}
            limits: {{cpu: "1", memory: {mem_lim}}}
---
apiVersion: v1
kind: Service
metadata:
  name: {name}
  namespace: crm
  labels: {{app: {name}}}
spec:
  selector: {{app: {name}}}
  ports: [{{name: http, port: 8080, targetPort: http}}]
"""


def web_ui() -> str:
    parts = []
    for ver, tag in WEB_UI.items():
        name = "web-ui" if ver == "v1" else f"web-ui-{ver}"
        parts.append(f"""
# Interface web statique (nginx), version {ver} ({tag}). Istio choisit la version servie (DestinationRule web-ui).
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: crm
  labels: {{app: web-ui, version: {ver}}}
spec:
  replicas: 1
  strategy:
    type: RollingUpdate
    rollingUpdate: {{maxSurge: 1, maxUnavailable: 0}}
  selector:
    matchLabels: {{app: web-ui, version: {ver}}}
  template:
    metadata:
      labels: {{app: web-ui, version: {ver}}}
    spec:
      containers:
        - name: web-ui
          image: crm/web-ui:{tag}
          imagePullPolicy: IfNotPresent
          ports: [{{name: http, containerPort: 8080}}]
          readinessProbe:
            httpGet: {{path: /healthz, port: http}}
          resources:
            requests: {{cpu: 10m, memory: 16Mi}}
            limits: {{memory: 64Mi}}
""")
    parts.append("""
apiVersion: v1
kind: Service
metadata:
  name: web-ui
  namespace: crm
spec:
  selector: {app: web-ui}
  ports: [{name: http, port: 8080, targetPort: http}]
""")
    return "---".join(parts)


def hpa() -> str:
    return """
# Mise à l'échelle automatique : de 1 à 5 pods dès que la CPU moyenne dépasse 60 % de la demande.
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: customer-service
  namespace: crm
spec:
  scaleTargetRef: {apiVersion: apps/v1, kind: Deployment, name: customer-service}
  minReplicas: 1
  maxReplicas: 5
  metrics:
    - type: Resource
      resource:
        name: cpu
        target: {type: Utilization, averageUtilization: 60}
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 60
"""


def istio() -> str:
    return """
# Entrée publique : la passerelle Istio reçoit tout le trafic et l'envoie à api-gateway.
apiVersion: networking.istio.io/v1
kind: Gateway
metadata:
  name: crm-gateway
  namespace: crm
spec:
  selector: {istio: ingressgateway}
  servers:
    - port: {number: 80, name: http, protocol: HTTP}
      hosts: ["*"]
---
apiVersion: networking.istio.io/v1
kind: VirtualService
metadata:
  name: crm-entry
  namespace: crm
spec:
  hosts: ["*"]
  gateways: [crm-gateway]
  http:
    - match: [{uri: {prefix: /api/}}]
      route: [{destination: {host: api-gateway, port: {number: 8080}}}]
      timeout: 10s
    - match: [{uri: {prefix: /control}}]
      route: [{destination: {host: control-service, port: {number: 8080}}}]
    - match: [{uri: {prefix: /jaeger}}]
      route: [{destination: {host: tracing.istio-system.svc.cluster.local, port: {number: 80}}}]
    - route:
""" + "".join(f"        - {{destination: {{host: web-ui, subset: {v}, port: {{number: 8080}}}}, weight: {w}}}\n"
              for v, w in WEB_UI_WEIGHTS.items()) + """---
# Versions de l'interface, désignées par l'étiquette « version » des pods.
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: web-ui
  namespace: crm
spec:
  host: web-ui
  subsets:
""" + "".join(f"    - {{name: {v}, labels: {{version: {v}}}}}\n" for v in WEB_UI) + """
---
# mTLS obligatoire entre tous les pods de l'espace crm.
apiVersion: security.istio.io/v1
kind: PeerAuthentication
metadata:
  name: default
  namespace: crm
spec:
  mtls: {mode: STRICT}
---
""" + "---\n".join(RESILIENCE.replace("{svc}", svc) for svc in ("customer-service", "deal-service"))


RESILIENCE = """# Résilience vers {svc} : 2 nouvelles tentatives, éjection d'une instance après 3 erreurs 5xx.
apiVersion: networking.istio.io/v1
kind: VirtualService
metadata:
  name: {svc}
  namespace: crm
spec:
  hosts: [{svc}]
  http:
    - route: [{destination: {host: {svc}}}]
      retries: {attempts: 2, perTryTimeout: 2s, retryOn: "5xx,connect-failure,reset"}
---
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: {svc}
  namespace: crm
spec:
  host: {svc}
  trafficPolicy:
    outlierDetection:
      consecutive5xxErrors: 3
      interval: 10s
      baseEjectionTime: 30s
"""


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    write("00-namespaces.yaml", namespaces())
    write("10-data.yaml", data_layer())
    write("20-dapr-pubsub.yaml", dapr_component())
    write("21-dapr-resiliency.yaml", dapr_resiliency())
    for i, s in enumerate(SERVICES):
        write(f"3{i}-{s[0]}.yaml", app(*s))
    write("38-web-ui.yaml", web_ui())
    write("39-control-service.yaml", control_service())
    write("50-hpa.yaml", hpa())
    write("60-istio.yaml", istio())
