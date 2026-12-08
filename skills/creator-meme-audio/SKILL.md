---
name: creator-meme-audio
description: Explicit opt-in creator skill for diagnosing video-editing needs, sourcing meme/reaction SFX (MyInstants India/global, QuickSounds, Mixkit), searching/scraping viral meme templates & movie/TV quotes (Memes.co.in, PlayPhrase.me, memeSRC, Yarn getyarn.io via agent-browser where permitted, Mixkit, Internet Archive, Wikimedia Commons), green-screen chroma overlays, and transcript-to-cue placement for Reels, Shorts, and YouTube commentary edits. Never use for corporate, client, documentary, or clean editorial videos unless explicitly requested.
---

# Creator Meme Audio, Quote Clips & Browser Sourcing (Opt-In Only)

## 1. Safety, Mode & Anti-Bot Guardrails

Only activate this skill when the user **explicitly** asks for:
- Meme / reaction SFX (`Vine Boom`, `Bruh`, `FAAAH`, regional India/global memes via MyInstants / QuickSounds)
- Viral video memes, green-screen meme overlays (`memes.co.in`), or iconic movie/TV quote clips (`playphrase.me`, `memesrc.com`, `getyarn.io`)
- YouTube / Reels / Shorts retention pacing, funny cutaways, or transcript-driven SFX timing

**Hard exclusions and boundaries:**
- **Never apply in Clean / Editorial / Corporate Mode.** Corporate explainers, SaaS demos, client pitches, documentaries, and ads stay on `--mode editorial` (`mixkit-*`, `openverse` CC0/PDM, `commons-*`, `archive` PD, `earshot`, offline `synth-fallback`).
- **Always pass `--allow-network` explicitly** for any live web search or download, and always record `assets.credits.md` (`reviewRequired: true` for soundboards and movie/TV quotes).
- **Never bypass anti-bot or CAPTCHA gates.** Sites such as `getyarn.io` or rate-limited APIs may present Cloudflare ("Just a moment..."), Turnstile, or CAPTCHA challenges. If an HTTP client or `agent-browser` encounters a CAPTCHA/Cloudflare screen or login wall, **stop automated scraping immediately**, report the block to the user (let the user approve or supply the direct URL in a visible UI if desired), or pivot cleanly to `memes-co-in`, `mixkit-video`, `commons-video`, or `archive-video`.

---

## 2. Step One: Understand the Creative Need (`analyze-need`)

Before scraping websites or adding sounds, inspect the brief and transcript (`.srt`, `.vtt`, or Whisper JSON) to diagnose what the timeline actually needs:

```bash
python3 skills/video-studio/scripts/media_sourcing.py analyze-need \
  "Hinglish gaming Reel with Akshay Kumar green screen and shocking movie quote" \
  --transcript captions.srt --region in
```

Map the diagnosed need to the right asset strategy:

| Need pattern | Goal in the edit | Preferred sources | Timeline placement (`video_ops.py` / `sound_design.py`) |
|---|---|---|---|
| **Sonic punctuation / punchline sting** | Emphasis, shock, fail, money pop without visual distraction | MyInstants (`--region in` / search), QuickSounds, Mixkit SFX | `sound_design.py` (`align: "peak"`, `-8` to `-13 dB` below voice) |
| **Indian / viral meme reaction & green screen** | Instant comedic cutaway or chroma overlay over webcam/game | `memes.co.in` (`memes-co-in` JSON API) | `video_ops.py overlay --mode cutaway` or `--mode chroma --chroma-color "#00FF00"` |
| **Exact spoken movie or sitcom dialogue line** | Cutaway reaction line triggered by a spoken premise | `playphrase.me/#/search`, `memesrc.com`, or user-cleared `getyarn.io` via `agent-browser` | `video_ops.py trim` + `overlay --mode cutaway --audio-mode replace` + mute music bed |
| **Safe high-energy human reaction / B-roll** | Pattern interrupt every 2–4 s without third-party IP risk | Mixkit Video, Wikimedia Commons, Internet Archive, Pexels/Pixabay | `video_ops.py overlay --mode pip` or `cutaway` (`--base-duck-db -12`) |
| **Zero-network / clean fallback** | Guaranteed fast offline transitions/stings | `media_sourcing.py synth-fallback` or `earshot` | `sound_design.py` (`generated-cc0`) |

---

## 3. Step Two: Source & Scrape Cleanly (Direct API First, `agent-browser` for SPAs)

### Tier A — Direct API & HTML Search (`media_sourcing.py`, Fastest)

Use this first for MyInstants, QuickSounds, Memes.co.in, Mixkit, Openverse, Wikimedia Commons, and Internet Archive:

```bash
# Trending India meme soundboard + search across MyInstants / QuickSounds / Mixkit
python3 skills/video-studio/scripts/media_sourcing.py search-sfx --mode creator --region in --limit 8 --allow-network
python3 skills/video-studio/scripts/media_sourcing.py search-sfx "vine boom" --mode creator --allow-network

# Search Memes.co.in + Mixkit + Archive.org + Wikimedia video clips
python3 skills/video-studio/scripts/media_sourcing.py search-clips "akshay" --mode creator --sources memes-co-in mixkit-video --allow-network

# Download verified MP3 -> 48kHz WAV or MP4 into project workspace + manifest.json + assets.credits.md
python3 skills/video-studio/scripts/media_sourcing.py download --kind sfx --query "vine boom" --mode creator --out-dir sfx --wav-48k --allow-network
python3 skills/video-studio/scripts/media_sourcing.py download --kind clip --query "akshay" --mode creator --sources memes-co-in --out-dir broll --allow-network
```

