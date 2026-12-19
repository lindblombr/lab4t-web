#!/usr/bin/env python3
"""
lab4t-web content sync.

Reads a declarative site manifest (default: sources.yaml) and consolidates
web assets from several source repositories/projects into a single staging
tree (default: build/site) that becomes the OCI asset image's /web root.

Manifest shape (YAML):

    site:
      title: "lab4t.xyz"
    sources:
      - name: macaddy              # subdir name under the site root
        path: ../mac-gateway/web   # source dir (absolute or relative to repo root)
        from: index.html           # optional: copy a single file instead of the dir
        include: ["*.html", "assets/**"]   # optional glob filters (fnmatch-style)
        exclude: ["*.map"]                 # optional
      - name: keelog
        path: ../keelog/site

Every source lands at build/site/<name>/..., and build/site/index.html is the
central index. The generator (index.py) builds that index from the manifest
plus each source's optional site.json metadata.

Design rules:
- Staging is rebuilt from scratch every run (rm -rf build/site) so removed
  sources/files never linger in the image.
- Sources are copied, never moved; the source repos are untouched.
- A missing source dir is a hard error (fail loudly, like the rest of this
  toolchain) unless marked optional: true.
"""

import fnmatch
import json
import os
import shutil
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_DIR = os.path.join(REPO_ROOT, "build")
SITE_DIR = os.path.join(BUILD_DIR, "site")


def fail(msg: str) -> "None":
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def load_manifest(path: str) -> dict:
    """Minimal YAML-subset parser (no third-party deps, matching house style).

    Supports the manifest shape documented in the module docstring: nested
    mappings by indentation, lists of mappings via '- key: value', and
    inline lists via [a, b, c]. Quoted strings supported. Good enough for
    sources.yaml; if the manifest ever outgrows this, swap in PyYAML.
    """
    try:
        import yaml  # type: ignore
        with open(path) as f:
            return yaml.safe_load(f)
    except ImportError:
        pass

    root: dict = {}
    # Stack of (indent, container). A container is a dict or a list. When a
    # key's value is empty we push a placeholder dict; if the NEXT line is a
    # list item ("- ...") at deeper indent we convert the placeholder to a
    # list in place (YAML's ambiguous empty-value case).
    stack: list = [(-1, root)]
    with open(path) as f:
        lines = f.readlines()
    i = 0
    while i < len(lines):
        raw = lines[i].rstrip("\n")
        i += 1
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        container = stack[-1][1]
        if stripped.startswith("- "):
            if not isinstance(container, list):
                fail(f"{path}: list item outside a list at: {raw}")
            item: dict = {}
            container.append(item)
            stack.append((indent, item))
            rest = stripped[2:]
            if ":" in rest:
                k, v = rest.split(":", 1)
                item[k.strip()] = parse_value(v.strip())
        else:
            if ":" not in stripped:
                fail(f"{path}: expected key: value at: {raw}")
            k, v = stripped.split(":", 1)
            k, v = k.strip(), v.strip()
            if v == "":
                placeholder: dict = {}
                if isinstance(container, dict):
                    container[k] = placeholder
                    stack.append((indent, placeholder))
                elif container:
                    container[-1][k] = placeholder
                    stack.append((indent, placeholder))
                # Look ahead: if the next content line is a list item deeper
                # than this key, convert the placeholder into a list.
                j = i
                while j < len(lines) and (not lines[j].strip() or lines[j].strip().startswith("#")):
                    j += 1
                if j < len(lines):
                    nxt = lines[j].rstrip("\n")
                    nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                    if nxt.strip().startswith("- ") and nxt_indent > indent:
                        if isinstance(container, dict):
                            container[k] = []
                        else:
                            container[-1][k] = []
                        stack.pop()  # drop the dict placeholder
                        stack.append((indent, container[k]))
            else:
                if isinstance(container, dict):
                    container[k] = parse_value(v)
                elif container:
                    container[-1][k] = parse_value(v)
    return root


