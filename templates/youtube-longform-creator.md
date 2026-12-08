# Long-Form YouTube Creator Edit

**Target:** 16:9 (`1920x1080`, 24 or 30 FPS), 8–20 minutes commentary, breakdown, storytelling, or entertainment edit.

**Mode:** Explicit `--mode creator` when using meme SFX/reaction cutaways; switch to `--mode editorial` when shipping brand-safe documentary/sponsored content.

**Inputs:** A-roll camera/mic track, Whisper/SRT transcript, B-roll footage, chapter outline, optional background music stems.

**Edit sequence:**
1. Cut the first 15–30 seconds as a cold hook that states stakes visually without black fade-in; add chapter markers and fast visual proof cuts every 2–4 seconds during the intro.
2. Establish natural rhythm across body chapters (4–8 s B-roll/A-roll switches, J-cuts/L-cuts leading transitions).
3. Run `media_sourcing.py suggest-cues transcript.srt --mode creator --pattern-interrupt 8.0` to identify chapter transition sweeps, punchline dropouts (`musicDrop: true`), and selective meme stingers (avoid over-spamming long-form viewers).
4. Source supporting B-roll cleanly (`mixkit-video`, `commons-video`, `archive-video`, optional `pexels`/`pixabay`) and composite PiP/cutaways with `video_ops.py overlay` or chapter assembly with `video_ops.py concat`.
5. Mix background bed low (`-24 dB` ducked `-12 dB` under voice) and keep SFX hits `-10 dB` to `-14 dB` under dialogue peak via `sound_design.py render`.
6. Verify integrity, stereo dialogue legibility, and `-14 LUFS` compliance with `video_ops.py qc` + `contact-sheet`.

**Deliverables:** master 16:9 MP4, `assets.credits.md` / `OUT.credits.md`, `cues.json`, and project manifest.
