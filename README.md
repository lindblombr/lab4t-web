# lab4t-web

One web presence for the home lab: a declarative pipeline that consolidates
static content from several repositories/projects into a **single container
image** (official Caddy + your content layered on top), loads it onto
Kubernetes nodes, and serves it. Fronted by Macaddy (or any edge reverse
proxy) for TLS/auth.

```
sources.yaml ──make sync──> build/site/ ──make image──> lab4t-web:TAG
   (declarative)    (consolidate     (caddy base +     (apple container
    per-project      + central        content baked      build)
     sources)        index)           in at /web)             |
                                                    make load ─┘
                                              (kiac load image ->
                                               every node's containerd)
                                                       |
                                              make install
                                              (helm upgrade --install;
                                               Deployment runs the image)
```

No OCI image volumes, no registry, no k8s >= 1.36 floor: the content is part
of the image, so Kubernetes just runs a normal container. `kiac load image`
stages it on the nodes without any push/pull credentials.

## The manifest

`sources.yaml` is the single source of truth. Each entry syncs a source
directory (or one file) from any local repo/project into
`build/site/<name>/`:

```yaml
site:
  title: "lab4t.xyz"
sources:
  - name: macaddy
    path: ../mac-gateway/web        # any local project
    include: ["*.html", "assets/**"]
  - name: keelog
    path: ../keelog/site
```

Optional per-project index metadata: a `site.json` in the source dir
(`title`, `description`, `href`, `icon`). The generator (`scripts/gen_index.py`)
builds the central `index.html` from the manifest + metadata — one card per
project.

Staging is rebuilt from scratch every run, so deleted sources never linger.
Source repos are only ever read, never modified.

## Pipeline

```sh
make sync                 # rebuild build/site from sources.yaml
make image TAG=v1         # container build -> lab4t-web:v1 (caddy + content)
make load  TAG=v1         # kiac load image --name dev (no registry needed)
make install TAG=v1       # helm upgrade --install, image set from the same TAG
```

The chart's ConfigMap Caddyfile (`auto_https off`, `root * /web`,
`file_server`) mounts over the image's baked-in default, so config stays
declarative while content ships in the image.

## Registry pull secrets (optional)

By default the image is staged on the nodes with `kiac load image`, so no
registry credentials are needed. When the Deployment instead **pulls** the
image from a private registry (e.g. `registry.lab4t.xyz`), the node needs
credentials: create a `kubernetes.io/dockerconfigjson` secret in the
release namespace and enable it in the chart.

Generic example (substitute your registry, namespace, and credentials —
never commit them):

```sh
kubectl create secret docker-registry lab4t-registry \
  --namespace <namespace> \
  --docker-server=registry.example.com \
  --docker-username='<registry-user>' \
  --docker-password='<password-or-token>'
```

Then enable it (the default secret name is `lab4t-registry`; override
`imagePullSecret.name` if yours differs):

```yaml
imagePullSecret:
  enabled: true
  name: lab4t-registry
```

or on the command line:

```sh
helm upgrade --install lab4t-web ./chart --namespace <namespace> \
  --set image=lab4t-web:v17 \
  --set imagePullSecret.enabled=true \
  --set imagePullSecret.name=lab4t-registry
```

With `imagePullSecret.enabled=false` (the default) nothing is rendered, so
kiac-staged deploys stay credential-free.

## Requirements

| Component | Version | Why |
|---|---|---|
| Kubernetes | any with Deployments | plain container image; no image volumes |
| Caddy base | `caddy:2.11.9-alpine` | matches Macaddy's pinned runtime line |

## Serving & edge

The pod is plain HTTP only — TLS and auth terminate at the edge. From Macaddy:
add a vhost (e.g. `lab4t.xyz` or `www.lab4t.xyz`) with a route to the
Gateway/HTTPRoute or the Service. Per-route auth means an internal dashboard
can sit behind OAuth while the public site stays open — no chart changes.

## Layout

```
sources.yaml        declarative manifest (the thing you edit)
analysis/           in-repo analysis write-ups (synced as the `analysis` source, section: analysis)
Containerfile       caddy base + COPY build/site/ /web/ + default Caddyfile
Caddyfile           default standalone config (chart's ConfigMap wins)
scripts/sync.py     manifest -> build/site/ consolidation + index generation
scripts/gen_index.py central index generator
chart/              Helm chart (Deployment + ConfigMap Caddyfile + Service + HTTPRoute)
Makefile            sync / image / load / install / template / lint
```
