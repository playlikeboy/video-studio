# Meme Reel / Short (Creator Opt-In)

**Target:** 9:16 (`1080x1920`, 30 FPS), 20–55 seconds; fast hook in the first 0.5 seconds with zero fade-from-black.

**Mode:** Explicit `--mode creator` only. Do **not** apply to corporate, client, or clean editorial projects.

**Inputs:** talking-head / gameplay / screen recording clip, SRT or Whisper word-level transcript, `meme-creator.json` preset, optional music bed.

**Edit sequence:**
1. Trim dead silence and false starts while keeping natural comic beats.
2. Reframe to `9:16` inside `90 px` horizontal safe margins and lower caption safe zone (`video_ops.py reframe`).
3. Map transcript punchlines and 2.5–4 s pattern interrupts with `media_sourcing.py suggest-cues captions.srt --mode creator --out-cues cues.json`.
4. Pull trending regional/search MP3 hits (`media_sourcing.py search-sfx --mode creator --region in --allow-network`) and royalty-free reaction cutaways (`media_sourcing.py search-clips ... --sources mixkit-video --allow-network`), or generate offline fallback SFX with `synth-fallback`.
5. Insert 1–2.5 s reaction cutaways, PiP reactions, or chroma green-screen overlays (`video_ops.py overlay --mode cutaway|pip|chroma`) with automatic speech ducking.
6. Render peak-aligned SFX + `-14 LUFS` loudness mix via `sound_design.py render cues.json --video input.mp4 -o with-sfx.mp4 --stems`, burn word-timed high-contrast captions (`video_ops.py caption`), and verify with `video_ops.py qc` and `contact-sheet`.

**Deliverables:** vertical MP4 (`-14 LUFS`, `<= -1.5 dBTP`), reviewed `assets.credits.md` highlighting any `reviewRequired` soundboard items, SRT/VTT captions, and `cues.json`.
