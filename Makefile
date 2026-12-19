# lab4t-web pipeline:
#   sources.yaml --(make sync)--> build/site/ --(make image)--> layered Caddy image
#   --(make load)--> cluster nodes --(helm)--> served by Caddy at /web.
#
# The site content is baked ONTO the Caddy image (Containerfile), so there is
# no OCI image volume and no k8s >= 1.36 requirement: a plain container image,
# staged on the nodes with kiac, run directly by the Deployment.
#
# Usage:
#   make sync                 # fresh temp clones (main/latest) -> build/site
#   make image TAG=v1         # container build -t lab4t-web:TAG (caddy + content)
#   make load  TAG=v1 [CLUSTER=dev]   # kiac load image onto cluster nodes
#   make install TAG=v1 [RELEASE=lab4t-web]  # push-registry, then helm upgrade
#   make template TAG=v1      # render manifests locally (no cluster)
#   make lint                 # helm lint
#   make clean                # remove staging + local image
#   make clone-deps                   # fresh temp clones of external sources (main/latest)
#   make push-registry TAG=v1         # chained: clone-deps -> sync -> per-arch
#                                     # builds (linux/arm64 + linux/amd64) ->
#                                     # OCI export -> skopeo push per arch ->
#                                     # multi-arch OCI index PUT.
#                                     # Requires `container` + `skopeo`.

TAG ?= latest
CLUSTER ?= dev
RELEASE ?= lab4t-web
NAMESPACE ?= default
# The layered site image. `make install` passes this same value as the chart's
# `image`, and check-image guards against the chart default drifting from it.
IMAGE := lab4t-web:$(TAG)
CHART := chart
# Resolved manifest written by clone-deps: external source paths point at
# fresh temporary clones (main/latest) instead of sibling checkouts.
DEPS_MANIFEST := build/sources.resolved.json

.PHONY: sync image load install template lint check-image clean

sync: clone-deps
	python3 scripts/sync.py $(DEPS_MANIFEST)

image: sync
	container build -t $(IMAGE) .

# Load via scripts/load-image.sh, NOT `kiac load image`: the node CRI stamps
# ctr-imported images with an immediately-expired gc.expire and containerd's
# GC deletes the name within seconds (root-caused via node containerd logs).
# The script imports with CRI's normalized name and pushes gc.expire into the
# future so the name survives until a pod references it. See the script header.
load: image check-image
	./scripts/load-image.sh $(CLUSTER) $(IMAGE)

# One-shot: push-registry builds and pushes first (registry login + push are
# state changes; run only with confirmation per LW-8).
install: check-image push-registry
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

# --- Zot registry push (portable) -------------------------------------------
# apple/container #2420: `container registry login` can fail the Bearer token
# flow. Zot challenges with Basic auth, so export the image to an OCI tar with
# `container image save` and push with skopeo. Works from any Mac with
# `container` + `skopeo` and registry access; no sibling checkouts needed
# (build first with `make image TAG=vN` where the sources exist).
# Credentials: ZOT_REGISTRY_USER / ZOT_REGISTRY_PASSWORD env vars win;
# otherwise read from the login Keychain (account zot-registry, services
# lab4t-zot-username / lab4t-zot-api-key). The password is piped to skopeo via
# --password-stdin and is never echoed or placed in argv.
REGISTRY ?= registry.lab4t.xyz
IMAGE_REPO := $(firstword $(subst :, ,$(IMAGE)))
ARCHES ?= arm64 amd64
REGISTRY_SCHEME ?= https
ZOT_KC_ACCOUNT ?= zot-registry
ZOT_KC_USER_SERVICE ?= lab4t-zot-username
ZOT_KC_PASS_SERVICE ?= lab4t-zot-api-key
ZOT_AUTHFILE ?= $(HOME)/.config/containers/auth.json

.PHONY: clone-deps image-multi registry-login push-registry

