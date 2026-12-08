from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "skills" / "video-studio" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import video_ops  # noqa: E402


def run_cli_json(argv: list[str]) -> dict:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = video_ops.main(argv)
    assert rc == 0, f"CLI exited with {rc} for {argv}"
    return json.loads(buf.getvalue())


def make_synthetic_clip(
    target: Path,
    duration: float = 3.0,
    size: str = "640x360",
    fps: int = 30,
    with_audio: bool = True,
) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None, "ffmpeg required for synthetic media tests"
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={size}:rate={fps}:duration={duration}",
    ]
    if with_audio:
        audio_src = f"sine=frequency=440:sample_rate=48000:duration={duration}"
        cmd.extend(["-f", "lavfi", "-i", audio_src])
    cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    if with_audio:
        cmd.extend(["-af", "volume=-12dB", "-c:a", "aac", "-b:a", "128k"])
    else:
        cmd.append("-an")
    cmd.append(str(target))
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return target


class VideoOpsUnitTests(unittest.TestCase):
    def test_parse_and_format_timecode(self) -> None:
        self.assertEqual(video_ops.parse_timecode(12.5), 12.5)
        self.assertEqual(video_ops.parse_timecode("01:02.500"), 62.5)
        self.assertEqual(video_ops.parse_timecode("00:02:05.250"), 125.25)
        self.assertEqual(video_ops.format_timecode(125.25), "00:02:05.250")
        for bad in ["", "-1", "01:60", "nope"]:
            with self.assertRaises(video_ops.VideoOpsError):
                video_ops.parse_timecode(bad)

    def test_color_conversion_and_preset_caption_style(self) -> None:
        self.assertEqual(video_ops.hex_to_ffmpeg_color("#ff5630"), "0xFF5630")
        self.assertEqual(video_ops.hex_to_ass_color("#112233", "00"), "&H00332211")
        creator = video_ops.load_preset(str(ROOT / "presets" / "creator-bold.json"))
        creator_style = video_ops.build_ass_force_style(creator, "bottom-safe", 1080)
        self.assertIn("Fontname=Inter", creator_style)
        self.assertIn("Alignment=2", creator_style)

        brutal = video_ops.load_preset(str(ROOT / "presets" / "neo-brutalist.json"))
        brutal_style = video_ops.build_ass_force_style(brutal, "center", 1920)
        self.assertIn("Fontname=Arial", brutal_style)
        self.assertIn("BorderStyle=3", brutal_style)
        self.assertIn("Alignment=5", brutal_style)

    def test_reframe_filter_variants(self) -> None:
        expr, is_complex = video_ops.build_reframe_filter("crop", 1080, 1920, 0.5, 0.5, "#101218")
        self.assertFalse(is_complex)
        self.assertIn("crop=1080:1920", expr)

        blur_expr, blur_complex = video_ops.build_reframe_filter(
            "blur-fill", 1080, 1920, 0.5, 0.5, "#101218"
        )
        self.assertTrue(blur_complex)
        self.assertIn("boxblur=24:4", blur_expr)
        self.assertIn("overlay=", blur_expr)

        pad_expr, pad_complex = video_ops.build_reframe_filter(
            "pad", 1080, 1920, 0.5, 0.5, "#101218"
        )
        self.assertFalse(pad_complex)
        self.assertIn("pad=1080:1920", pad_expr)

    def test_overwrite_and_same_file_protection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "clip.mp4"
            out = Path(tmp) / "existing.mp4"
            src.write_bytes(b"src")
            out.write_bytes(b"out")
            with self.assertRaises(video_ops.VideoOpsError):
                video_ops.ensure_output_path(str(src), [src], overwrite=True)
            with self.assertRaises(video_ops.VideoOpsError):
                video_ops.ensure_output_path(str(out), [src], overwrite=False)
            resolved = video_ops.ensure_output_path(str(out), [src], overwrite=True)
            self.assertEqual(resolved, out)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg required")
