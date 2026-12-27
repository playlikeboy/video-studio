# Contributing

Thanks for helping make Video Studio better.

Good contributions include tested editing adapters, reusable presets/templates, measurable performance improvements, caption/audio workflows, docs/examples and compatibility fixes.

## Local setup

1. Install Python 3.10+ and FFmpeg/FFprobe.
2. Clone the repository.
3. Run:

```bash
python3 scripts/validate_assets.py
python3 -m unittest discover -s tests -v
python3 scripts/quickstart.py
```

The unit tests do not download models. Synthetic-media tests skip only when FFmpeg is missing. `quickstart.py` writes to `exports/quickstart/`, which is gitignored.

## Before opening a PR

1. Search existing issues and PRs.
2. Keep the change focused.
3. Document tool requirements and license.
4. Do not add large media, model files, secrets or private assets.
5. Run `python3 scripts/validate_assets.py` and `python3 -m unittest discover -s tests -v`.
6. Include before/after examples for visual changes where possible.
7. Update `CHANGELOG.md` under Unreleased.

PRs should explain intent, behavior, tradeoffs and verification. Maintainers review security, quality, CI and licensing before merge. No PR is merged merely because it was opened.

## Good first issues

- Add a regression test for a documented `video_ops.py` flag that currently has no coverage.
- Extend `scripts/doctor.py` to report whether `video_ops.py silence` can run (FFmpeg + audio).
- Add a short expected-output section to one production template in `templates/`.
- Improve Windows notes in `docs/installation.md` with a verified PowerShell transcript.
- Add a safe relative-path example for `render-project` in `docs/project-format.md`.

## Skill changes

The installable bundle is `skills/video-studio/`. Keep helper scripts stdlib-only. Do not add repository-relative paths that break after the Skill is copied into `.claude/skills/video-studio/`.
