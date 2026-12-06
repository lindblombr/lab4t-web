# lab4t-web asset image: the consolidated site staging tree.
#
# `make sync` builds build/site/ from sources.yaml (several repos/projects
# under subdirectories + a generated central index). This image bakes that
# staging tree in; the Helm chart mounts it read-only at /web via a
# Kubernetes OCI image volume (k8s >= 1.36, containerd 2.x).
#
# Build with Apple's container CLI: `make image` (container build).
FROM scratch
COPY build/site/ /web/
