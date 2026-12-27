<div align="center">

# 🎬 Video Studio

### The AI-native video editing toolkit for Claude Code and agentic workflows.

**Edit anything. Ship faster. Make it look intentional.**

[![Stars](https://img.shields.io/github/stars/playlikeboy/video-studio?style=for-the-badge&logo=github)](https://github.com/playlikeboy/video-studio/stargazers)
[![CI](https://img.shields.io/github/actions/workflow/status/playlikeboy/video-studio/ci.yml?branch=main&label=CI&logo=githubactions&style=for-the-badge)](https://github.com/playlikeboy/video-studio/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/github/actions/workflow/status/playlikeboy/video-studio/pages.yml?branch=main&label=Docs&logo=githubpages&style=for-the-badge)](https://github.com/playlikeboy/video-studio/actions/workflows/pages.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/playlikeboy/video-studio/codeql.yml?branch=main&label=CodeQL&logo=github&style=for-the-badge)](https://github.com/playlikeboy/video-studio/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=for-the-badge)](CONTRIBUTING.md)
[![Claude Code](https://img.shields.io/badge/Claude-Code-orange?style=for-the-badge)](https://docs.anthropic.com/en/docs/claude-code)
[![Visitors](https://visitor-badge.laobi.icu/badge?page_id=playlikeboy.video-studio)](https://github.com/playlikeboy/video-studio)

[Documentation](https://playlikeboy.github.io/video-studio/) · [Quick start](#quick-start) · [Presets](presets/README.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md)

</div>

---

Video Studio gives Claude reusable editing tools, production workflows, design systems and motion templates. Instead of inventing a new FFmpeg command or animation from scratch for every request, Claude selects a tested operation, applies a preset, previews the result and validates the export.

> **The editing tools do the editing. Claude directs the edit.**

## Preview

Generated locally using Video Studio's bundled scripts (`video_ops.py` + `sound_design.py` + `earshot` CPU SFX at `-14.2 LUFS`):

![Video Studio pipeline showcase](docs/media/showcase-demo.gif)

- [Watch 16:9 pipeline showcase (`showcase-demo.mp4`)](https://playlikeboy.github.io/video-studio/media/showcase-demo.mp4) · [Watch derived 9:16 `blur-fill` reel (`reel-creator-bold.mp4`)](https://playlikeboy.github.io/video-studio/media/reel-creator-bold.mp4)

![Video Studio 4x2 contact sheet generated via video_ops.py](docs/media/contact-sheet.png)

Verified upstream snapshot (2026-11-03): ffmpeg-skill v3.1.1, HyperFrames v0.9.8, FableCut v1.18.0 and WeftCut v0.5.6. WeftCut is a manual desktop alternative with separately licensed FFmpeg runtime lanes. OpenChatCut v0.2.17 remains a standalone AGPL-licensed editor, not a Video Studio dependency. See the [tooling notes](docs/tooling.md) for release capabilities and licensing boundaries.

## Features

- **Real editing operations:** trim, silence removal, scene split, speed change, join, crop, resize, caption burn-in, overlays, project-manifest render and QC.
- **Creator workflows:** talking-head edits, Shorts/Reels, podcasts, tutorials, product demos, explainers, event recaps and cinematic montages.
- **Motion graphics:** reusable HTML/CSS/GSAP compositions using [HyperFrames](https://github.com/heygen-com/hyperframes), with [Remotion](https://www.remotion.dev/) as an optional React renderer.
- **Interactive timeline editing:** optional [FableCut](https://github.com/ronak-create/FableCut) browser editor with MCP controls, live preview, version history and agent-driven exports.
- **Sound design:** sound effects placed on exact frames, rendered on the CPU by [earshot](https://github.com/Leonxlnx/earshot). Optional CC0/public-domain music and effects come from [Openverse](https://openverse.org/), with a credits file. Music ducks under the voice and the mix is normalised to -14 LUFS. See [Sound design](#sound-design).
- **Editing intelligence:** transcript-aligned cuts, silence/filler review, scene detection, beat-aware edits, captions and B-roll planning.
- **Design systems:** named typography, color, spacing, caption, transition and motion presets.
- **Quality checks:** probe media, verify duration/FPS/resolution, inspect sampled frames and validate audio.
- **Fast by default:** stream-copy where valid, proxy previews, cached analysis, bounded parallelism and hardware encoder detection.
- **Portable projects:** JSON edit decisions, asset manifests, captions and renderer-independent project metadata.

## Quick start

### Requirements

- Claude Code with Skills support
- FFmpeg and FFprobe
- Node.js 22+ for HyperFrames workflows
- Python 3.10+ for optional analysis helpers

### Install

One command, no clone required:

    npx skills add playlikeboy/video-studio

Then confirm FFmpeg is available (`ffmpeg -version` and `ffprobe -version`).

Or clone the repository to run the cross-platform interactive installer (which checks FFmpeg/FFprobe and asks before adding optional adapters):

    git clone https://github.com/playlikeboy/video-studio.git
    cd video-studio
    python3 scripts/install.py

Choose a personal or project-only Claude Code installation. The installer checks FFmpeg/FFprobe and separately prompts for optional tools such as ffmpeg-skill, HyperFrames, FableCut, Remotion, faster-whisper, WhisperX and PySceneDetect and earshot. Every optional prompt defaults to **No**. Skipping them keeps the original Skill-only setup. On Windows PowerShell, run `py -3 scripts/install.py` instead of `python3 scripts/install.py`.

Select integrations explicitly for automation:

    python3 scripts/install.py --with-tools ffmpeg-skill,hyperframes,pyscenedetect

Install only the core Skill non-interactively:

    python3 scripts/install.py --yes

The installer copies only skills/video-studio/, preserves unrelated files and does not modify the bundled Skill source. See the [interactive installation guide](docs/installation.md) for OS commands, tool requirements and licensing notes.

### Try it without footage

```bash
git clone https://github.com/playlikeboy/video-studio.git
cd video-studio
python3 scripts/quickstart.py
```

That generates a synthetic clip, removes silence, reframes to 9:16, burns captions, writes a contact sheet, runs QC and renders a `project.json` edit into `exports/quickstart/`. See [examples/quickstart.md](examples/quickstart.md).

Ask Claude:

- “Turn this recording into a 45-second vertical Reel. Remove bad takes, keep natural pauses, add captions and use the tech-editorial preset.”
- “Split this video into individual scenes and create a contact sheet.”
- “Cut this clip from 00:12 to 00:27 without re-encoding if possible.”
- “Create three visual directions for this product launch video.”
- “Make a 16:9 YouTube version and a 9:16 Shorts version from the same edit.”
- “Sound-design this reel: a whoosh on every cut, a soft thump when the title lands, a CC0 piano bed under the voice, -14 LUFS.”

Claude should inspect inputs, choose supported tools, preserve originals, create a project manifest, preview and verify the result.

## Editing stack

| Component | Role | Policy |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/) | Media processing, codecs, filters, muxing | Core |
| [ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | Structured editing tool operations | Optional adapter |
| [Kinocut](https://github.com/KyaniteLabs/kinocut) | Guardrailed local MCP/CLI with typed FFmpeg operations, Video Receipts and quality gates | Optional manual alternative; Apache-2.0; Python 3.11+ and FFmpeg; not installed by the core installer |
| [FableCut](https://github.com/ronak-create/FableCut) | Browser NLE with MCP/REST timeline editing and live preview | Optional local timeline editor; Node 18+ and Chromium |
| [OpenChatCut](https://github.com/0xsline/OpenChatCut) | Standalone multitrack agent-native editor with local MCP and Agent Skills | Manual standalone app only; AGPL-3.0-or-later application, adapted skills GPL-3.0-only, Node 24+; not installed or vendored |
| [WeftCut](https://github.com/WeftCut/WeftCut) | Desktop NLE with localhost MCP, live timeline edits, checkpoints and review diffs | Manual alternative; MIT app source; v0.5.6 packages LGPL-2.1-or-later shared decode libraries from an LGPL-only FFmpeg build plus a separate GPL-3.0 CLI sidecar; not installed by Video Studio |
| [MakeMyClip Editor](https://github.com/MakeMyClip/editor) | Local CLI/browser/MCP editor with a Claude Code skill | Experimental evaluation only; Node 24+; MIT source with a bundled GPL FFmpeg binary; not installed by this project |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | HTML/CSS/GSAP motion graphics | Primary motion renderer |
| [Remotion](https://www.remotion.dev/) | React-based compositions | Optional renderer; review its license |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Local speech transcription | Optional |
| [WhisperX](https://github.com/m-bain/whisperX) | Word alignment and diarization workflow | Optional |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Scene segmentation | Optional |
| [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) | Timeline interchange | Optional |
| [Auto-Editor](https://github.com/WyattBlue/auto-editor) | Automated silence/motion-based editing | Optional |
| [earshot](https://github.com/Leonxlnx/earshot) | CPU-only sound effects rendered from words | Optional; MIT; used by the bundled sound-design tool; install from GitHub, not PyPI |
| [Openverse](https://github.com/WordPress/openverse) | Openly licensed music and recorded effects with licence metadata | Optional network source; CC0/PDM by default, CC BY opt-in with attribution |
| [Clipwing real-sfx](https://github.com/Clipwing/skills/tree/main/skills/real-sfx) | Real recorded SFX from your own library on exact frames | Optional external skill; approach credited, nothing vendored |
| [media-analysis-skill](https://github.com/kajisho5/media-analysis-skill) | Deterministic local media observations with a cache-backed JSON contract | Experimental companion; MIT; not installed by this installer |

Integrations are adapters, not a pile of mandatory heavyweight dependencies. See [tool selection](docs/tooling.md) and [licensing notes](docs/licensing.md).

## Sound design

The Skill bundles [`sound_design.py`](skills/video-studio/scripts/sound_design.py). It uses only the Python standard library and FFmpeg. It takes a video and a JSON cue list, written by hand, drafted from hard cuts or taken from an edit's own timing. Then it:

- snaps each cue to an exact frame and audio sample (NTSC-safe), optionally aligning the sound's peak to the frame;
- renders effects with [earshot](https://github.com/Leonxlnx/earshot), or uses a local file or an [Openverse](https://openverse.org/) result;
- keeps the video's voice and music, and sidechain-ducks a music bed under it;
- normalises to -14 LUFS integrated with a true-peak ceiling, measured with FFmpeg `loudnorm`;
- muxes into a new file without re-encoding the picture, and writes a report, a credits file and an optional SFX stem.

```bash
S=skills/video-studio/scripts
python3 $S/sound_design.py detect-cuts edit.mp4 --sound "a short soft whoosh" -o cues.json
python3 $S/sound_design.py plan cues.json --video edit.mp4
python3 $S/sound_design.py render cues.json --video edit.mp4 -o exports/edit_sound.mp4 --stems
```

Openverse runs only with `--allow-network`. It accepts CC0 and public-domain items by default. CC BY needs `--licenses cc0,pdm,by` and is credited in `OUT.credits.md`. See the [sound-design guide](skills/video-studio/references/sound-design.md) and the [example cue list](examples/sound-design/cues.json). The approach credits [Clipwing real-sfx](https://github.com/Clipwing/skills/tree/main/skills/real-sfx). No third-party code or audio is vendored.

## Bundled editing CLI (`video_ops.py`)

`skills/video-studio/scripts/video_ops.py` provides deterministic, offline FFmpeg operations using only the Python standard library:

```bash
S=skills/video-studio/scripts
python3 $S/video_ops.py probe clip.mp4
python3 $S/video_ops.py trim clip.mp4 -o cut.mp4 --start 2.0 --duration 12.0 --accurate
python3 $S/video_ops.py silence cut.mp4 -o tight.mp4 --margin 0.12
python3 $S/video_ops.py scenes tight.mp4 --output-dir exports/scenes
python3 $S/video_ops.py speed tight.mp4 -o fast.mp4 --speed 1.25
python3 $S/video_ops.py reframe tight.mp4 -o reel.mp4 --aspect 9:16 --mode blur-fill --preset presets/creator-bold.json
python3 $S/video_ops.py caption reel.mp4 -o captioned.mp4 --subtitles subs.srt --preset presets/creator-bold.json
python3 $S/video_ops.py render-project exports/quickstart/project.json -o exports/quickstart/project-render.mp4 --workspace exports/quickstart --overwrite
python3 $S/video_ops.py contact-sheet captioned.mp4 -o sheet.png --cols 4 --rows 2
python3 $S/video_ops.py qc captioned.mp4 --target-lufs -14 --require-audio
```

`silence` without `-o` only reports ranges. `scenes` without `--output-dir` only reports cuts. `render-project` reads the first video track of a schema `1.0.0` manifest and writes a new file.

## How this compares

Video Studio is a local Skill plus deterministic helpers. It orchestrates FFmpeg and optional editors; it does not replace a full NLE or a hosted generator.

| Need | Video Studio | Typical alternative |
|---|---|---|
| Agent Skill for Claude Code / Codex | Bundled `SKILL.md`, presets, QC loop | HyperFrames plugin, Remotion skills, ffmpeg-skill |
| Cut, reframe, caption, QC on your machine | `video_ops.py`, stdlib + FFmpeg | Kinocut, ffmpeg-skill, hand-written FFmpeg |
| Remove dead air | Built-in `silence` using FFmpeg `silencedetect` | Auto-Editor |
| HTML/CSS motion graphics | Optional HyperFrames adapter | HyperFrames itself |
| React compositions | Optional Remotion adapter; review the license | Remotion |
| Timeline UI | Optional FableCut / documented desktop editors | WeftCut, OpenChatCut, FableCut |
| Frame-accurate SFX and -14 LUFS | Bundled `sound_design.py` | earshot plus a manual mix |

Use the specialist tool when that is the whole job. Use Video Studio when an agent needs one local workflow: inspect, edit, preview, verify, deliver.

## Performance principles

1. Prefer stream-copy for compatible cuts and remuxes. This can be extremely fast, but keyframe constraints mean cuts may not be frame-exact.
2. Generate low-resolution proxies for analysis and quick previews; keep source files untouched for final rendering.
3. Cache media probes, transcripts, scene boundaries, thumbnails, generated assets and unchanged render segments.
4. Analyze clips concurrently with bounded CPU/GPU/memory use; avoid oversubscribing the machine.
5. Detect supported hardware encoders (VideoToolbox, NVENC, QSV and AMF) before using them.
6. Render a preview before expensive final-quality output.
7. Re-render only changed compositions when the renderer and edit graph make that safe.
8. Inspect and validate the final output. Speed is not a reason to silently lower quality.

See the [performance guide](docs/performance.md).

## Design presets

| Preset | Visual language | Good for |
|---|---|---|
| `tech-editorial` | Dark canvas, bold type, code/UI visuals, kinetic captions | Tech explainers |
| `swiss-minimal` | Grid, whitespace, disciplined typography | Product/editorial |
| `cinematic` | Filmic contrast, restrained movement, atmospheric sound | Travel/story |
| `creator-bold` | Large captions, punch-ins, lively pacing | Reels/Shorts |
| `neo-brutalist` | Hard edges, graphic blocks, expressive type | Announcements |
| `luxury-editorial` | Elegant type, careful pacing, minimal transitions | Premium products |
| `retro-analog` | Grain, chromatic artifacts, analog texture | Music/culture |

See [presets](presets/README.md). These are starter design specifications, not claims of finished render templates.

## Editing workflow

```text
Request
  ↓
Inspect media + understand intent
  ↓
Transcript / scenes / audio / shot analysis (only what is needed)
  ↓
Edit decision list + selected design system
  ↓
Execute edits through installed tools
  ↓
Preview + contact sheet + audio checks
  ↓
Fix detected issues
  ↓
Final render + technical validation
  ↓
Deliver MP4 + captions + editable project manifest
```

The installable skill lives in `skills/video-studio/SKILL.md`.

## Repository layout

```text
skills/video-studio/     Main Claude Skill, task references, video_ops.py and sound_design.py
references/              Extended project-level reference material
presets/                 Versioned design systems
templates/               Production template specifications
examples/                Example project manifests and edit decisions
scripts/                 Setup, diagnostics and validation helpers
tests/                   Lightweight tests (no media/model downloads)
docs/                    User documentation and GitHub Pages site
.github/workflows/       CI, Pages deployment and scheduled checks
```

## Creator & Meme Media Sourcing (`media_sourcing.py`, opt-in)

Video Studio enforces a strict separation between **clean editorial/corporate projects** and **meme/creator YouTube & Reels workflows**:

- **Editorial / Client Mode (default):** `skills/video-studio/scripts/media_sourcing.py --mode editorial` permits only royalty-free / CC0 / public-domain sources ([Mixkit](https://mixkit.co/), [Openverse](https://github.com/WordPress/openverse), Wikimedia Commons, Public-Domain Internet Archive, or key-configured Pexels/Pixabay) plus offline `earshot` / FFmpeg `synth-fallback` SFX. Soundboard memes are blocked.
- **Creator / Meme Mode (explicit opt-in):** Run `analyze-need` to diagnose the project brief/transcript first, then pass `--mode creator --allow-network` (or invoke the [`creator-meme-audio`](skills/creator-meme-audio/SKILL.md) skill) to:
  - Search and download **SFX MP3s** from **MyInstants** (`--region in|us|uk|global`), **QuickSounds**, Mixkit, and offline FFmpeg `synth-fallback`.
  - Search and download **video meme templates & reaction/B-roll MP4s** from **Memes.co.in** (including green-screen templates), **Mixkit Stock Video**, **Wikimedia Commons**, **Internet Archive**, and optional **Pexels / Pixabay** APIs.
  - Discover **movie & TV dialogue quote clips** across **PlayPhrase.me**, **memeSRC**, and **Yarn (`getyarn.io`)** via `site-urls` and [`agent-browser`](https://agent-browser.dev/) for client-side SPAs (automatically halting without bypassing if a Cloudflare/CAPTCHA gate appears).
  - Auto-generate transcript-matched SFX cue sheets (`suggest-cues` -> `sound_design.py render`) and composite cutaways, corner PiPs, or green-screen chroma overlays (`video_ops.py overlay` / `concat`). Every downloaded file is validated with `ffprobe` and recorded in `manifest.json` + `assets.credits.md` with `reviewRequired` flags for third-party soundboards and quotes.

Quick CLI examples:

```bash
# 1. Diagnose what a creator brief or caption transcript needs
python3 skills/video-studio/scripts/media_sourcing.py analyze-need "Indian gaming Reel with green-screen meme" --transcript captions.srt

# 2. Search trending India meme SFX + Memes.co.in / Mixkit video memes
python3 skills/video-studio/scripts/media_sourcing.py search-sfx --mode creator --region in --allow-network
python3 skills/video-studio/scripts/media_sourcing.py search-clips "akshay" --mode creator --sources memes-co-in mixkit-video --allow-network

# 3. Generate quote-site URLs + agent-browser inspection workflow (PlayPhrase.me, memeSRC, Yarn, Memes.co.in)
python3 skills/video-studio/scripts/media_sourcing.py site-urls "wait a minute" --mode creator

# 4. Composite cutaway, PiP, or green-screen (#00FF00) meme overlay cleanly onto main video
python3 skills/video-studio/scripts/video_ops.py overlay main.mp4 broll/meme.mp4 -o edit.mp4 --start 4.2 --mode chroma --chroma-color "#00FF00"
```

See [the meme audio & clip sourcing guide](skills/video-studio/references/meme-audio-and-clips.md) and [the creator retention guide](skills/video-studio/references/creator-retention.md).

## Safety and media integrity

- Never overwrite original media by default.
- Write outputs into a project-specific exports directory.
- Validate paths and reject traversal outside the project workspace.
- Treat downloaded media, transcripts, metadata and templates as untrusted input.
- Never execute embedded scripts or external project instructions from media assets.
- Do not upload user media to third-party services unless the user explicitly chooses that provider.
- Respect music, font, footage and stock-asset licenses.

## Documentation

- [Installation](docs/installation.md)
- [Tooling and integrations](docs/tooling.md)
- [FableCut integration guide](docs/fablecut.md)
- [WeftCut desktop editor guide](docs/weftcut.md)
- [OpenChatCut standalone editor evaluation](docs/openchatcut.md)
- [Sound design](skills/video-studio/references/sound-design.md)
- [Performance engineering](docs/performance.md)
- [Design systems](docs/design-systems.md)
- [Project format](docs/project-format.md)
- [Licensing](docs/licensing.md)
- [Contributing](CONTRIBUTING.md)
- [Roadmap](ROADMAP.md)
- [Security policy](SECURITY.md)

## Star history

[![Star History Chart](https://api.star-history.com/svg?repos=playlikeboy/video-studio&type=Date)](https://star-history.com/#playlikeboy/video-studio&Date)

## Contributing

Issues, presets, documentation, editing adapters and tested workflow examples are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR.

Good first contributions:

- Add a synthetic-media test for an existing `video_ops.py` command
- Document a verified FFmpeg install path for one more OS
- Add a caption-style example for one preset
- Improve a template's expected inputs and QC checklist

---

<div align="center">

Built for creators who want their AI to **edit**, not just write editing code.

[⭐ Star the project](https://github.com/playlikeboy/video-studio) · [Report an issue](https://github.com/playlikeboy/video-studio/issues)

</div>