### Tier B — Interactive SPA Quote & Meme Sites via [`agent-browser`](https://agent-browser.dev/)

Modern JS single-page apps like **PlayPhrase.me** (`https://www.playphrase.me/#/search`), **memeSRC** (`https://memesrc.com/search/<query>`), and interactive **Yarn** (`https://getyarn.io/yarn-find?text=<q>`) pages render results dynamically in Chromium rather than exposing unauthenticated static HTML. Use **`agent-browser`** cleanly:

1. Generate the exact search URLs and command checklist:
   ```bash
   python3 skills/video-studio/scripts/media_sourcing.py site-urls "Wait a minute" --mode creator
   ```
2. Navigate, inspect accessibility refs (`@eN`), and extract the underlying direct media URL (never solving/bypassing CAPTCHAs):
   ```bash
   # Load the first agent-browser guide once if unfamiliar: agent-browser skills get core
   agent-browser open "https://www.playphrase.me/#/search?q=Wait%20a%20minute"
   agent-browser wait --load networkidle
   agent-browser snapshot -i

   # GUARDRAIL: If snapshot shows "Just a moment...", Turnstile, hCaptcha, reCAPTCHA, or login gate:
   # Run `agent-browser close`, report the gate to the user, and fall back to Tier A or user-supplied URLs.

   # When results render cleanly, inspect <video>/<source>/<img> download URLs or click the preview ref:
   agent-browser eval "Array.from(document.querySelectorAll('video, video source, a[download]')).map(e => e.currentSrc || e.src || e.href).filter(Boolean)"
   agent-browser close
   ```
3. For **memeSRC** (`https://memesrc.com/search/hello` or show portals `/seinfeld`, `/theofficeus`, `/simpsons`, `/sopranos`, `/sunny`):
   ```bash
   agent-browser open "https://memesrc.com/search/what%20did%20you%20say"
   agent-browser wait --load networkidle
   agent-browser snapshot -i
   agent-browser click @e5   # open matching result card ref
   agent-browser snapshot -i
   agent-browser close
   ```
4. Hand any verified HTTPS MP4/MP3/frame URL back to `media_sourcing.py download` so it gets byte-capped, `ffprobe`-verified, and recorded cleanly in `assets.credits.md`:
   ```bash
   python3 skills/video-studio/scripts/media_sourcing.py download \
     --kind clip --url "https://..." --source playphrase --title "wait-a-minute-quote" \
     --license "quote-clip-fair-use-review" --mode creator --out-dir broll --allow-network
   ```
   For user-approved YouTube/clip timestamps (`creator` mode only), extract the exact range with:
   `yt-dlp --download-sections "*00:42-00:46" -f "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]" "<APPROVED_URL>"`

---

## 4. Step Three: Auto-Place Audio Cues & Mix (`sound_design.py`)

```bash
python3 skills/video-studio/scripts/media_sourcing.py suggest-cues captions.srt --mode creator --out-cues cues.json
python3 skills/video-studio/scripts/sound_design.py plan cues.json --video input.mp4
python3 skills/video-studio/scripts/sound_design.py render cues.json --video input.mp4 -o with-sfx.mp4 --stems
```

- Space SFX (`--min-gap 2.4` s default) and keep peaks at **`-8 dB` to `-13 dB`** under narration (anti-startle rule).
- On cues marked `"musicDrop": true`, duck or cut background music 150 ms before the meme/quote lands.

---

## 5. Step Four: Composite Cutaways, PiPs & Green-Screen Memes (`video_ops.py`) + QC

```bash
# Exact trim of a downloaded quote or meme template
python3 skills/video-studio/scripts/video_ops.py trim broll/quote.mp4 -o broll/quote-cut.mp4 --start 0.5 --duration 2.2 --accurate

# Full-frame reaction cutaway (ducks base narration or replaces audio during the punchline)
python3 skills/video-studio/scripts/video_ops.py overlay with-sfx.mp4 broll/quote-cut.mp4 -o cut1.mp4 \
  --start 4.2 --mode cutaway --audio-mode replace

# Corner reaction PiP
python3 skills/video-studio/scripts/video_ops.py overlay cut1.mp4 broll/reaction.mp4 -o cut2.mp4 \
  --start 8.5 --duration 2.0 --mode pip --position top-right --scale 0.34 --base-duck-db -12

# Green-screen meme overlay (#00FF00 chroma key from memes.co.in or stock greenscreen)
python3 skills/video-studio/scripts/video_ops.py overlay cut2.mp4 broll/greenscreen-meme.mp4 -o cut3.mp4 \
  --start 12.0 --duration 2.5 --mode chroma --chroma-color "#00FF00" --scale 0.65 --position center

# Assemble hook + body + outro cleanly & verify metrics + visual frames
python3 skills/video-studio/scripts/video_ops.py concat hook.mp4 cut3.mp4 outro.mp4 -o final.mp4 --aspect 9:16
python3 skills/video-studio/scripts/video_ops.py qc final.mp4 --require-audio
python3 skills/video-studio/scripts/video_ops.py contact-sheet final.mp4 -o preview.png --cols 4 --rows 3
```

Follow [`skills/video-studio/references/creator-retention.md`](../video-studio/references/creator-retention.md) and [`skills/video-studio/references/meme-audio-and-clips.md`](../video-studio/references/meme-audio-and-clips.md) for framing safe zones, pacing intervals, and attribution rules.
