# Agent instructions — lab4t-web

These rules apply to ANY agent operating in this repository. They conform to
the lab4t governance standard defined in `SPEC.md` Part II (§7).

## Governance (from SPEC.md §7 — the fleet standard, GOV-1..GOV-23)

1. **SPEC.md is the governing document** — for this repo AND for every lab4t
   project. Material changes update it in the same change set. Implementation
   derives from the spec; divergence is a bug.
2. **Product pages stay current** — noteworthy feature changes update the
   affected project's product page in the same change set, grounded in what
   actually shipped.
3. **Releases pages stay current** — each project's `site/releases/index.html`
   lists changes by Feature / Enhancement / Bug Fix / Security Fix, newest
   first, grounded in real commits.
4. **Build from source, no binaries** — product pages carry source-repo links
   and build-from-source instructions with prerequisites.
5. **Deploy completes change sets (ALWAYS ask first)** — product-facing changes
   are not complete until the lab4t-web image carries them:

```
cd ~/work/lab4t-web
make sync                          # stages all sources (verify counts + no placeholders)
make image TAG=vN                  # next tag; check `helm get values` for the current one
./scripts/load-image.sh dev lab4t-web:vN
# helm upgrade lives IN the control-plane VM (host may not reach the API server):
container exec kiac-dev-control-plane sh -c 'export KUBECONFIG=/etc/kubernetes/admin.conf; helm upgrade lab4t-web /tmp/lab4t-web.tgz --namespace default --set-string image=lab4t-web:vN'
```

   **NEVER deploy without showing the user the exact commands and getting
   explicit confirmation — every time.** The hard rule for live systems
   (Apple Containers, Kubernetes) applies with full force: read-only inspection
   is fine; any state change needs prior approval. Note the chart's `image` is
   a plain string — use `--set-string image=lab4t-web:vN` (the table form
   produces an invalid map).

8. **Homebrew tap (GOV-13..15).** `lindblombr/homebrew` (`~/work/homebrew`) is
   the lab's primary distribution channel. lab4t-web itself has no user-facing
   formula (it is site infrastructure), but the tap's maintenance rule applies
   to every product repo: head-based formulas, edited only when the build shape
   changes, updated AFTER push-to-origin.

9. **Push to origin — the FINAL step (GOV-17).** After a change set is
   committed and verified, push to origin. Before pushing: remote reachable,
   local is a fast-forward of remote (surface divergence explicitly), nothing
   sensitive in the pushed history. Deploy (step 7) is a separate confirmation
   loop and does not replace the push.

10. **GitHub-native development flow (GOV-18..23).** Changes to this repo
    (and every project repo) flow through GitHub issues + PRs once the PAT is
    wired — not direct pushes (bootstrap-only until then): issue first
    (`lindblombr/lab4t-web`), branch tied to the issue, PR with `Closes #<n>`,
    human reviews and merges (agents never self-merge without explicit
    approval), then downstream steps run (product page / releases / formula /
    site deploy with confirmation). New project repos are created only after
    prompting the human for the name and getting confirmation. The PAT is held
    by the human and never committed, echoed, or written to any file; without
    auth, prepare the branch + PR content locally and report — never fake the
    flow.

## Repo-specific

- `sources.yaml` is the single source of truth for site content; `make sync`
  rebuilds staging from scratch. Source repos are read-only.
- Pipeline scripts are zero-dependency Python (stdlib only).
- Never commit session transcripts/agent artifacts (they can embed secrets).
- Verify before proposing deploy: `make sync` → staged tree + index cards have
  real descriptions → browser-check changed pages.
