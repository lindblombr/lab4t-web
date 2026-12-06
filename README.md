# lab4t-web

One web presence for the home lab: a declarative pipeline that consolidates
static content from several repositories/projects into a **single OCI asset
image**, loads it onto Kubernetes nodes, and serves it with Caddy from an OCI
image volume — fronted by Macaddy (or any edge reverse proxy) for TLS/auth.

```
sources.yaml ──make sync──> build/site/ ──make image──> OCI asset image
   (declarative)    (consolidate     (apple container    (kiac load image
    per-project      + central        build)               -> every node's
     sources)        index)                                containerd)
                                                                |
                                              helm install ─────┘
                                              (chart mounts image
                                               read-only at /web;
                                               Caddy file_server)
```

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
make image TAG=v1         # container build -> localhost/lab4t-web:v1
make load  TAG=v1         # kiac load image --name dev (no registry needed)
make install TAG=v1       # helm upgrade --install lab4t-web ./chart --set assetImage=...
```

No registry, no push credentials: `kiac load image` copies from the Apple
container store directly into every node's containerd, and the chart mounts
the image as a Kubernetes **image volume** (read-only at `/web`).

## Requirements (hard floor)

| Component | Version | Why |
|---|---|---|
| Kubernetes | >= 1.36 | image volumes GA, on by default |
| containerd | 2.x | CRI Mount.image support |
| Caddy image | `caddy:2.11.9-alpine` | matches Macaddy's pinned runtime line |

Older clusters: upgrade them. No initContainer fallback by design.

## Serving & edge

The pod is plain HTTP only — TLS and auth terminate at the edge. From Macaddy:
add a vhost (e.g. `lab4t.xyz` or `www.lab4t.xyz`) with a route to the
Gateway/HTTPRoute or the Service. Per-route auth means an internal dashboard
can sit behind OAuth while the public site stays open — no chart changes.

## Layout

```
sources.yaml        declarative manifest (the thing you edit)
scripts/sync.py     manifest -> build/site/ consolidation + index generation
scripts/gen_index.py central index generator
chart/              Helm chart (Caddy + image volume + Service + HTTPRoute)
Containerfile       FROM scratch + COPY build/site/ /web/
Makefile            sync / image / load / install / template / lint
```
