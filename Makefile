# lab4t-web pipeline:
#   sources.yaml --(make sync)--> build/site/ --(make image)--> layered Caddy image
#   --(make load)--> cluster nodes --(helm)--> served by Caddy at /web.
#
# The site content is baked ONTO the Caddy image (Containerfile), so there is
# no OCI image volume and no k8s >= 1.36 requirement: a plain container image,
# staged on the nodes with kiac, run directly by the Deployment.
#
# Usage:
#   make sync                 # rebuild build/site from the manifest
#   make image TAG=v1         # container build -t lab4t-web:TAG (caddy + content)
#   make load  TAG=v1 [CLUSTER=dev]   # kiac load image onto cluster nodes
#   make install TAG=v1 [RELEASE=lab4t-web]  # helm upgrade --install
#   make template TAG=v1      # render manifests locally (no cluster)
#   make lint                 # helm lint
#   make clean                # remove staging + local image

TAG ?= latest
CLUSTER ?= dev
RELEASE ?= lab4t-web
NAMESPACE ?= default
# The layered site image. `make install` passes this same value as the chart's
# `image`, and check-image guards against the chart default drifting from it.
IMAGE := lab4t-web:$(TAG)
CHART := chart

.PHONY: sync image load install template lint check-image clean

sync:
	python3 scripts/sync.py sources.yaml

image: sync
	container build -t $(IMAGE) .

# Load via scripts/load-image.sh, NOT `kiac load image`: the node CRI stamps
# ctr-imported images with an immediately-expired gc.expire and containerd's
# GC deletes the name within seconds (root-caused via node containerd logs).
# The script imports with CRI's normalized name and pushes gc.expire into the
# future so the name survives until a pod references it. See the script header.
load: image check-image
	./scripts/load-image.sh $(CLUSTER) $(IMAGE)

install: check-image
	helm upgrade --install $(RELEASE) ./$(CHART) \
		--namespace $(NAMESPACE) \
		--set image=$(IMAGE)

template:
	helm template $(RELEASE) ./$(CHART) --set image=$(IMAGE)

lint:
	helm lint ./$(CHART) --set image=$(IMAGE)

# Guard against reference drift: the chart's image default must name the same
# image this Makefile builds. Catches typos before they become doomed pulls.
check-image:
	@chart_ref=$$(grep '^image:' $(CHART)/values.yaml | sed 's/^image:[[:space:]]*"\{0,1\}\([^"]*\)"\{0,1\}.*/\1/'); \
	if [ "$$chart_ref" != "$(IMAGE)" ]; then \
		echo "error: chart image ($$chart_ref) != Makefile IMAGE ($(IMAGE))" >&2; \
		echo "       use 'make install TAG=...' or update chart/values.yaml to match." >&2; \
		exit 1; \
	fi; \
	echo "reference check ok: $(IMAGE)"

clean:
	rm -rf build
	container image delete $(IMAGE) 2>/dev/null || true
