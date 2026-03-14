# Hyperdown Release Process
## Versioning policy
- Hyperdown uses SemVer (`MAJOR.MINOR.PATCH`).
- Increment rules:
  - MAJOR: incompatible contract/CLI/runtime behavior change.
  - MINOR: backwards-compatible features.
  - PATCH: backwards-compatible fixes/docs/test-only changes.

## Changelog policy
- Keep `CHANGELOG.md` in-repo and updated in every release PR.
- Add entries under:
  - Added
  - Changed
  - Fixed
  - Security (when applicable)
- Use Conventional Commit subjects to keep changelog generation predictable.

## Release checklist
1. Confirm branch is clean and based on latest mainline.
2. Run quality gates:
   - `task check`
   - `task test:coverage`
3. Validate docs/examples:
   - `task docs:check`
4. Bump version in:
   - `pyproject.toml`
   - `src/hyperdown/__init__.py`
5. Update `CHANGELOG.md` with release date and notes.
6. Open release PR with:
   - version bump
   - changelog updates
   - notable migration notes (if any)
7. After merge, create Git tag:
   - `vX.Y.Z`
8. Create GitHub release from the tag and paste curated changelog notes.

## Baseline PR checks for release readiness
- Lint/typecheck clean.
- Unit/integration/e2e tests green.
- Coverage thresholds pass (overall and per-module checks).
- Docs validation script passes.
