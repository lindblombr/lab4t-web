# lab4t-web — Specification & Site Governance Standard

**Version:** 1.2.0
**Date:** 2026-12-06
**Status:** Active — this document is the governing standard for every lab4t
project (lab4t-web itself, macaddy, keelog, teach-me-everything, gameslop).

---

## 1. Purpose

lab4t-web is the consolidated web presence for the home lab: a declarative
pipeline that syncs product-facing content from each project repository into
one static site image, served from the kiac Kubernetes cluster and fronted by
Macaddy at the edge.

It is ALSO the reference implementation of the lab's documentation and
deployment governance (see §7). Every project in the lab conforms to §7.

## 2. Pipeline requirements

| ID | Level | Requirement |
|---|---|---|
| LW-1 | MUST | `sources.yaml` is the single source of truth for what appears on the site. Each entry declares `name`, `path`, and optional `include`/`exclude`/`optional`/`section`/`from`. |
| LW-2 | MUST | `make sync` rebuilds `build/site/` from scratch on every run — deleted sources never linger. Source repos are read-only inputs; the pipeline never writes to them. |
| LW-3 | MUST | Missing sources are hard errors unless the entry declares `optional: true` (then: warn and skip). |
| LW-4 | MUST | The central index (`index.html`) is generated from the manifest + per-project `site.json` metadata (`title`, `description`, `href`, `icon`). Zero placeholder descriptions ("No description") are allowed in the generated index. |
| LW-5 | MUST | The site image is official Caddy (pinned line, matching Macaddy's runtime pin) with content layered in at build time — no OCI image volumes, no registry, no Kubernetes version floor. |
| LW-6 | MUST | Image delivery to nodes uses `scripts/load-image.sh` (kiac load image under the CRI-normalized name + far-future `gc.expire` label). Never bare `kiac load image` — the CRI name-reaping race deletes unlabeled imports within ~200ms. |
| LW-7 | MUST | Serving Caddy speaks plain HTTP only (`auto_https off`); TLS and auth terminate at the Macaddy edge. |
| LW-8 | MUST | Deploy changes (image build → load → helm upgrade) are cluster mutations: the exact commands are shown to the user and explicit confirmation is obtained BEFORE execution. Every time, no exceptions. |
| LW-9 | MUST | The chart's `image` value is a plain string: upgrades use `--set-string image=lab4t-web:vN` (the `image.repository=`/`image.tag=` table form produces an invalid map). |
| LW-10 | MUST | Zero third-party Python dependencies in the pipeline scripts (stdlib only), matching the house style. |
| LW-11 | MUST | Registry distribution from any Mac with `container` + `skopeo`: `make push-registry TAG=vN` chains through `image-multi` (clone-deps → sync → per-arch `container build --platform` for linux/arm64 and linux/amd64), exports each arch (`container image save`) and pushes it with skopeo as `<tag>-<arch>`, then assembles the multi-arch OCI image index and PUTs it for `<tag>` via `scripts/registry_index.py` (stdlib urllib; Basic auth from the skopeo authfile; zot challenges with Basic auth, bypassing apple/container #2420's Bearer flow). Credentials come from `ZOT_REGISTRY_USER`/`ZOT_REGISTRY_PASSWORD` or the login Keychain (account `zot-registry`, services `lab4t-zot-username`/`lab4t-zot-api-key`), piped via `--password-stdin` and never echoed. Guards fail clearly on missing tools or credentials; `set -e` prevents a copy after a failed login. Complements LW-6; does not replace it for kiac-dev. |
| LW-12 | MUST | `make sync` always builds from fresh clones: `clone-deps` (a prerequisite of `sync`) wipes and re-clones each external `../<repo>/...` source into a temporary deps directory on every run (`gh repo clone`, fallback `git clone`; owner `lindblombr` via `LAB4T_GH_OWNER`, per-source `repo:` override), checks out `main` and fast-forwards (`git pull --ff-only`) so content is always latest; existing sibling checkouts are never read or modified. A resolved JSON manifest (`build/sources.resolved.json`) points `sync.py` at the temp clones while preserving the full manifest. `optional: true` clone failures warn and are skipped by sync per LW-3; required failures are hard errors. |
| LW-13 | SHOULD | Optional registry pull secret: `imagePullSecret.enabled` (default `false`) renders `imagePullSecrets: [{name: imagePullSecret.name}]` in the Deployment pod spec (default name `lab4t-registry`, overridable via `imagePullSecret.name`); the secret must exist in the release namespace as `kubernetes.io/dockerconfigjson` (generic setup in README.md). Disabled by default keeps kiac-staged deploys credential-free (LW-6). |

## 3. Verification

| ID | Level | Requirement |
|---|---|---|
| LW-V1 | MUST | `make sync` output is checked: staged file counts match expectations, every index card has a real description. |
| LW-V2 | MUST | After deploy, the live site is verified through the gateway (public URLs return 200 and carry the new content). |
| LW-V3 | SHOULD | Browser verification of changed pages before proposing deploy. |

## 4. Milestones

| M | Scope | Exit criteria |
|---|---|---|
| L1 | Consolidated pipeline (sources.yaml → sync → image → load → helm) | Multi-project site live behind Macaddy — **DONE 2026-12-06** |
| L2 | Layered image (content baked onto pinned Caddy; no image volumes) | Deploy unblocked, no k8s floor — **DONE 2026-12-06** (v4) |
| L3 | GC-proof image loading (`load-image.sh`) | Image names survive node restarts — **DONE 2026-12-06** |
| L4 | All five projects represented (macaddy, keelog, tme, gameslop, analysis) + releases pages | One image, four product pages + releases — **DONE 2026-12-06** (v11/v12) |
| L5 | Governance standard (this document) adopted by all projects | All repos conform to §7 — **IN PROGRESS 2026-12-06** |

## 5. Decision log

1. **Layered image over OCI image volumes (2026-12-06):** containerd's GC reaps
   `ctr`-imported image names within ~200ms (CRI plugin stamps
   `gc.expire=<now>`), making image volumes unusable without a label hack.
   Baking content onto the Caddy image removes the dependency, the k8s floor,
   and the "not present with pull policy of Never" failure class entirely.
2. **Import + far-future `gc.expire` as the load mechanism:** pinning
   (`io.cri-containerd.pinned`) was empirically insufficient; label removal
   insufficient; `containerd.io/gc.expire=2030-01-01T00:00:00Z` was the only
   variant that survived, including across container-system restarts.
3. **Zero-dependency Python for sync/index:** matches the house style; the
   manifest parser handles the needed YAML subset (swap in PyYAML only if the
   manifest outgrows it).
4. **Registry push via skopeo (2026-12-18):** apple/container #2420 makes
   `container registry login` unreliable for token-flow registries; zot
   challenges with Basic auth, so images are exported with
   `container image save` (OCI tar) and pushed with `skopeo copy`
   (`make push-registry`). Credentials come from env vars or the macOS
   Keychain. Adds a registry distribution path for lab0; kiac-dev delivery
   stays on LW-6 (`load-image.sh`).


5. **Chained registry push + automatic dependency clones (2026-12-18):**
   `push-registry` depends on `image`, and `sync` depends on `clone-deps`,
   so `make push-registry TAG=vN` handles the whole chain from a fresh
   clone. `clone_deps.py` reuses sync.py's stdlib manifest parser and
   never modifies existing checkouts.


6. **Multi-arch registry push (2026-12-18):** `image-multi` builds
   linux/arm64 and linux/amd64 variants (the Containerfile has no RUN
   steps, so cross-arch builds need no emulation); each arch is exported
   and pushed with skopeo as `<tag>-<arch>`, and `registry_index.py`
   assembles the OCI image index for `<tag>` via the registry API (skopeo
   cannot create manifest lists; apple/container#1495 tracks a `manifest`
   subcommand). kiac-dev delivery stays on LW-6.

7. **Fresh temp clones + one-shot install (2026-12-18):** `clone-deps`
   wipes and re-clones each external source into a temporary deps
   directory, checks out `main` and fast-forwards, and writes a resolved
   JSON manifest (`build/sources.resolved.json`) for `sync.py`; sibling
   checkouts are never read or modified. `make install` now depends on
   `push-registry` (clone/sync -> multi-arch build -> registry push ->
   helm upgrade). Aligning the Makefile image reference and check-image
   with the chart's registry ref (`registry.lab4t.xyz/lab4t-web:TAG`) is
   a follow-up.

---

# Part II — The lab4t project governance standard (§7 of the fleet rules)

Every lab4t project (product repos and this one) conforms to the following.
These rules are also recorded in each repo's `AGENTS.md` so any agent harness
picks them up.

## 7.1 Specification (requirements 1–3)

| ID | Level | Requirement |
|---|---|---|
| GOV-1 | MUST | Every project starts with a specification in `SPEC.md` (Markdown). The format is the **lab4t SPEC standard v1** (defined in 7.2). Projects whose specification already lives in another file (e.g. keelog's `docs/01-design.md`) keep it as the normative document but MUST carry a `SPEC.md` that states its status, version, and requirement-index mapping. |
| GOV-2 | MUST | All implementation derives from the SPEC. Code that contradicts the SPEC is a bug: fix the code or amend the SPEC in the same change set — never leave them diverged. |
| GOV-3 | MUST | The SPEC is kept up to date as part of every change set that materially changes behavior, architecture, or requirements. Non-material changes say so in the commit message and move on. |

### 7.2 The lab4t SPEC standard v1 (format decision, requirement 1)

A SPEC.md MUST contain, in order:

1. **Header block** — `Version` (semver), `Date`, `Status` (draft/active +
   honest implementation state), target platform.
2. **Vision & scope** — a short prose statement of what the product is and
   is not.
3. **Requirements tables** — grouped by area, one table per area. Each row:
   `| ID | Level | Requirement |`.
   - **Levels** use RFC 2119/8174 keywords: `MUST`, `SHOULD`, `MAY`. This is
     the currently accepted requirement-level vocabulary and the most
     agent-friendly convention: levels are parseable, unambiguous, and
     grep-able.
   - **IDs are stable and area-prefixed** (e.g. `VH-10` virtual hosts,
     `FR-7` functional requirement 7, `LW-1` lab4t-web pipeline). IDs are
     never reused or renumbered; retired IDs stay reserved with a note.
     Commits, tests, and Doctor checks reference IDs, so the spec is the
     backbone of traceability.
   - **EARS-style testability:** every MUST is verifiable by an automated
     test or a recorded acceptance run. Requirements that cannot be verified
     are prose in the vision section, not requirements.
4. **Milestones table** — `| M | Scope | Exit criteria |` with honest status
   per milestone (DONE with date + evidence, IN PROGRESS with what remains,
   BLOCKED with the blocker named).
5. **Decision log** — numbered decisions with date and rationale, including
   rejected alternatives. Decisions are appended, never rewritten.

Rationale for this format: it is what Macaddy's SPEC.md has used across
milestones M0–M8 with agent-driven development, and it combines the accepted
RFC 2119 level vocabulary with stable machine-referenceable IDs — the two
properties that make a spec usable by agents (traceability from commit →
requirement → test) rather than just human-readable.

## 7.3 Product page & release documentation (requirements 2, 4, 6, 7)

| ID | Level | Requirement |
|---|---|---|
| GOV-4 | MUST | Every project has a product page at `site/index.html` (macaddy: `web/index.html`), sharing the lab4t design system: Space Grotesk + JetBrains Mono, dark navy palette with a brand-derived accent, sticky/simple nav, kicker + h2 sections, back-link to the lab4t root, footer. |
| GOV-5 | MUST | A noteworthy feature change updates the product page in the same change set. Claims are grounded in what actually shipped — never advertise features that do not exist. |
| GOV-6 | MUST | Every project has a releases page at `site/releases/index.html` (beside the product page), entries grouped by **Feature / Enhancement / Bug Fix / Security Fix**, newest first, grounded in real commits — no invented version numbers or dates. |
| GOV-7 | MUST | Every product page carries a visible link to the project's source repository (`https://github.com/lindblombr/<repo>`). |
| GOV-8 | MUST | Products are built from source; no binaries are distributed. Every product page includes **Build from source / Getting started** instructions with prerequisites (toolchain, versions, platform), real commands, and expected output. Download buttons/links to prebuilt binaries are not permitted. |

## 7.4 Deployment completion (requirement 5)

| ID | Level | Requirement |
|---|---|---|
| GOV-9 | MUST | A change set with product-facing changes is not COMPLETE until the lab4t-web image has been rebuilt with those changes and deployed — i.e. `make sync` → `make image TAG=vN` → `./scripts/load-image.sh dev lab4t-web:vN` → in-VM `helm upgrade --set-string image=lab4t-web:vN`, then live verification. |
| GOV-10 | MUST | Deploy always requires showing the user the exact commands and receiving explicit confirmation first (LW-8). "Complete" means the confirmation loop has run; a change set may pause at "ready to deploy" with that state stated. |

## 7.5 Agent instructions (requirement 9)

| ID | Level | Requirement |
|---|---|---|
| GOV-11 | MUST | Every project repo carries an `AGENTS.md` conforming to this standard: it states the spec-currency, product-page, releases-page, build-from-source, push-to-origin, Homebrew, and deploy-with-approval rules, with the project's real commands and paths. |
| GOV-12 | MUST | AGENTS.md is updated when this standard changes. |

## 7.5a Distribution — Homebrew tap (requirement 10, added 2026-12-06)

| ID | Level | Requirement |
|---|---|---|
| GOV-13 | MUST | Every project publishes a Homebrew formula in the `lindblombr/homebrew` repository (the lab's primary distribution channel). Formulas handle all details: dependencies, build, and install. |
| GOV-14 | MUST | Formulas are head-based (build from the project's `main`), so ordinary content changes need no formula edit. A formula is updated after push-to-origin whenever the project's BUILD SHAPE changes: new dependencies, renamed build targets, moved bundle output, or changed install layout. |
| GOV-15 | MUST | Every product page shows the Homebrew install instructions for its formula (`brew tap lindblombr/homebrew <url>` + `brew install --HEAD lindblombr/<name>`), alongside the build-from-source instructions. |
| GOV-16 | MUST | Agent instruction sets end with push-to-origin as the final step: after a change set is committed and verified, agents push the project repo to its origin (per-project confirmation applies where the user requires it). |

## 7.5b Push-to-origin (requirement 11, added 2026-12-06)

| ID | Level | Requirement |
|---|---|---|
| GOV-17 | MUST | Pushing to origin is the final step of every change set in every project repo. Before pushing, agents verify: remote is reachable, local branch is a fast-forward of the remote (or the divergence is explicitly surfaced), and nothing sensitive (secrets, session artifacts) is in the pushed history. Where the user requires per-push confirmation, ask per repo. |

## 7.5c GitHub-native development flow (requirement 12, added 2026-12-06)

Changes to project repositories flow through GitHub issues and pull requests.
Direct pushes to `main` are reserved for the bootstrap period (before the PAT
is wired) and for user-approved exceptions.

| ID | Level | Requirement |
|---|---|---|
| GOV-18 | MUST | Every change set starts as specified work: the SPEC change (if material) comes first, then a **GitHub issue** on the project's repository describing the change — problem, approach, acceptance criteria. The issue is the unit of work; implementation branches reference it. |
| GOV-19 | MUST | New projects start with a GitHub repository. The agent prompts the human for the repository name and gets explicit confirmation BEFORE creating it (`gh repo create lindblombr/<name>`). No repo is created without a confirmed name. |
| GOV-20 | MUST | Implementation happens on a branch tied to the issue (`issue-<n>-<slug>` or `<slug>`), and the change is submitted as a **pull request** that references the issue (`Closes #<n>`). PR body: summary of the change, spec references (requirement IDs), test/verification evidence, and deploy notes if product-facing. |
| GOV-21 | MUST | The human reviews and merges PRs (or explicitly approves a merge). Agents never merge their own PRs without explicit approval; "ready for review" is the agent's stopping point. |
| GOV-22 | MUST | After merge, the standard downstream steps run in order: product page + releases updates (if product-facing) → Homebrew formula update (if build shape changed) → lab4t-web site deploy (with confirmation per GOV-10). The merged PR is the push-to-origin event; no separate direct push needed. |
| GOV-23 | MUST | GitHub authentication uses a PAT held by the human (`gh auth login` with the PAT, or `GH_TOKEN` in the environment). The token is never committed, echoed, or written to any file in any repo. If no auth is available, the agent prepares the branch + PR content locally and reports what would be pushed — it does not fake the flow. |

### Flow summary

```
spec change (if material)  →  GitHub issue  →  branch  →  implementation
      →  tests/verification  →  PR (Closes #n)  →  human review  →  merge
      →  downstream: product page / releases / formula / site deploy (confirm)
```

## 7.6 Fleet-wide conventions

- Secrets never committed or echoed; session/agent artifacts never committed.
- Commit messages state what changed and why; reference tests run.
- Live systems (Apple Containers, Kubernetes clusters) are read-only-inspectable
  without asking; any state change requires prior approval (the hard rule).