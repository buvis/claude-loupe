# Plan for master

Scope: the follow-up of 2026-12-22 about the turn-end autofix and formatter in a project that is not formatted.

- [ ] Run PRD 00002 gate-fix-and-format-on-project-config
   PRD: `docs/dev/project-management/prds/backlog/00002-gate-fix-and-format-on-project-config-v1.md` (scope: repo).
   Rule in the PRD: a fixer or a formatter runs on a file only when the project has a config for that tool. A Claude session chose this rule on 2026-12-22, not the owner. The two other approaches are in `intake/processed/00002-gate-fix-and-format-on-project-config/discovery.md`. Change the PRD before the run if another rule is better.
   No review of the discovery document was done (`/review-discovery-doc` was skipped on purpose).
   `hooks/tests/test_rulepack.py` had an uncommitted change on 2026-12-22 that is not part of this work. Commit or drop it before a loop runs here.
