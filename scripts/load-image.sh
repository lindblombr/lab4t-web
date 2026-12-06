#!/usr/bin/env bash
#
# Load a locally-built image onto every node of a kiac cluster, working
# around a containerd/CRI GC behavior that deletes imported image names.
#
# WHY THIS EXISTS (not just `kiac load image`):
#   On these nodes, when an image is imported with `ctr image import`, the
#   CRI plugin stamps it `io.cri-containerd.image=managed` with
#   `containerd.io/gc.expire=<import time>`. containerd's image GC then
#   deletes the name within seconds because no running container references
#   it yet (confirmed via node containerd logs: ImageCreate -> ImageDelete
#   ~200ms later). The image CONTENT persists; only the NAME is reaped, so
#   the kubelet later reports "image not present". `kiac load image` hits
#   this too (its post-import name verification races the GC).
#
#   The fix: after import, push `containerd.io/gc.expire` far into the
#   future so the name survives until a pod actually references it (once a
#   pod uses the image, CRI keeps it regardless). Verified: name persists
#   90s+ with a future expire vs. gone in <10s without.
#
# Usage: load-image.sh <cluster-name> <image-ref>
#   e.g. load-image.sh dev lab4t-web:v1
#
set -euo pipefail

CLUSTER="${1:?usage: load-image.sh <cluster> <image-ref>}"
REF="${2:?usage: load-image.sh <cluster> <image-ref>}"
FUTURE_EXPIRE="2030-01-01T00:00:00Z"

# Discover node VM names for this cluster (bash 3.2 compatible: no mapfile).
NODES=()
while IFS= read -r n; do
  [ -n "$n" ] && NODES+=("$n")
done < <(kiac get nodes 2>/dev/null | awk -v c="kiac-${CLUSTER}-" 'NR>1 && index($1,c)==1 {print $1}')
if [ "${#NODES[@]}" -eq 0 ]; then
  echo "error: no nodes found for cluster '${CLUSTER}' (expected kiac-${CLUSTER}-*)" >&2
  exit 1
fi

# Normalize the ref the way CRI does so the index-name matches what the
# kubelet will resolve: bare name+tag -> docker.io/library/<name>:<tag>.
norm_ref="$REF"
case "$REF" in
  */*) ;;                       # already has a registry/domain component
  *:*) norm_ref="docker.io/library/$REF" ;;
  *)   norm_ref="docker.io/library/$REF:latest" ;;
esac

echo "saving ${REF} ..."
TMP="$(mktemp -t lab4t-image-XXXXXX.tar)"
trap 'rm -f "$TMP"' EXIT
container image save "$REF" -o "$TMP"

for node in "${NODES[@]}"; do
  echo "loading into ${node} as ${norm_ref} ..."
  container exec -i "$node" sh -c "
    cat > /tmp/kiac-load.tar
    ctr -n k8s.io image import --index-name '$norm_ref' /tmp/kiac-load.tar >/dev/null 2>&1
    ctr -n k8s.io images label '$norm_ref' containerd.io/gc.expire='$FUTURE_EXPIRE' >/dev/null 2>&1
    rm -f /tmp/kiac-load.tar
  " < "$TMP"
done

# Give the CRI a moment to settle, then verify the name stuck on every node.
sleep 3
fail=0
for node in "${NODES[@]}"; do
  if container exec "$node" ctr -n k8s.io images ls -q 2>/dev/null | grep -qx "$norm_ref"; then
    echo "  ok: ${node}"
  else
    echo "  MISSING: ${node} (expected ${norm_ref})" >&2
    fail=1
  fi
done
[ "$fail" -eq 0 ] || { echo "error: image name not present on all nodes" >&2; exit 1; }
echo "loaded ${REF} -> ${norm_ref} on ${#NODES[@]} node(s), gc.expire pushed to ${FUTURE_EXPIRE}"
