# Tool routing and integration strategy

## Objective

Choose an available, reliable tool instead of building a one-off editing implementation. Discover installed capabilities at runtime; this document is not a guarantee that every integration is installed.

## Preferred routing

| Need | Preferred tool | Fallback |
|---|---|---|
| Probe streams | ffprobe | media inspection adapter |
| Cut/remux | bundled `video_ops.py trim` | FFmpeg stream-copy / ffmpeg-skill |
| Dead-air removal | bundled `video_ops.py silence` | Auto-Editor |
| Scene split | bundled `video_ops.py scenes` | PySceneDetect |
| Project-manifest render | bundled `video_ops.py render-project` | FableCut / manual concat |
| Filter/composite | FFmpeg | renderer-specific pipeline |
| Batch editing tools | ffmpeg-skill adapter | direct CLI |
| Interactive timeline, live preview and agent-controlled export | FableCut MCP | FFmpeg / ffmpeg-skill |
| HTML/CSS motion graphics | HyperFrames | Remotion/static composition |
| React-native compositions | Remotion | HyperFrames |
| Transcribe | faster-whisper | installed provider |
| Word alignment | WhisperX | transcript timestamps |
| Scene detection | PySceneDetect | FFmpeg scene filter |
| Timeline exchange | OpenTimelineIO | project JSON / EDL |
| Sound effects, music bed, ducking, loudness | bundled `scripts/sound_design.py` + earshot | FFmpeg filters by hand |
| Licensed music / recorded SFX search | Openverse API (via `sound_design.py search`) | user-supplied licensed files |
| Meme audio (MyInstants, QuickSounds) & B-roll/meme clips (`memes.co.in`, Mixkit, Archive) | `scripts/media_sourcing.py` (`--mode creator` opt-in; `--mode editorial` for Mixkit/Wikimedia/Archive PD) | `media_sourcing.py synth-fallback` offline SFX |
| SPA movie/TV quote lookup (`playphrase.me`, `memesrc.com`, `getyarn.io`) | `media_sourcing.py site-urls` + [`agent-browser`](https://agent-browser.dev/) (`creator` mode; stop if CAPTCHA/Cloudflare) | `memes-co-in` / `archive-video` / `mixkit-video` |
| Cutaway / PiP / green-screen meme compositing & clip join | bundled `scripts/video_ops.py` (`overlay`, `concat`) | FFmpeg filtergraph |

## Existing integrations to evaluate

- ffmpeg-skill: https://github.com/kajisho5/ffmpeg-skill
- FableCut: https://github.com/ronak-create/FableCut
- HyperFrames: https://github.com/heygen-com/hyperframes
- Remotion: https://github.com/remotion-dev/remotion
- video-use: https://github.com/browser-use/video-use
- video-agent: https://github.com/agamm/video-agent
- PySceneDetect: https://github.com/Breakthrough/PySceneDetect
- faster-whisper: https://github.com/SYSTRAN/faster-whisper
- WhisperX: https://github.com/m-bain/whisperX
- OpenTimelineIO: https://github.com/AcademySoftwareFoundation/OpenTimelineIO
- Auto-Editor: https://github.com/WyattBlue/auto-editor
- earshot: https://github.com/Leonxlnx/earshot
- Clipwing real-sfx: https://github.com/Clipwing/skills/tree/main/skills/real-sfx
- Openverse: https://github.com/WordPress/openverse
- agent-browser: https://agent-browser.dev/

## Tool discovery checklist

1. Check command existence with `command -v`.
2. Check CLI version and `--help`.
3. Check MCP server/tool list and exact input schema when applicable.
4. Verify local executable and model availability.
5. Verify licensing, supported OS, maintenance state and transitive dependencies.
6. Run a tiny test on synthetic media before using a tool on user content.
7. Record capability status in a diagnostics report.

FFmpeg is the default media engine. FableCut is an optional human-in-the-loop timeline editor; HyperFrames is the default HTML/CSS motion engine. Remotion is optional for React compositions. Do not make either renderer mandatory. Do not install several speech models by default.

- Use the bundled `media_sourcing.py` ONLY in `--mode editorial` for SaaS/corporate/client work (Mixkit, Openverse CC0/PDM, Wikimedia Commons, Internet Archive PD). Enable `--mode creator` (and `creator-meme-audio` + `agent-browser` when SPA inspection is needed) **only** when the user explicitly requests meme SFX, MyInstants, QuickSounds, Memes.co.in, PlayPhrase.me, memeSRC, Yarn, reaction overlays, or creator YouTube/Reels pacing. Never attempt to solve or bypass Cloudflare/CAPTCHA gates.
- Optional AI providers must be explicit opt-ins. Keep the core useful offline. Make network transfer visible and user-controlled.
