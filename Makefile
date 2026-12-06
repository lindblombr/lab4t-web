# lab4t-web pipeline:
#   sources.yaml --(make sync)--> build/site/ --(make image)--> OCI asset image
#   --(make load)--> cluster nodes (kiac) --(helm)--> served at /web by Caddy.
#
# Usage:
#   make sync                 # rebuild build/site from the manifest
#   make image TAG=v1         # container build -t lab4t-web:TAG
#   make load  TAG=v1 [CLUSTER=dev]   # kiac load image onto cluster nodes
#   make install TAG=v1 [RELEASE=lab4t-web]  # helm upgrade --install
#   make template TAG=v1      # render manifests locally (no cluster)
#   make lint                 # helm lint
#   make clean                # remove staging + local image

TAG ?= latest
CLUSTER ?= dev
RELEASE ?= lab4t-web
NAMESPACE ?= default
# Bare, unqualified reference on purpose: kiac imports it into the node's
# containerd under the Docker-normalized name (docker.io/library/lab4t-web:TAG)
# and the kubelet resolves the chart's image-volume reference the same way.
# A `localhost/` prefix breaks that symmetry (it reads as a registry domain)
# and any typo makes the node report "not present" and attempt a doomed pull.
ASSET_IMAGE := lab4t-web:$(TAG)
CHART := chart

.PHONY: sync image load install template lint check-image clean

sync:
	python3 scripts/sync.py sources.yaml

image: sync
	container build -t $(ASSET_IMAGE) .

load: image check-image
	kiac load image --name $(CLUSTER) $(ASSET_IMAGE)

install: check-image
	helm upgrade --install $(RELEASE) ./$(CHART) \
		--namespace $(NAMESPACE) \
		--set assetImage=$(ASSET_IMAGE)

template:
	helm template $(RELEASE) ./$(CHART) --set assetImage=$(ASSET_IMAGE)

lint:
	helm lint ./$(CHART) --set assetImage=$(ASSET_IMAGE)

# Guard against reference drift: the chart's assetImage must name the same
# image this Makefile builds and loads. Catches typos (log4t vs lab4t) and
# prefix mismatches before they become doomed pull attempts on the nodes.
check-image:
	@chart_ref=$$(grep '^assetImage:' $(CHART)/values.yaml | sed 's/^assetImage:[[:space:]]*"\{0,1\}\([^"]*\)"\{0,1\}.*/\1/'); \
	if [ "$$chart_ref" != "$(ASSET_IMAGE)" ]; then \
		echo "error: chart assetImage ($$chart_ref) != Makefile ASSET_IMAGE ($(ASSET_IMAGE))" >&2; \
		echo "       the node won't find the image and will attempt a registry pull." >&2; \
		exit 1; \
	fi; \
	echo "reference check ok: $(ASSET_IMAGE)"

clean:
	rm -rf build
	container image delete $(ASSET_IMAGE) 2>/dev/null || true
