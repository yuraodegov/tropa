# Workflow: branches, CI, CD, GitOps

## Branching strategy

```
main ─────●───────────●────────────●──────   protected: only merged PRs, always deployable
           \         / \          /
feature/x   ●──●──●─●   \        /           one branch per change, short-lived
                         fix/y ●─●
```

| Branch | Purpose | Who writes there |
|---|---|---|
| `main` | What runs in the cluster. Always green. | Nobody directly: only merged pull requests |
| `feature/<topic>` | New functionality (`feature/helm-chart`) | You, then PR |
| `fix/<topic>` | Bug fix (`fix/geoapify-numeric-name`) | You, then PR |
| `deploy/<tag>` | Only bumps `backend.image.tag` in the chart | You, then PR |

Rules on `main` (GitHub → Settings → Rules → Rulesets):
- pull request required before merging;
- status checks must pass: `Pylint + tests`, `Helm chart lint`, `Docker build + smoke test + scan`;
- force pushes and deletion blocked.

## Life of a change

1. `git switch -c feature/my-change` → commit → `git push -u origin feature/my-change`
2. **CI** (`.github/workflows/ci.yml`) runs on that push:
   pylint (`backend/.pylintrc`, fails below 9.5/10) → pytest → `helm lint` + `helm template`
   → Docker build → smoke test (`/health`) → Trivy scan. Nothing is published.
3. Open a pull request into `main`; merge when CI is green (squash merge = one commit per change).
4. **CD** (`.github/workflows/cd.yml`) runs on the merge:
   - image `yuraodegov/tropa-backend:sha-<commit>` + `:latest` → Docker Hub;
   - chart `oci://registry-1.docker.io/yuraodegov/tropa:<version>` → Docker Hub,
     only when `version` in `helm/tropa/Chart.yaml` is new.
5. **Release notes** (job `release-notes` in CD): from the PR description (template
   `.github/pull_request_template.md`, Russian + English) plus automatic attributes
   (version, date, PR, author, commits, image tag, chart, number of tests) the workflow builds
   `Tropa_release_notes_v<version>_ru.pdf` / `_en.pdf` and Markdown. They are an **artifact**
   of the CD run and a **GitHub Release** `v<version>` with the PDFs attached.
   Version: `new` items → minor, otherwise patch; PR label `major` → major.
6. **Deploy** = a small PR `deploy/sha-<commit>` that changes `backend.image.tag` in
   `helm/tropa/values.yaml`. After the merge **ArgoCD** sees the new commit on `main` and
   rolls the pods (`maxUnavailable: 0`: no downtime). Rollback = revert that PR.

Why the image tag is changed by hand and not by CD: git stays the only source of truth,
every deploy is a reviewed commit, and a rollback is one revert.

## Versions

| What | Where | When to change |
|---|---|---|
| Image tag | `values.yaml` → `backend.image.tag` | every deploy (`sha-<commit>` from the CD summary) |
| Chart version | `Chart.yaml` → `version` | every change in `helm/tropa/` (semver: 0.1.0 → 0.1.1 fix, 0.2.0 new option) |
| Default app version | `Chart.yaml` → `appVersion` | together with the image tag when publishing a chart |

## GitOps with ArgoCD

`argocd/application.yaml` points ArgoCD at `helm/tropa` on `main`:
- `automated` sync: a merged change appears in the cluster within ~3 minutes;
- `selfHeal`: a manual `kubectl edit` is reverted to what git says;
- `prune`: a resource deleted from the chart is deleted from the cluster.

The only object not in git is the Secret with API keys (`tropa-secrets`), created once by hand:
`kubectl create secret generic tropa-secrets -n tropa --from-env-file=backend/.env`
