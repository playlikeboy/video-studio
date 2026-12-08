# Meme audio, quote clips, agent-browser & autonomous sourcing

Use this guide **only** when the user explicitly opts into **Creator / Meme Mode** (Reels, Shorts, meme edits, commentary YouTube, gaming, Hinglish/regional meme audio, or internet reaction/quote overlays). Do **not** pull soundboard memes, movie/TV quote clips, or fair-use overlays into corporate, client, documentary, or clean editorial projects unless explicitly approved.

## 1. Sourcing matrix (audio & video)

| Asset type | Source | Access Method | Mode allowed | License / Clearance |
|---|---|---|---|---|
| Meme & regional reaction MP3s (`in`, `us`, `uk`, `br`, `id`, global) | [MyInstants](https://www.myinstants.com/en/index/in/) | Direct HTTP (`media_sourcing.py --allow-network`) | `creator` only | `soundboard-review` |
| Meme / viral / anime / gaming soundboard MP3s | [QuickSounds](https://quicksounds.com/) | Direct HTTP (`media_sourcing.py --allow-network`) | `creator` only | `soundboard-review` |
| Indian & viral video meme templates + green-screen clips | [Memes.co.in](https://memes.co.in/) (`api.memes.co.in`) | Direct JSON API + MP4 (`media_sourcing.py`) or `agent-browser` | `creator` only | `meme-template-review` (check watermark flag) |
| Movie dialogue phrase quote video clips | [PlayPhrase.me](https://www.playphrase.me/#/search) | `agent-browser` SPA search + DOM `<video>` extraction | `creator` only | `quote-clip-fair-use-review` |
| TV, animation & comedy frame/clip quotes | [memeSRC](https://memesrc.com/) | `agent-browser` SPA search (`/search/<q>`, `/seinfeld`, `/theofficeus`, etc.) | `creator` only | `quote-clip-fair-use-review` |
| Short TV/film quote clips | [Yarn (getyarn.io)](https://getyarn.io/) | User-guided / interactive (`403` Cloudflare anti-bot detected cleanly) | `creator` only | `quote-clip-fair-use-review` |
| Royalty-free SFX sweeps, hits, glitches | [Mixkit SFX](https://mixkit.co/free-sound-effects/) | Direct HTTP (`media_sourcing.py`) | `editorial` & `creator` | `mixkit-free` |
| CC0 / PDM SFX & ambience | [Openverse Audio](https://api.openverse.org/v1/audio/) | Direct JSON API (`media_sourcing.py`) | `editorial` & `creator` | `cc0` / `pdm` (default) |
| Spoken/foley audio & historical recordings | [Wikimedia Commons](https://commons.wikimedia.org/) | Direct JSON API (`media_sourcing.py`) | `editorial` & `creator` | Per-item CC / Public Domain |
| CPU-rendered custom SFX | `earshot` / `media_sourcing.py synth-fallback` | Offline local render | `editorial` & `creator` | `generated-cc0` |
| Stock reaction/action 1080p MP4s | [Mixkit Free Stock Video](https://mixkit.co/free-stock-video/) | Direct JSON-LD (`media_sourcing.py`) | `editorial` & `creator` | `mixkit-free` |
| Vintage films, public-domain cartoons, retro TV | [Internet Archive](https://archive.org/) | Direct JSON API (`media_sourcing.py`) | `editorial` (PD only) & `creator` | Inspect `licenseurl` |
| Creative Commons / PD archival video | Wikimedia Commons Video | Direct JSON API (`media_sourcing.py`) | `editorial` & `creator` | Per-item CC / PD |
| Modern lifestyle / creator B-roll MP4 | Pexels / Pixabay APIs (if key env var set) | Direct JSON API (`media_sourcing.py`) | `editorial` & `creator` | Pexels / Pixabay free license |
| User-supplied exact movie/YouTube clip URLs | `yt-dlp --download-sections "*START-END"` | CLI on explicit user URL | `creator` (user URL) | Commentary / fair-use review required |

> **Anti-bot safety boundary:** `media_sourcing.py` explicitly detects Cloudflare / Turnstile / CAPTCHA gates (including on `getyarn.io`) and aborts with `anti-bot-gated`. **Never** solve, click through, wait out, or bypass bot challenges with scripts or `agent-browser`; report the gate to the user or switch to open Tier A sources (`memes-co-in`, `mixkit-video`, `commons-video`, `archive-video`).

## 2. Diagnose the creative need first (`analyze-need`)

Classify the editing request + optional transcript before searching so corporate projects stay clean and creator projects pick the right meme/quote lane:

```bash
python3 skills/video-studio/scripts/media_sourcing.py analyze-need \
  "Indian Hinglish gaming Reel with Akshay Kumar meme green screen" \
  --transcript captions.srt --region in
```

This outputs:
- `diagnosis.recommendedMode` (`editorial` vs `creator`)
- `diagnosis.clipSources`, `diagnosis.sfxSources`, and `diagnosis.overlayMode` (`cutaway` / `pip` / `chroma`)
- `suggestedSearchQueries` and exact `siteUrls` with `agent-browser` workflows

## 3. Direct CLI search & download (`scripts/media_sourcing.py`)

```bash
# Trending India meme board + SFX search
python3 scripts/media_sourcing.py search-sfx --mode creator --region in --limit 8 --allow-network
python3 scripts/media_sourcing.py search-sfx "vine boom" --mode creator --allow-network
python3 scripts/media_sourcing.py download --kind sfx --query "vine boom" --mode creator --out-dir sfx --wav-48k --allow-network

# Search Memes.co.in (Indian/viral video memes & green screens) + Mixkit + Wikimedia
python3 scripts/media_sourcing.py search-clips "akshay" --mode creator --sources memes-co-in mixkit-video --allow-network
python3 scripts/media_sourcing.py download --kind clip --query "akshay" --mode creator --sources memes-co-in --out-dir broll --allow-network

# Generate offline CC0 fallback SFX without network
python3 scripts/media_sourcing.py synth-fallback --out-dir sfx --effects all
```

## 4. SPA quote & meme scraping with `agent-browser` (`https://agent-browser.dev/`)

Use [`agent-browser`](https://agent-browser.dev/) when sourcing from JS-rendered quote archives (**PlayPhrase.me**, **memeSRC**) or inspecting interactive meme cards:

```bash
# 1. Print ready-to-run search URLs for the phrase
python3 scripts/media_sourcing.py site-urls "Wait a minute" --mode creator

# 2. Open and snapshot accessibility tree (`@eN` refs)
agent-browser open "https://www.playphrase.me/#/search?q=Wait%20a%20minute"
agent-browser wait --load networkidle
agent-browser snapshot -i

# 3. Stop immediately if any Cloudflare/CAPTCHA challenge appears!
# 4. Otherwise extract rendered video/media URLs cleanly from the live DOM:
agent-browser eval "Array.from(document.querySelectorAll('video, video source')).map(v => v.currentSrc || v.src).filter(Boolean)"
agent-browser close

# 5. Download & ffprobe-verify into workspace with full credit logging:
python3 scripts/media_sourcing.py download --kind clip --url "https://..." \
  --source playphrase --title "wait-a-minute" --license "quote-clip-fair-use-review" \
  --mode creator --out-dir broll --allow-network
```

For **memeSRC** (`https://memesrc.com/search/<phrase>` or `/seinfeld`, `/theofficeus`, `/simpsons`, `/sopranos`, `/sunny`, `/30rock`), open the search page, run `agent-browser snapshot -i` to pick the matching caption/episode frame or clip ref, extract its media URL, and archive via `media_sourcing.py download --url ...`.

## 5. Auto-place SFX & cutaways from transcripts

```bash
python3 scripts/media_sourcing.py suggest-cues captions.srt --mode creator --out-cues cues.json
python3 scripts/sound_design.py plan cues.json --video input.mp4
python3 scripts/sound_design.py render cues.json --video input.mp4 -o with-sfx.mp4 --stems
```

- Space SFX (`--min-gap 2.4` default) and keep peaks at **-8 dB to -13 dB** relative to dialogue peak (anti-startle rule).
- On `"musicDrop": true`, fade/mute background music ~150 ms before the meme or quote punchline.

## 6. Autonomous meme clip & green-screen compositing (`scripts/video_ops.py`)

```bash
# Full-frame reaction cutaway with automatic base audio ducking (or --audio-mode replace for movie quotes)
python3 scripts/video_ops.py overlay main.mp4 broll/shocked.mp4 -o edit.mp4 \
  --start 4.2 --duration 1.8 --mode cutaway --audio-mode mix --base-duck-db -12

# Corner reaction PiP
python3 scripts/video_ops.py overlay main.mp4 broll/laugh.mp4 -o edit.mp4 \
  --start 8.0 --duration 2.2 --mode pip --position top-right --scale 0.34

# Green-screen meme overlay (memes.co.in green screen, explosion, crying cat)
python3 scripts/video_ops.py overlay main.mp4 broll/greenscreen-meme.mp4 -o edit.mp4 \
  --start 12.5 --duration 2.0 --mode chroma --chroma-color "#00FF00" --scale 0.65 --position center

# Assemble hook + body + outro on one unified canvas
python3 scripts/video_ops.py concat hook.mp4 edit.mp4 outro.mp4 -o assembled.mp4 --aspect 9:16
```
