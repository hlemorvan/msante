# Conventions — k8s/ (raw manifests + Helm chart)

Apply these rules whenever you touch `k8s/`.

## Mandatory labels and naming

- Label `app: msante-<service>` on the Deployment, its `selector`, its
  `template.labels`, and the `Service` pointing at it (e.g. `msante-gateway`,
  `msante-agents`, `msante-patient-record`). Never let this label diverge
  between the Deployment and its Service — that's what links them.
- `ConfigMap` named `<service>-config` in raw manifests,
  `{{ .Release.Name }}-<service>-config` in the Helm chart.
- One shared `Secret` (`gateway-secrets`) for every service — do not create
  a new one as long as the secret being stored (JWT/internal key) stays
  common to the whole stack.

## Network exposure

Only `gateway` has an `Ingress`. Any new internal service (like `agents` and
`patient-record`) stays `ClusterIP` with no Ingress — the browser must never
be able to reach it directly. If a task asks to expose an internal service,
confirm with the user before doing it: it breaks the "single entry point"
architecture.

## Adding a service to the Helm chart

Never add a subchart or a separate chart. Add extra templates under
`k8s/helm/msante-triage/templates/`, following
`patient-record-{configmap,deployment,service}.yaml` as the model:

1. Add a `{{- define "msante-triage.<service>" -}}` in `_helpers.tpl`.
2. Add `image.<service>` and `replicaCount.<service>` in `values.yaml`.
3. After any change, validate with
   `helm lint k8s/helm/msante-triage && helm template demo k8s/helm/msante-triage`
   — a K8s task is not done if this command fails.

## Consistency with docker-compose.yml

Every service in `docker-compose.yml` must have an equivalent raw manifest
(`k8s/<service>/`) and Helm template. Service names, ports, and environment
variables must match across all three (docker-compose, raw manifests,
Helm) — do not let them drift apart.