def parse_value(v: str):
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        return [parse_value(p.strip()) for p in inner.split(",")]
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    if v.lower() in ("true", "yes"):
        return True
    if v.lower() in ("false", "no"):
        return False
    return v


def resolve(path: str) -> str:
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(REPO_ROOT, path))


def included(rel: str, include: list, exclude: list) -> bool:
    if include and not any(fnmatch.fnmatch(rel, pat) for pat in include):
        return False
    if any(fnmatch.fnmatch(rel, pat) for pat in exclude):
        return False
    return True


def copy_tree(src: str, dst: str, include: list, exclude: list) -> int:
    count = 0
    for dirpath, dirnames, filenames in os.walk(src):
        rel_dir = os.path.relpath(dirpath, src)
        # Prune hidden/VCS dirs unconditionally.
        dirnames[:] = [d for d in dirnames if d not in (".git", ".build", "node_modules")]
        for name in list(filenames):
            rel = os.path.normpath(os.path.join(rel_dir, name)) if rel_dir != "." else name
            if not included(rel, include, exclude):
                continue
            s = os.path.join(dirpath, name)
            d = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy2(s, d)
            count += 1
    return count


def main() -> None:
    manifest_path = sys.argv[1] if len(sys.argv) > 1 else "sources.yaml"
    if not os.path.isabs(manifest_path):
        manifest_path = os.path.join(REPO_ROOT, manifest_path)
    if not os.path.exists(manifest_path):
        fail(f"manifest not found: {manifest_path}")
    if manifest_path.endswith(".json"):
        with open(manifest_path) as f:
            manifest = json.load(f)
    else:
        manifest = load_manifest(manifest_path) or {}
    sources = manifest.get("sources") or []
    if not sources:
        fail("manifest declares no sources")

    # Rebuild staging from scratch.
    if os.path.exists(SITE_DIR):
        shutil.rmtree(SITE_DIR)
    os.makedirs(SITE_DIR)

    total = 0
    entries = []  # (name, url, meta) for the index generator
    for src in sources:
        name = src.get("name") or fail("source without name")
        path = resolve(src.get("path") or fail(f"source {name}: no path"))
        optional = bool(src.get("optional"))
        include = src.get("include") or []
        exclude = list(src.get("exclude") or []) + [".git", ".build", "node_modules"]
        dst = os.path.join(SITE_DIR, name)

        single = src.get("from")
        if single:
            s = os.path.join(path, single)
            if not os.path.exists(s):
                if optional:
                    print(f"skip (optional, missing): {name} <- {s}")
                    continue
                fail(f"source {name}: {s} not found")
            os.makedirs(dst, exist_ok=True)
            shutil.copy2(s, os.path.join(dst, os.path.basename(single)))
            total += 1
            print(f"copy   {name}: {single} (1 file)")
        else:
            if not os.path.isdir(path):
                if optional:
                    print(f"skip (optional, missing): {name} <- {path}")
                    continue
                fail(f"source {name}: directory not found: {path}")
            n = copy_tree(path, dst, include, exclude)
            total += n
            print(f"sync   {name}: {n} files <- {path}")

        # Optional per-source metadata for the index: <path>/site.json
        meta_path = os.path.join(path, "site.json")
        meta = {}
        if os.path.exists(meta_path):
            try:
                with open(meta_path) as f:
                    meta = json.load(f)
            except json.JSONDecodeError as e:
                fail(f"source {name}: invalid site.json: {e}")
        entries.append({"name": name, "url": f"{name}/", "meta": meta,
                        "section": src.get("section") or "projects"})

    # Hand off to the index generator.
    gen = os.path.join(REPO_ROOT, "scripts", "gen_index.py")
    if os.path.exists(gen):
        import subprocess
        subprocess.run([sys.executable, gen, "--staging", SITE_DIR,
                        "--manifest", json.dumps(manifest),
                        "--entries", json.dumps(entries)], check=True)

    print(f"\nstaged {total} files into {os.path.relpath(SITE_DIR, REPO_ROOT)}")


if __name__ == "__main__":
    main()
