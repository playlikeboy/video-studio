# Project format

The canonical manifest is renderer-neutral JSON. See `skills/video-studio/references/project-format.md`, `examples/project.json` and `examples/render-project.json`.

Render the first video track locally:

    python3 skills/video-studio/scripts/video_ops.py render-project examples/render-project.json \
      -o exports/render-project-example.mp4 --workspace .

Source paths stay relative to `--workspace` (the manifest folder by default). Original media is not overwritten.

Project paths should be relative. Source media should remain external and unmodified by default. Derived assets must be traceable to their sources. Keep renderer-specific files in a subdirectory and record the renderer version.
