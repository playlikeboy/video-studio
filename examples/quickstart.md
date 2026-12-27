# Quickstart demo

This walkthrough uses synthetic FFmpeg media, so you can try Video Studio without camera footage.

```bash
python3 scripts/quickstart.py
```

The script writes to `exports/quickstart/` (gitignored):

1. A 16:9 test clip with tone / silence / tone pacing
2. Silence detection and a tightened cut
3. A 9:16 `blur-fill` reframe using the `creator-bold` preset
4. Burned-in captions
5. A contact sheet and QC report
6. A `project.json` render of two kept ranges

Equivalent manual commands:

```bash
S=skills/video-studio/scripts
python3 $S/video_ops.py probe exports/quickstart/assets/source/camera-a.mp4
python3 $S/video_ops.py silence exports/quickstart/assets/source/camera-a.mp4
python3 $S/video_ops.py scenes exports/quickstart/assets/source/camera-a.mp4
python3 $S/video_ops.py speed exports/quickstart/tightened.mp4 -o exports/quickstart/fast.mp4 --speed 1.25
python3 $S/video_ops.py render-project exports/quickstart/project.json \
  -o exports/quickstart/project-render.mp4 --workspace exports/quickstart
```

Use your own files by replacing the generated source path. Original media is never overwritten unless you pass `--overwrite` and target a different output name.