clone-deps:
	@command -v python3 >/dev/null 2>&1 || { echo "error: python3 not found"; exit 1; }
	python3 scripts/clone_deps.py sources.yaml --resolved $(DEPS_MANIFEST)

registry-login:
	@command -v skopeo >/dev/null 2>&1 || { echo "error: skopeo not found (brew install skopeo)"; exit 1; }
	@set -e; user="$${ZOT_REGISTRY_USER:-}"; pass="$${ZOT_REGISTRY_PASSWORD:-}"; \
	if [ -z "$$user" ] || [ -z "$$pass" ]; then \
		command -v security >/dev/null 2>&1 || { echo "error: set ZOT_REGISTRY_USER/ZOT_REGISTRY_PASSWORD, or use the macOS Keychain (security)"; exit 1; }; \
		[ -n "$$user" ] || user=$$(security find-generic-password -a $(ZOT_KC_ACCOUNT) -s $(ZOT_KC_USER_SERVICE) -w 2>/dev/null || true); \
		[ -n "$$pass" ] || pass=$$(security find-generic-password -a $(ZOT_KC_ACCOUNT) -s $(ZOT_KC_PASS_SERVICE) -w 2>/dev/null || true); \
	fi; \
	[ -n "$$user" ] && [ -n "$$pass" ] || { echo "error: registry credentials not found; set ZOT_REGISTRY_USER/ZOT_REGISTRY_PASSWORD or store them in Keychain (services $(ZOT_KC_USER_SERVICE) / $(ZOT_KC_PASS_SERVICE), account $(ZOT_KC_ACCOUNT))"; exit 1; }; \
	mkdir -p "$$(dirname "$(ZOT_AUTHFILE)")"; \
	printf '%s' "$$pass" | skopeo login $(REGISTRY) -u "$$user" --password-stdin --authfile $(ZOT_AUTHFILE); \
	chmod 600 $(ZOT_AUTHFILE)

image-multi: sync
	@command -v container >/dev/null 2>&1 || { echo "error: apple/container not found; run on a Mac with container installed"; exit 1; }
	@set -e; \
	for arch in $(ARCHES); do \
		container build --platform linux/$$arch -t $(IMAGE)-$$arch .; \
	done

# container 1.8.0 wraps `image save` output in an OCI index even for
# single-platform images, so skopeo must be told which instance to select
# (--override-os/--override-arch); otherwise it looks for a darwin instance
# on Mac hosts and fails. registry_index.py then assembles the multi-arch
# OCI index for $(TAG) from the pushed <tag>-<arch> manifests.
push-registry: image-multi
	@command -v container >/dev/null 2>&1 || { echo "error: apple/container not found; run on a Mac with container installed"; exit 1; }
	@command -v skopeo >/dev/null 2>&1 || { echo "error: skopeo not found (brew install skopeo)"; exit 1; }
	@set -e; \
	tmpd=$$(mktemp -d /tmp/lab4t-web-XXXXXX); \
	trap 'rm -rf "$$tmpd"' EXIT; \
	$(MAKE) --no-print-directory registry-login; \
	for arch in $(ARCHES); do \
		container image save -o "$$tmpd/$$arch.tar" $(IMAGE)-$$arch || { echo "error: cannot export $(IMAGE)-$$arch locally; build it first with 'make image-multi TAG=$(TAG)'"; exit 1; }; \
		skopeo copy --override-os linux --override-arch "$$arch" --authfile $(ZOT_AUTHFILE) oci-archive:"$$tmpd/$$arch.tar" docker://$(REGISTRY)/$(IMAGE_REPO):$(TAG)-$$arch; \
	done; \
	python3 scripts/registry_index.py --registry $(REGISTRY_SCHEME)://$(REGISTRY) \
		--repo $(IMAGE_REPO) --tag $(TAG) --authfile $(ZOT_AUTHFILE) \
		$(addprefix --arch ,$(ARCHES))
