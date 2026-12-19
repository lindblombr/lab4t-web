#!/usr/bin/env python3
"""Assemble and push a multi-arch OCI image index to the registry.

skopeo can copy single images but cannot create manifest lists, and
apple/container's `manifest` subcommand is not something to rely on
(apple/container#1495). So after `make push-registry` has pushed each
architecture as <tag>-<arch>, this tool fetches those manifests and PUTs
an OCI image index for <tag> — the multi-arch reference that containerd
resolves per node.

Credentials come from the skopeo authfile written by `make registry-login`
(the auths entry's base64 user:pass becomes the Basic auth header); no
secret is printed. Stdlib only.

Usage: python3 scripts/registry_index.py --registry HOST --repo NAME \
    --tag TAG --authfile PATH --arch arm64 --arch amd64
"""

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request

OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"
DOCKER_MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"
OCI_INDEX = "application/vnd.oci.image.index.v1+json"


def fail(msg: str) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def basic_auth(authfile: str, host: str) -> str:
    try:
        with open(authfile) as f:
            data = json.load(f)
    except OSError as e:
        fail(f"cannot read authfile {authfile}: {e}; run 'make registry-login' first")
    entry = (data.get("auths") or {}).get(host) or {}
    auth = entry.get("auth")
    if not auth:
        fail(f"no credentials for {host} in {authfile}; run 'make registry-login' first")
    return f"Basic {auth}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", required=True, help="host[:port] or http(s)://host[:port]")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--authfile", required=True)
    ap.add_argument("--arch", action="append", required=True)
    args = ap.parse_args()

    base = args.registry if "://" in args.registry else f"https://{args.registry}"
    host = args.registry.split("://", 1)[-1].rstrip("/")
    auth = basic_auth(args.authfile, host)

    manifests = []
    for arch in args.arch:
        url = f"{base}/v2/{args.repo}/manifests/{args.tag}-{arch}"
        req = urllib.request.Request(url, headers={
            "Accept": f"{OCI_MANIFEST}, {DOCKER_MANIFEST}",
            "Authorization": auth,
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
                media = resp.headers.get("Content-Type", OCI_MANIFEST).split(";")[0]
        except urllib.error.HTTPError as e:
            fail(f"GET {url} failed: HTTP {e.code} {e.reason}")
        except urllib.error.URLError as e:
            fail(f"GET {url} failed: {e.reason}")
        if media not in (OCI_MANIFEST, DOCKER_MANIFEST):
            media = OCI_MANIFEST
        digest = "sha256:" + hashlib.sha256(body).hexdigest()
        manifests.append({
            "mediaType": media,
            "size": len(body),
            "digest": digest,
            "platform": {"architecture": arch, "os": "linux"},
        })
        print(f"  {arch}: {digest} ({len(body)} bytes)")

    index = {"schemaVersion": 2, "mediaType": OCI_INDEX, "manifests": manifests}
    payload = json.dumps(index, indent=2).encode()
    put_url = f"{base}/v2/{args.repo}/manifests/{args.tag}"
    req = urllib.request.Request(put_url, data=payload, method="PUT", headers={
        "Content-Type": OCI_INDEX,
        "Authorization": auth,
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"PUT {put_url} -> HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        fail(f"PUT {put_url} failed: HTTP {e.code} {e.reason}: {e.read()[:200]!r}")
    except urllib.error.URLError as e:
        fail(f"PUT {put_url} failed: {e.reason}")
    print(f"multi-arch index {args.repo}:{args.tag} "
          f"sha256:{hashlib.sha256(payload).hexdigest()}")


if __name__ == "__main__":
    main()
