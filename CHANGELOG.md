# Changelog

## Unreleased
- Add `skills/video-studio/scripts/video_ops.py` and end-to-end FFmpeg test suite (`tests/test_video_ops.py`) providing stdlib+FFmpeg `probe`, `trim` (stream-copy and `--accurate`), `reframe` (`crop`, `blur-fill`, `pad`), preset-styled `caption` burn-in, `proxy` generation, `contact-sheet`, and `-14 LUFS`/decode `qc` gates.
- Add rendered before/after pipeline showcase video (`docs/media/showcase-demo.mp4`), derived 9:16 `blur-fill` export (`docs/media/reel-creator-bold.mp4`), poster, and `video_ops.py` contact sheet (`docs/media/contact-sheet.png`), mixed at -14 LUFS with `earshot` + `sound_design.py`.
- Redesign GitHub Pages (`docs/index.html`) as an editorial screening room & interactive preset studio with live showcase playback, interactive design-token previewer for all 7 presets, and `npx skills add` + `install.py` builders.
- Improve `SKILL.md` activation triggers (`Use when...`) and add `npx skills add playlikeboy/video-studio` quick-install instructions (resolving #6).
- Add sound design (#9). The bundled `skills/video-studio/scripts/sound_design.py` uses only the standard library and FFmpeg. It places earshot-rendered, Openverse or local sound effects on exact frames and samples, with optional peak alignment. It drafts cues from hard cuts, sidechain-ducks a music bed under the original audio or a voice stem, normalises to -14 LUFS with an oversampled true-peak ceiling, and muxes without re-encoding video. It writes a report, a credits file and an optional SFX stem.
- Openverse access is opt-in (`--allow-network`) and defaults to CC0/PDM. CC BY is opt-in and recorded with attribution. Every result is re-checked locally by licence. Downloads are HTTPS-only and size-limited.
- Add `earshot` (pinned v1.0.0 GitHub commit; not the PyPI name) as an optional installer tool and doctor check.
- Add the `references/sound-design.md` Skill guide, an example cue list, validation of `examples/sound-design/*.json`, and licensing notes for earshot, Openverse and Clipwing real-sfx.
- Add sound-design tests: cue validation, frame/sample snapping, the filter graph, the loudnorm/scene parsers, mocked Openverse calls (no network), and FFmpeg synthetic-media integration tests. CI now installs FFmpeg so they run; earshot tests skip when earshot is absent.
- Refresh the WeftCut v0.5.6 manual-editor evaluation (2026-10-31), clarify the upstream LGPL-2.1-or-later decode / GPL-3.0 sidecar packaging model, and update verified macOS first-launch guidance; keep it out of the installer.
- Evaluate OpenChatCut v0.2.17 as a standalone local multitrack editor; document its local MCP/manual approval workflow and AGPL/GPL/Remotion boundaries without adding it to the installer.
- Pin CI, CodeQL, maintenance and Pages jobs to `ubuntu-26.04` after GitHub announced the phased `ubuntu-latest` migration.
- Pin all GitHub Actions to official immutable commit SHAs and add regression coverage; weekly Dependabot keeps the references current.
- Correct the upstream HyperFrames release snapshot to v0.9.8 (2026-11-03).
- Document Kinocut v1.16.5 as a pinned, manual Apache-2.0 guardrailed MCP alternative; keep it out of the core installer due to its Python 3.11+ runtime, separate dependencies and overlapping FFmpeg surface.
- Validate the Pages site title, description, main landmark, single H1, unique IDs and internal fragment links in the normal asset-validation CI job.
- Fix FableCut MCP registration to honor the selected user or project scope, with regression coverage for both commands and manual fallback guidance.
- Document MakeMyClip Editor as an experimental local-first candidate, including its Node 24+ requirement, pre-1.0 status and bundled GPL FFmpeg binary caveat.
- Harden Skill installation against symlinked destination ancestors and symlinks inside existing installs.
- Report optional integration installation failures with a non-zero exit status instead of silently claiming success.
- Fix HyperFrames installation to use the official Claude Code plugin marketplace flow, honor the selected project directory/scope, and refresh the upstream release snapshot to v0.9.8.
- Use Claude Code's idempotent marketplace registration instead of assuming scope metadata in CLI JSON output.
- Clarify Remotion Free License versus Company License / Automators eligibility and add Windows PowerShell install commands.
- Document media-analysis-skill v0.1.7 as an experimental MIT companion rather than an untested default dependency.
- Add a cross-platform interactive installer with individual opt-in prompts for optional editing and analysis tools.
- Add an integrations picker, copyable commands and OS-specific FFmpeg setup guidance to the Pages site.
- Expand installation docs with safe non-interactive setup, isolated Python environments and third-party licensing boundaries.
- Add scheduled and pull-request CodeQL static analysis for Python and GitHub Actions.
- Make the copied Claude Skill self-contained by moving operational guidance to bundled references and clarifying optional repository-level companion assets.
- Add a regression test that prevents repository-relative paths from breaking downstream Skill installations.
- Refresh the upstream integration snapshot to ffmpeg-skill v3.1.1, HyperFrames v0.9.8 and FableCut v1.18.0, with verified release notes and license boundaries.
- Document FableCut's latest beat-grid, subject-follow reframe and highlight capabilities.
- Keep the hourly repository integrity workflow aligned with CI by running unit tests and Python compilation.

## 0.1.0
- Add optional FableCut local MCP timeline-editor guidance, including loopback, media-import and model-download safety boundaries.
- Add a regression test that verifies every reference guide linked by the Claude Skill exists.
- Add the Claude Code `SKILL.md` entry point and validate its frontmatter.
- Add structural validation for presets and project manifests, with regression tests for unsafe paths and unknown source references.
- Add Python-version CI, GitHub Pages deployment and weekly GitHub Actions dependency updates.
- Complete the MIT license text and document current third-party integration license boundaries.
- Add the initial Video Studio Claude Skill architecture.
- Document editing, renderer, audio, caption and quality-control workflows.
- Add seven starter design-system presets and four creator-oriented template specifications.
- Add the GitHub Pages documentation site and project governance.
