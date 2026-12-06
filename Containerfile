# lab4t-web: consolidated site content layered onto the official Caddy image.
#
# `make sync` builds build/site/ from sources.yaml (several repos/projects
# under subdirectories + a generated central index). This image layers that
# tree onto caddy and bakes in a default Caddyfile; the Helm chart can still
# override config by mounting its ConfigMap at /etc/caddy/Caddyfile.
#
# No OCI image volume and no k8s >= 1.36 requirement: this is a plain
# container image. `kiac load image` stages it on the nodes and the
# Deployment runs it directly.
#
# Base pinned to match Macaddy's runtime line (Caddy 2.11.9). Override with
# --build-arg CADDY_IMAGE=... if the pin ever needs moving.
ARG CADDY_IMAGE=caddy:2.11.9-alpine
FROM ${CADDY_IMAGE}

# Default config for standalone runs; the chart's ConfigMap mount wins when
# installed via Helm (that is the intended production path).
COPY Caddyfile /etc/caddy/Caddyfile

# The consolidated site. Served by the Caddyfile at /web.
COPY build/site/ /web/