class VideoOpsIntegrationTests(unittest.TestCase):
    def test_end_to_end_editing_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = make_synthetic_clip(work / "source.mp4", duration=3.0, size="640x360", fps=30)

            probed = run_cli_json(["probe", str(src)])
            self.assertEqual(probed["video"]["width"], 640)
            self.assertEqual(probed["video"]["height"], 360)
            self.assertIsNotNone(probed["audio"])

            copy_trim = work / "copy_trim.mp4"
            copy_res = run_cli_json(
                ["trim", str(src), "-o", str(copy_trim), "--start", "0", "--duration", "2.0"]
            )
            self.assertEqual(copy_res["mode"], "stream-copy")
            self.assertTrue(copy_trim.exists())

            trimmed = work / "trimmed.mp4"
            trim_res = run_cli_json(
                [
                    "trim",
                    str(src),
                    "-o",
                    str(trimmed),
                    "--start",
                    "0.5",
                    "--duration",
                    "1.5",
                    "--accurate",
                    "--preset",
                    "ultrafast",
                ]
            )
            self.assertEqual(trim_res["mode"], "accurate")
            self.assertAlmostEqual(trim_res["durationSeconds"], 1.5, delta=0.15)

            reframed = work / "vertical_blur.mp4"
            reframe_res = run_cli_json(
                [
                    "reframe",
                    str(trimmed),
                    "-o",
                    str(reframed),
                    "--width",
                    "360",
                    "--height",
                    "640",
                    "--mode",
                    "blur-fill",
                    "--encode-preset",
                    "ultrafast",
                ]
            )
            self.assertEqual(reframe_res["video"]["width"], 360)
            self.assertEqual(reframe_res["video"]["height"], 640)

            srt = work / "subs.srt"
            srt.write_text(
                "1\n00:00:00,050 --> 00:00:01,400\nLocal AI video editing.\n",
                encoding="utf-8",
            )
            captioned = work / "captioned.mp4"
            cap_res = run_cli_json(
                [
                    "caption",
                    str(reframed),
                    "-o",
                    str(captioned),
                    "--subtitles",
                    str(srt),
                    "--preset",
                    str(ROOT / "presets" / "creator-bold.json"),
                    "--encode-preset",
                    "ultrafast",
                ]
            )
            self.assertEqual(cap_res["preset"], "creator-bold")
            self.assertTrue(captioned.exists() and captioned.stat().st_size > 1000)

            proxy = work / "proxy.mp4"
            proxy_res = run_cli_json(["proxy", str(src), "-o", str(proxy), "--width", "320"])
            self.assertEqual(proxy_res["video"]["width"], 320)

            sheet = work / "sheet.png"
            sheet_res = run_cli_json(
                [
                    "contact-sheet",
                    str(src),
                    "-o",
                    str(sheet),
                    "--cols",
                    "2",
                    "--rows",
                    "2",
                    "--width",
                    "160",
                ]
            )
            self.assertEqual(len(sheet_res["timestamps"]), 4)
            self.assertTrue(sheet.exists() and sheet.stat().st_size > 1000)

            qc_ok = run_cli_json(
                [
                    "qc",
                    str(captioned),
                    "--min-width",
                    "360",
                    "--min-height",
                    "640",
                    "--require-audio",
                ]
            )
            self.assertTrue(qc_ok["passed"])

            qc_warn = run_cli_json(
                ["qc", str(captioned), "--min-width", "1920", "--allow-fail"]
            )
            self.assertFalse(qc_warn["passed"])
            self.assertIn("Video width 360 < min-width 1920", qc_warn["failures"])

            silent = make_synthetic_clip(work / "silent.mp4", duration=1.0, with_audio=False)
            reframed_silent = work / "silent_crop.mp4"
            silent_res = run_cli_json(
                [
                    "reframe",
                    str(silent),
                    "-o",
                    str(reframed_silent),
                    "--width",
                    "320",
                    "--height",
                    "320",
                    "--mode",
                    "crop",
                    "--encode-preset",
                    "ultrafast",
                ]
            )
            self.assertEqual(silent_res["video"]["aspectRatio"], "1:1")

            fail_report = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "video_ops.py"),
                    "qc",
                    str(silent),
                    "--require-audio",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            self.assertEqual(fail_report.returncode, 2)
            payload = json.loads(fail_report.stderr)
            self.assertFalse(payload["passed"])

    def test_overlay_and_concat_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            base = make_synthetic_clip(work / "base.mp4", duration=2.5, size="640x360", with_audio=True)
            meme = make_synthetic_clip(work / "meme.mp4", duration=1.0, size="320x240", with_audio=True)
            silent = make_synthetic_clip(work / "silent.mp4", duration=0.8, size="480x270", with_audio=False)

            cutaway_out = work / "cutaway.mp4"
            cut_res = run_cli_json([
                "overlay", str(base), str(meme), "-o", str(cutaway_out),
                "--start", "0.6", "--duration", "0.8", "--mode", "cutaway", "--encode-preset", "ultrafast",
            ])
            self.assertEqual(cut_res["result"]["video"]["width"], 640)
            self.assertEqual(cut_res["result"]["video"]["height"], 360)
            self.assertIsNotNone(cut_res["result"]["audio"])

            pip_out = work / "pip.mp4"
            pip_res = run_cli_json([
                "overlay", str(base), str(meme), "-o", str(pip_out),
                "--start", "0.4", "--duration", "0.8", "--mode", "pip",
                "--position", "bottom-right", "--scale", "0.3", "--encode-preset", "ultrafast",
            ])
            self.assertEqual(pip_res["audioMode"], "mix")

            chroma_out = work / "chroma.mp4"
            chroma_res = run_cli_json([
                "overlay", str(base), str(meme), "-o", str(chroma_out),
                "--start", "0.2", "--duration", "0.6", "--mode", "chroma",
                "--chroma-color", "#00FF00", "--audio-mode", "keep-base", "--encode-preset", "ultrafast",
            ])
            self.assertEqual(chroma_res["result"]["video"]["width"], 640)

            concat_out = work / "joined.mp4"
            concat_res = run_cli_json([
                "concat", str(base), str(silent), "-o", str(concat_out),
                "--aspect", "16:9", "--width", "640", "--height", "360", "--encode-preset", "ultrafast",
            ])
            self.assertGreater(concat_res["result"]["durationSeconds"], 3.0)
            self.assertIsNotNone(concat_res["result"]["audio"])


if __name__ == "__main__":
    unittest.main()
