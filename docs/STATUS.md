# Status

Updated 16 Dec 2026. Status values are defined in [`PLAN.md`](PLAN.md), Section 0.2. `VERIFIED` means the checks were run and their raw output is under `docs/evidence/<milestone>/`.

Every result so far is on the simulator: no real cluster, no real model, no real GitHub repository and no real Argo CD have been used.

| Milestone | Status | Note |
|---|---|---|
| M0 Baseline and guardrails | `IMPLEMENTED_UNVERIFIED` | All three completion checks pass (see below). Not marked `VERIFIED` because prettier, a listed M0 task, is not enforced pending D-123. |
| M1 First real repair | `NOT_STARTED` | Blocked on the owner: confirm the caps in D-117 before the API key is used, and complete PLAN Section 3. |
| M2 to M14 | `NOT_STARTED` | |

## M0 in detail

| Item | Result | Evidence |
|---|---|---|
| Regression baseline before any change: 143 backend tests, typecheck, build, browser smoke test | Passed | `evidence/M0/baseline-*.txt` |
| `scripts/tasks.py`: bootstrap, test, lint, typecheck, sim, e2e, evidence, lab-up, lab-down | Implemented; `lab-up` delegates to the PowerShell script and was not run | `evidence/M0/final-*.txt` |
| `tasks.py reset` and `smoke` | Stubs that refuse: they are M1 work | |
| ruff: 75 findings at the start, 0 now | Passed | `evidence/M0/final-lint.txt` |
| mypy non-strict on `backend/app`: 24 at the start, 0 now (strict: 36 at the start, not required yet) | Passed | `evidence/M0/final-typecheck.txt` |
| eslint: 9 findings at the start, 0 now | Passed | `evidence/M0/final-lint.txt` |
| Pre-commit: gitleaks, ruff, mypy and tsc, eslint | Passed on all files | |
| Pre-commit: prettier | **Not enforced**: manual stage only, 54 existing files would change (D-123) | |
| A commit containing a fake key is blocked | Passed | `evidence/M0/dod-fake-key-blocked.txt` |
| The context guard refuses a wrong kube context | Passed (exit 2 is the refusal) | `evidence/M0/dod-context-guard-refuses-fake-context.txt` |
| `bootstrap --no-lab` and `test` on Windows | Passed locally | `evidence/M0/final-bootstrap.txt`, `final-backend-tests.txt` |
| `bootstrap --no-lab`, `lint`, `typecheck`, `test` and the dashboard build on Linux and Windows in CI | Passed on the second run. The first Linux run failed: ruff's `EXE001` (shebang without the executable bit) is only checked on POSIX; fixed by marking the five scripts executable in git | `evidence/M0/ci-matrix.txt` |
| Full regression after all changes: 143 backend tests, browser smoke test | Passed | `evidence/M0/final-backend-tests.txt`, `final-smoke.txt` |
| README sections 1 to 10 archived | Done | `docs/archive/research-plan-v1.md` |
| `LICENSE` | Not added, by ruling (D-122) | |

## Open items for the owner

1. Approve or change D-123 (prettier), D-124 (21 per-line lint suppressions) and D-125 (single CI matrix job).
2. Merge the plan pull request (#6) and then the M0 pull request.
3. Confirm the spend caps in D-117 before M1.
4. Get every contributor's agreement on a licence.

## Risks

- `eslint` 9.39.5 is reported by npm as no longer supported. `eslint-config-next` 16.5.2 installed it; ESLint 10 was not tried.
- `mypy`, `pre-commit` and `pytest` are not version-pinned, so CI can change behaviour when they release.
- Four of the lint suppressions are in the dashboard's polling code and should disappear in M9.
- `bootstrap` creates `.env` from the template when it is missing. It is git-ignored and holds no credentials.
