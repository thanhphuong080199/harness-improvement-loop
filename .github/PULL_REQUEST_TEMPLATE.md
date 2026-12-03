## Summary

<!-- Briefly describe what this PR changes and why. -->

Closes #

## Type of Change

- [ ] Bug fix (non-breaking change that fixes an issue)
- [ ] Feature / enhancement (non-breaking change that adds functionality)
- [ ] Refactor / tests (no functional behavior change)
- [ ] Documentation / community files

## Affected Areas

- [ ] Core CLI / Python library (`bin/hil`, `src/harness_loop/`)
- [ ] Skills / references (`skills/`)
- [ ] Hooks / plugin manifests (`hooks/`, `.claude-plugin/`)
- [ ] Docs / tests (`docs/`, `tests/`, `README.md`)

## Verification

<!-- Include exact commands run and key results. -->

- [ ] Unit tests pass (`python3 -m unittest discover -s tests -v`)
- [ ] No unintended startup context overhead regression (`./bin/hil measure --target .`)
- [ ] Zero external runtime dependencies preserved (Python 3.9+ stdlib only)
- [ ] Added or updated tests and documentation for behavioral changes
- [ ] Confirmed no secrets, local machine paths, or `.harness-loop/` runtime files are committed
