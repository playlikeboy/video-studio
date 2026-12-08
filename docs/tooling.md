# Tooling and integrations

Video Studio is an orchestration skill, not a monolithic editor. It routes each task to the smallest installed tool that can do the job. This review snapshot was checked on **2026-11-03**; upstream versions, availability and terms can change.

## Core

- **FFmpeg / FFprobe** — media inspection, cut/trim/mux/filter/encode. No Python or Node media package is required by the core project.
- **Python standard library** — diagnostics, JSON asset validation and lightweight project checks.

## Recommended optional adapters

| Tool | Best use | Upstream license / policy | Integration guidance |
|---|---|---|---|
| [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | Structured FFmpeg editing operations, machine-readable contracts and MCP tools | MIT | Prefer its typed tools when installed instead of duplicating them with shell strings. Its upstream README documents `npx ffmpeg-skill`, `doctor` and `contract --json`. |
| [Kinocut](https://github.com/KyaniteLabs/kinocut) | Guardrailed local video-editing MCP/CLI, typed FFmpeg operations, Video Receipts and quality gates | Apache-2.0 | Optional full-workflow alternative. Published v1.16.5 exposes a curated 20-tool default MCP surface and a 205-tool full catalog. Requires Python 3.11+ and FFmpeg; use the pinned manual setup below. It is not a core or installer dependency. |
| [FableCut](https://github.com/ronak-create/FableCut) | Interactive browser NLE with a JSON timeline, MCP/REST control, live preview and agent export | MIT | Optional local timeline editor. Node 18+ and Chromium are required; FFmpeg is optional but recommended. Use for human-in-the-loop timeline work, not as a mandatory media dependency. |
| [OpenChatCut](https://github.com/0xsline/OpenChatCut) | Standalone multitrack editor with an agent workspace, local MCP and reusable Agent Skills | AGPL-3.0-or-later application; adapted bundled skills GPL-3.0-only; Remotion and other assets have separate terms | Manual standalone application only. Requires Node 24.x and npm for source setup. It is not an adapter or installer dependency; see [the separate evaluation guide](openchatcut.md). |
| [WeftCut](https://github.com/WeftCut/WeftCut) | Cross-platform desktop NLE with a localhost MCP surface, live timeline edits, checkpoints and review diffs | MIT app source; v0.5.6 packages dynamically linked LGPL-2.1-or-later FFmpeg decode libraries from an LGPL-only build plus a separate GPL v3 CLI sidecar | Manual desktop alternative. Download a platform release and connect through Settings → Agent; inspect the exact bundled runtime notices before redistribution. |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | Agent-authored HTML/CSS/GSAP compositions and deterministic video rendering | Apache-2.0 | Primary motion-graphics route. For Claude Code, install the official plugin with `claude plugin marketplace add heygen-com/hyperframes` and `claude plugin install hyperframes@hyperframes`; standalone agents can use `npx skills add heygen-com/hyperframes`. The installer applies the selected user/project scope to the marketplace and plugin, running project-scoped setup from the chosen project directory. Preview an existing project with `npx hyperframes preview`. |
| [Remotion](https://github.com/remotion-dev/remotion) | React-authored video compositions | Source-available Remotion License; usage-dependent | Keep optional. The free license covers individuals, teams/companies of up to three people, eligible non-profits and evaluation; it permits commercial use and automation. The separate Automators pricing applies to Company License users, not eligible Free License users. Larger organizations should review the Creators/Automators options and current terms before use. |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Local speech-to-text | MIT | Optional model-backed dependency. Install only when transcription is needed; model weights are downloaded separately. |
| [WhisperX](https://github.com/m-bain/whisperX) | Word-level alignment and speaker diarization | BSD-2-Clause | Use only when word timing or diarization materially improves the edit. PyTorch, pyannote and model weights have their own runtime and license terms. |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Shot/scene boundary detection | BSD-3-Clause | Optional analysis dependency; do not run it when simple sampling is sufficient. |
| [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) | Timeline interchange between editorial tools | Apache-2.0 | Optional interchange layer. OTIO stores editorial structure and media references, not the media files themselves; some adapters are separately packaged. |
| [earshot](https://github.com/Leonxlnx/earshot) | CPU-only sound effects rendered from words: UI, foley, whooshes, hits, ambience beds | MIT; rendered sounds free for any use (learned from CC0/public-domain recordings) | Optional. The bundled `sound_design.py` uses it for `earshot` cues. Install from GitHub (`pip install "earshot @ git+https://github.com/Leonxlnx/earshot"`) or through the installer, which pins v1.0.0. The `listen` extra (about 1.1 GB of models) is not needed for rendering. |
| [Openverse](https://github.com/WordPress/openverse) | Search for openly licensed music and recorded effects, with licence and attribution metadata | MIT code; every item keeps its own licence | Used by `sound_design.py search` and `openverse` cues, only with `--allow-network`. Defaults to CC0/PDM. CC BY is opt-in and writes attribution to the credits file. |
| [Clipwing real-sfx](https://github.com/Clipwing/skills/tree/main/skills/real-sfx) | Real recorded SFX from the user's own library, placed on exact frames, keeping music and voice | MIT scripts and CC0 uisfx per its README (no repository LICENSE file) | Optional external Claude skill. Use it when the user has a sorted SFX library. Video Studio's sound-design tool follows its cue-list approach without copying its code. |
| [Auto-Editor](https://github.com/WyattBlue/auto-editor) | Automated silence- or motion-based rough cuts | Unlicense for repository source | Optional rough-cut tool. The upstream project notes that some application assets have separate proprietary terms; do not assume every asset is covered by the source license. |

## Routing rules

- Use FFmpeg or `ffmpeg-skill` for direct media operations. Do not rebuild a tool that already exists and is available.
- Use FableCut when the user wants a visible, interactive browser timeline that an agent can edit through MCP and a person can review live. Keep the server local, preserve its revision checks and verify its export with FFprobe.
- Evaluate OpenChatCut only when the user wants a separate full multitrack editor. Treat it as an external application with its own AGPL/GPL and Remotion boundaries; keep edit-session approval in manual mode and do not add its dependencies to Video Studio.
- Use HyperFrames for HTML-native motion, animated titles, UI demos, diagrams and reusable graphic scenes. Use Remotion only when a React authoring model is a genuine advantage.
- Prefer faster-whisper for straightforward local transcription; add WhisperX only when word alignment or diarization is required.
- Use PySceneDetect for meaningful shot-boundary work, not as a mandatory first step.
- Use OpenTimelineIO when an external editorial application needs timeline interchange.
- Use Auto-Editor for a proposed rough cut, then review the resulting edit decisions before delivery.
- Use the bundled `sound_design.py` for sound effects, music beds, ducking and loudness. Use earshot for effects rendered from words. Use Openverse for licensed music or real recordings. Use Clipwing real-sfx when the user's own SFX library should supply the sounds.
- Use the bundled `media_sourcing.py` to search and download verified assets safely (`--allow-network` required). Keep it in `--mode editorial` (Mixkit, Openverse, Wikimedia Commons, Public-Domain Internet Archive, optional Pexels/Pixabay keys) for client/corporate work; pass `--mode creator` (and use `creator-meme-audio` + [agent-browser](https://agent-browser.dev/) for SPA quote lookup) only when meme soundboards (MyInstants, QuickSounds), meme templates (`memes.co.in`), movie/TV quotes (`playphrase.me`, `memesrc.com`, user-guided `getyarn.io`), or reaction/cutaway overlays (`video_ops.py overlay`) are explicitly requested. Never bypass anti-bot/Cloudflare challenges.

Do not install optional tools or download model weights without user approval. Keep the core workflow useful offline and do not send source media to a cloud provider by default.

## Optional guardrailed editor alternative — Kinocut

[Kinocut](https://github.com/KyaniteLabs/kinocut) is a local-first editing MCP server, Python client and `kino` CLI. Its published **v1.16.5** release (2026-10-27) provides typed FFmpeg operations, preflight validation, Video Receipt provenance and quality/release checkpoints. It offers 20 MCP tools by default and an opt-in 205-tool catalog. The tagged package declares **Apache-2.0** and **Python 3.11+**; FFmpeg is required. See the [v1.16.5 release](https://github.com/KyaniteLabs/kinocut/releases/tag/v1.16.5) and [tagged package metadata](https://github.com/KyaniteLabs/kinocut/blob/v1.16.5/pyproject.toml).

Install it separately and pin the version so the agent tool surface does not change unexpectedly:

```bash
uvx --from kinocut==1.16.5 kino doctor
claude mcp add --scope user kinocut -- uvx --from kinocut==1.16.5 kino
```

For a project-only MCP registration, replace `--scope user` with `--scope project` and run the command from the project root. Kinocut has its own core Python dependencies and optional extras (some can be very large); do not install the `ai`, `stems`, `upscale` or other extras unless the task requires them. Its editing and analysis surface overlaps with `ffmpeg-skill`, so choose one primary typed FFmpeg layer per workflow where possible. It is deliberately not in Video Studio's interactive installer until an adapter compatibility suite and dependency-budget checks exist. No Kinocut source, binaries or models are vendored here.

## Manual desktop editor alternative — WeftCut

[WeftCut](https://github.com/WeftCut/WeftCut) is a full cross-platform desktop nonlinear editor whose local MCP surface lets an external agent edit the same timeline a person is watching. Its v0.5.6 release was published 2026-10-31 and consolidates Motif preview frame reads through one preview-scale reader (ADR 0154). Upstream commits continued on 2026-11-03. The project remains under active development ahead of v1.0, so expect some UI and tool-contract changes.

Choose WeftCut when the user wants a native desktop timeline, keyframes, effects, captions, audio mixing, live agent edits, checkpoints and a reviewable before/after timeline diff. Prefer FableCut for a browser-based timeline, or ffmpeg-skill for headless structured media operations.

### Manual setup

1. Download the appropriate artifact from the [v0.5.6 release](https://github.com/WeftCut/WeftCut/releases/tag/v0.5.6): Windows x64 installer, Linux x86_64 AppImage or Debian package, or Apple Silicon macOS DMG (macOS 13+).
2. Inspect the release notes, asset provenance and checksums where published before running downloaded binaries. Keep the installer and project media in locations you control.
3. Launch WeftCut and open Settings → Agent. Copy the connection prompt/configuration generated by the application and add it to the MCP client you intend to use. Do not guess a server port or replace an existing client configuration wholesale.
4. Ask the agent to inspect the open project and propose a small edit. Use a checkpoint before a substantial batch, then review its activity and timeline diff. Approve or revert the changes yourself.
5. Export a preview first. Validate the resulting file with ffprobe and inspect the actual audio/video before delivery.

The packaged releases are the simplest route. A source build uses Node.js 24+ and the upstream toolchain; follow the upstream repository rather than assuming Video Studio's installer can provision it.

macOS note: v0.5.6 is ad-hoc signed and not notarized. Follow the release-specific first-launch steps in the [WeftCut guide](weftcut.md); the upstream `xattr` workaround should only be considered for the verified official app bundle if macOS reports it as damaged.

### Privacy and boundaries

Editing runs locally and WeftCut does not bundle AI model weights. Your connected agent still follows its own provider/data policy. Optional cloud speech or vision providers may receive the audio or frames you ask them to analyze; select local engines when you need those observations to remain local. Keep the MCP endpoint local and do not expose it to a network you do not trust.

### Licensing

The WeftCut application source is MIT. The v0.5.6 upstream licensing guide documents a dynamically linked LGPL-2.1-or-later shared-library lane built without FFmpeg GPL/nonfree components for in-process decode and a separate GPL-3.0 CLI sidecar for encoding/transcoding. It describes license texts, build manifests, binary provenance and corresponding-source pointers in the packaged release. Review the exact asset's notices and source offer before redistribution; the packaged application is not MIT-only. Other packaged components retain their own terms. This is a manual external application, not a Video Studio dependency; no WeftCut code or binaries are vendored here.

## Manual standalone editor alternative — OpenChatCut

[OpenChatCut](https://github.com/0xsline/OpenChatCut) combines a local multitrack editor, agent workspace, MCP and Agent Skills. The latest inspected release is [v0.2.17](https://github.com/0xsline/OpenChatCut/releases/tag/v0.2.17) (2026-10-15); inspected main commits extended through 2026-10-21. It remains under active development, so prefer a tagged release and re-check its tool contract before relying on it.

Choose it when the user wants a complete visual editor shared by a person and an agent. It is not a Video Studio adapter: source setup requires Node.js 24.x and npm, and the upstream application has a substantially larger dependency/runtime footprint than this repository. Its local Streamable HTTP MCP endpoint is `http://localhost:5199/api/external-mcp/mcp`; keep it on loopback. The separate [evaluation guide](openchatcut.md) documents source setup, manual edit-session approval, local-media allowlists, unsigned macOS release cautions and license boundaries.

The application is AGPL-3.0-or-later. Its attribution notice identifies adapted bundled Agent Skills under GPL-3.0-only; Remotion and third-party assets retain separate terms. No OpenChatCut code, skills, assets, binaries or models are vendored here, and it is not included in the installer.

## Complementary analysis candidate

[media-analysis-skill](https://github.com/kajisho5/media-analysis-skill) is a separate MIT-licensed companion that measures local media facts (streams, duration, silence, loudness, integrity and scene cuts) and emits a versioned Observation JSON contract with content-addressed caching and execution budgets. Its latest checked release is [v0.1.7](https://github.com/kajisho5/media-analysis-skill/releases/tag/v0.1.7), published 2026-10-31. It does not edit or render media. There is intentional overlap with ffmpeg-skill's probe, silence, loudness and scene tools, so keep it experimental and do not install it by default until a Video Studio adapter and synthetic-media compatibility tests exist.

## Experimental editor candidate (not installed)

[MakeMyClip Editor](https://github.com/MakeMyClip/editor) is a promising local-first CLI/browser/MCP editor with a Claude Code skill and 19 deterministic editing tools. Its latest published release at this review was [v0.3.1](https://github.com/MakeMyClip/editor/releases/tag/v0.3.1), dated **2026-10-29**. The project is still pre-1.0 and declares **Node.js 24+**.

The editor source is MIT-licensed, but the published package declares ffmpeg-static as a dependency. The upstream README says its bundled FFmpeg binary is GPL because it includes codecs such as libx264/libx265. It documents a custom FFmpeg override, but that alone does not establish that installing the npm package avoids fetching the bundled binary or removes its licensing obligations. Review the exact package contents and FFmpeg build before distribution.

It overlaps substantially with ffmpeg-skill and FableCut, so it is documented as an evaluation candidate only—not an installer option or a default integration. Pin a release if testing it because the upstream tool schemas may change before 1.0. No MakeMyClip source or binary is vendored here.

## Upstream release snapshot — 2026-11-03

- [WeftCut v0.5.6](https://github.com/WeftCut/WeftCut/releases/tag/v0.5.6) was released on 2026-10-31 under MIT for the application source. The release keeps its dynamically linked LGPL-2.1-or-later decode libraries (built without GPL/nonfree components) and GPL-3.0 encode/transcode sidecar in separate lanes; upstream commits continued on 2026-11-03.
- [`ffmpeg-skill` v3.1.1](https://github.com/kajisho5/ffmpeg-skill/releases/tag/v3.1.1) was released on 2026-10-31 under MIT. This release includes the new static landing page and an improvement to filler-word prompting in local transcription.
- [HyperFrames v0.9.8](https://github.com/heygen-com/hyperframes/releases/tag/v0.9.8) was released on 2026-11-03 under Apache-2.0. It adds a screenshot-capture fallback when BeginFrame capture fails and allows screenshot capture to be requested directly.
- [FableCut v1.18.0](https://github.com/ronak-create/FableCut/releases/tag/v1.18.0) was released on 2026-10-27 under MIT. Recent capabilities include beat-grid analysis, beat-aligned edits, subject-follow reframing and highlight assembly.

These are review-time references, not pinned dependencies. Check upstream release notes and package contents again before installing or upgrading.

## Adapter contract

An adapter declares a stable identifier and version, required executable/package, capabilities, supported formats, upstream source and license, availability check, dry-run/preview support, failure behavior, and whether each operation copies streams or re-encodes.

Discover tools at runtime. Report missing optional capabilities without breaking core editing. Test a new adapter on synthetic media before using it on a user's footage.
