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
#   make clone-deps                   # clone missing source repos from GitHub
#   make push-registry TAG=v1         # chained: clone-deps -> sync -> image
#                                     # build -> OCI export -> skopeo push to
#                                     # registry.lab4t.xyz (Basic auth;
#                                     # credentials from env or macOS Keychain).
#                                     # Requires `container` + `skopeo`.

TAG ?= latest
CLUSTER ?= dev
RELEASE ?= lab4t-web
NAMESPACE ?= default
# The layered site image. `make install` passes this same value as the chart's
# `image`, and check-image guards against the chart default drifting from it.
IMAGE := lab4t-web:$(TAG)
CHART := chart

.PHONY: sync image load install template lint check-image clean

sync: clone-deps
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
ZOT_KC_ACCOUNT ?= zot-registry
ZOT_KC_USER_SERVICE ?= lab4t-zot-username
ZOT_KC_PASS_SERVICE ?= lab4t-zot-api-key
ZOT_AUTHFILE ?= $(HOME)/.config/containers/auth.json

.PHONY: clone-deps registry-login push-registry

clone-deps:
	@command -v python3 >/dev/null 2>&1 || { echo "error: python3 not found"; exit 1; }
	python3 scripts/clone_deps.py sources.yaml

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

push-registry: image
	@command -v container >/dev/null 2>&1 || { echo "error: apple/container not found; run on a Mac with container installed"; exit 1; }
	@command -v skopeo >/dev/null 2>&1 || { echo "error: skopeo not found (brew install skopeo)"; exit 1; }
	@set -e; tar=$$(mktemp /tmp/lab4t-web-XXXXXX); \
	trap 'rm -f $$tar' EXIT; \
	container image save -o $$tar $(IMAGE) || { echo "error: cannot export $(IMAGE) locally; build it first with 'make image TAG=$(TAG)'"; exit 1; }; \
	$(MAKE) --no-print-directory registry-login; \
	skopeo copy --authfile $(ZOT_AUTHFILE) oci-archive:$$tar docker://$(REGISTRY)/$(IMAGE)
