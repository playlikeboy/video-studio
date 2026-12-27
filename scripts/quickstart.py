#!/usr/bin/env python3
"""Generate synthetic media and run a local Video Studio edit without sample footage."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIDEO_OPS = ROOT / "skills" / "video-studio" / "scripts" / "video_ops.py"


def require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg or not shutil.which("ffprobe"):
        raise SystemExit("FFmpeg and FFprobe are required. Install FFmpeg, then rerun this script.")
    return ffmpeg


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def run_ops(args: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, str(VIDEO_OPS), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(proc.stderr or proc.stdout or f"video_ops failed: {args}")
    return json.loads(proc.stdout)


def make_talking_clip(ffmpeg: str, target: Path) -> None:
    work = target.parent
    tone = work / "tone.wav"
    gap = work / "gap.wav"
    audio = work / "talk.wav"
    run([ffmpeg, "-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.2", "-af", "volume=-6dB", str(tone)])
    run([ffmpeg, "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=0.9", str(gap)])
    listing = work / "concat.txt"
    listing.write_text(f"file '{tone}'\nfile '{gap}'\nfile '{tone}'\nfile '{gap}'\nfile '{tone}'\n", encoding="utf-8")
    run([ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "pcm_s16le", str(audio)])
    run([
        ffmpeg, "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=5.4",
        "-i", str(audio),
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(target),
    ])


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a no-footage Video Studio demo on synthetic media.")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "exports" / "quickstart")
    args = parser.parse_args()
    ffmpeg = require_ffmpeg()
    out_dir = args.out_dir.expanduser().resolve()
    source_dir = out_dir / "assets" / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    source = source_dir / "camera-a.mp4"
    print(f"Generating synthetic source: {source}")
    make_talking_clip(ffmpeg, source)

    probe = run_ops(["probe", str(source)])
    silence = run_ops(["silence", str(source), "--min-silence", "0.4", "--margin", "0.12"])
    tightened = out_dir / "tightened.mp4"
    run_ops([
        "silence", str(source), "-o", str(tightened),
        "--min-silence", "0.4", "--margin", "0.12", "--encode-preset", "ultrafast", "--overwrite",
    ])
    vertical = out_dir / "vertical.mp4"
    run_ops([
        "reframe", str(tightened), "-o", str(vertical),
        "--aspect", "9:16", "--mode", "blur-fill",
        "--preset", str(ROOT / "presets" / "creator-bold.json"),
        "--encode-preset", "ultrafast", "--overwrite",
    ])
    srt = out_dir / "captions.srt"
    srt.write_text(
        "1\n00:00:00,080 --> 00:00:01,600\nVideo Studio quickstart.\n\n"
        "2\n00:00:01,700 --> 00:00:03,200\nLocal FFmpeg edit, no cloud upload.\n",
        encoding="utf-8",
    )
    captioned = out_dir / "captioned.mp4"
    run_ops([
        "caption", str(vertical), "-o", str(captioned),
        "--subtitles", str(srt),
        "--preset", str(ROOT / "presets" / "creator-bold.json"),
        "--encode-preset", "ultrafast", "--overwrite",
    ])
    sheet = out_dir / "contact-sheet.png"
    run_ops(["contact-sheet", str(captioned), "-o", str(sheet), "--cols", "4", "--rows", "2", "--overwrite"])
    qc = run_ops(["qc", str(captioned), "--require-audio", "--allow-fail"])

    manifest = {
        "schemaVersion": "1.0.0",
        "name": "quickstart-reel",
        "canvas": {"width": 1080, "height": 1920, "fps": 30},
        "sources": [{"id": "camera-a", "path": "assets/source/camera-a.mp4"}],
        "tracks": [{
            "id": "video-main",
            "type": "video",
            "clips": [
                {"sourceId": "camera-a", "start": 0.0, "end": 1.2, "timelineStart": 0.0, "speed": 1.0},
                {"sourceId": "camera-a", "start": 2.1, "end": 3.3, "timelineStart": 1.2, "speed": 1.0},
            ],
        }],
        "design": {"preset": "creator-bold", "version": "1.0.0"},
        "captions": [{"path": "captions.srt"}],
        "audio": [],
        "renderer": {"name": "ffmpeg", "version": "detected-at-runtime"},
        "exports": [{"path": "project-render.mp4"}],
    }
    project = out_dir / "project.json"
    project.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    rendered = out_dir / "project-render.mp4"
    render = run_ops([
        "render-project", str(project), "-o", str(rendered),
        "--workspace", str(out_dir), "--reframe-mode", "blur-fill",
        "--subtitles", str(srt), "--encode-preset", "ultrafast", "--overwrite",
    ])

    summary = {
        "source": str(source),
        "sourceDurationSeconds": probe["durationSeconds"],
        "silenceRemovedSeconds": silence["removedSeconds"],
        "captioned": str(captioned),
        "contactSheet": str(sheet),
        "projectRender": str(rendered),
        "qcPassed": qc.get("passed"),
        "renderDurationSeconds": render["result"]["durationSeconds"],
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Quickstart artifacts are in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
