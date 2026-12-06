# lab4t-web pipeline:
#   sources.yaml --(make sync)--> build/site/ --(make image)--> OCI asset image
#   --(make load)--> cluster nodes (kiac) --(helm)--> served at /web by Caddy.
#
# Usage:
#   make sync                 # rebuild build/site from the manifest
#   make image TAG=v1         # container build -t localhost/lab4t-web:TAG
#   make load  TAG=v1 [CLUSTER=dev]   # kiac load image onto cluster nodes
#   make install TAG=v1 [RELEASE=lab4t-web]  # helm upgrade --install
#   make template TAG=v1      # render manifests locally (no cluster)
#   make lint                 # helm lint
#   make clean                # remove staging + local image

TAG ?= latest
CLUSTER ?= dev
RELEASE ?= lab4t-web
NAMESPACE ?= default
ASSET_IMAGE := localhost/lab4t-web:$(TAG)
CHART := chart

.PHONY: sync image load install template lint clean

sync:
	python3 scripts/sync.py sources.yaml

image: sync
	container build -t $(ASSET_IMAGE) .

load: image
	kiac load image --name $(CLUSTER) $(ASSET_IMAGE)

install:
	helm upgrade --install $(RELEASE) ./$(CHART) \
		--namespace $(NAMESPACE) \
		--set assetImage=$(ASSET_IMAGE)

template:
	helm template $(RELEASE) ./$(CHART) --set assetImage=$(ASSET_IMAGE)

lint:
	helm lint ./$(CHART) --set assetImage=$(ASSET_IMAGE)

clean:
	rm -rf build
	container image delete $(ASSET_IMAGE) 2>/dev/null || true
