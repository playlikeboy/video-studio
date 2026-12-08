# Creator retention, beat-sync, and pacing rules

Synthesized patterns for high-retention Reels, Shorts, TikToks, and creator YouTube videos. Apply these intentionally when the edit style calls for creator energy (`creator-bold` or `meme-creator` preset); relax cut density for cinematic, documentary, or luxury edits.

## 1. Hook & short-form visual discipline (Reels / Shorts)

- **Zero black fade-in at frame 0:** Start directly on action, movement, or the loudest visual contrast inside the first **0.2–1.0 s**.
- **Pattern interrupts every 2–4 seconds:** Avoid static shots longer than 4 s in short-form retention edits. Rotate among: 10–15% zoom punch-in, B-roll/meme cutaway, reframe/crop shift, or keyword callout card.
- **Uneven cut rhythm beats metronomic cuts:** Mix 1.5 s quick hits with 3.5 s breathing moments instead of cutting mechanically every fixed interval.
- **Vertical 9:16 safe area:** Inside a `1080x1920` canvas, keep critical subjects, captions, and PiP overlays inside the safe core (~90 px side margins, top >= 180 px, bottom >= 320 px clear of platform icons and captions).

## 2. Beat-grid frame math

Lock transitions and motion peaks to the music's rhythmic grid when cutting a sequence to a beat:

```text
frames_per_beat = (60 / BPM) * fps
```

- Cut main scene switches on **phrases** (every 2, 4, or 8 beats), reserving the biggest visual reveal or meme drop for beat 1 of a drop/bar.
- Cut on **motion / action peaks** whenever possible so the eye tracks velocity across the splice.
- Prefer **hard cuts** by default; add whip transitions, match cuts, or J/L audio leads (pre-lap next audio by 0.25–0.5 s) only when motivated.

## 3. Anti-startle audio & punchline contrast

- **Peak-aligned cues:** Set `"align": "peak"` in `sound_design.py` cues when placing impacts, vine booms, pops, or whooshes onto a visual cut or gesture so the transient hits the exact frame.
- **Anti-startle gain rule:** Keep SFX accents subtle (`-8 dB` to `-13 dB` below narration, around `+3 to +5 dB` perceived lift over the room bed). Avoid accidental `>= +7 dB` volume spikes over foreground speech unless an abrupt comic shock is explicitly desired.
- **Punchline silence / music dropout:** Cutting background music out 100–250 ms before a deadpan line or meme reaction creates far more impact than stacking louder SFX.
- **One cohesive family per serious piece; intentional contrast in meme edits:** Match tone deliberately rather than mixing random unrelated packs.

## 4. Word-timed retention captions

- Transcribe word timestamps cleanly (`faster-whisper` or `WhisperX`) instead of guessing uniform durations across lines.
- Display **1–4 words per phrase** in short-form creator presets (`creator-bold`, `meme-creator`) with high-contrast stroke/shadow and active-word color highlight (`#FFDF35`).
- Burn open captions cleanly with `video_ops.py caption` or HyperFrames/Remotion typography after verifying safe zones with `video_ops.py contact-sheet`.

## 5. Long-form YouTube structure (8–20 min)

1. **0:00–0:30 Cold hook + stakes:** Prove the premise fast with rapid visual variety and crisp sound punctuation.
2. **0:30–2:00 Context setup:** Open pacing slightly (4–8 s B-roll/talking-head alternation, light bed at `-22` to `-26 dB` ducked `-12 dB` under voice).
3. **Mid-roll pattern resets:** Drop a comedic cutaway, chapter bumper (`whoosh`), or sonic contrast every 45–90 s when energy dips.
4. **Climax & payoff:** Strip clutter right before the key takeaway; finish with a clean end screen without trailing silence > 0.5 s.
