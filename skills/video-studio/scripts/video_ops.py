#!/usr/bin/env python3
"""Structured local FFmpeg editing, framing, captioning, proxy, and QC helper."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "4:3": (1440, 1080),
}

TIMECODE_RE = re.compile(
    r"^(?:(?P<hours>\d+):)?(?P<minutes>\d{1,2}):(?P<seconds>\d{1,2}(?:\.\d+)?)$"
)
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class VideoOpsError(RuntimeError):
    """Raised when input validation, probing, or FFmpeg execution fails."""


def require_binary(name: str) -> str:
    """Resolve an external binary path or raise a clear error."""
    found = shutil.which(name)
    if not found:
        raise VideoOpsError(
            f"{name} not found on PATH; install FFmpeg and verify `{name} -version`"
        )
    return found


def parse_timecode(value: str | float | int) -> float:
    """Parse seconds or `[HH:]MM:SS(.mmm)` timecode into non-negative float seconds."""
    if isinstance(value, (int, float)):
        result = float(value)
    else:
        raw = str(value).strip()
        if not raw:
            raise VideoOpsError("Empty timecode")
        try:
            result = float(raw)
        except ValueError as exc:
            match = TIMECODE_RE.match(raw)
            if not match:
                raise VideoOpsError(f"Invalid timecode: {raw!r}") from exc
            hours = int(match.group("hours") or 0)
            minutes = int(match.group("minutes"))
            seconds = float(match.group("seconds"))
            if minutes >= 60 or seconds >= 60:
                raise VideoOpsError(f"Timecode minutes/seconds must be < 60: {raw!r}")
            result = hours * 3600 + minutes * 60 + seconds
    if not math.isfinite(result) or result < 0:
        raise VideoOpsError(f"Timecode must be finite and >= 0: {value!r}")
    return round(result, 6)


def format_timecode(seconds: float) -> str:
    """Format non-negative seconds as `HH:MM:SS.mmm`."""
    total_ms = round(max(0.0, seconds) * 1000)
    hours, rem_ms = divmod(total_ms, 3_600_000)
    minutes, rem_ms = divmod(rem_ms, 60_000)
    secs, millis = divmod(rem_ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def parse_rate(rate_str: str | None) -> float | None:
    """Convert FFprobe fraction strings like `30000/1001` into a positive float."""
    if not rate_str or rate_str in {"0/0", "N/A"}:
        return None
    try:
        value = float(Fraction(rate_str))
    except (ValueError, ZeroDivisionError):
        return None
    return round(value, 4) if value > 0 else None


def even_dimension(value: int) -> int:
    """Clamp dimension to a positive even integer >= 2 for yuv420p encoding."""
    if value < 2:
        raise VideoOpsError(f"Video dimension must be >= 2, got {value}")
    return value if value % 2 == 0 else value - 1


def ensure_input_file(path_str: str) -> Path:
    """Verify an existing readable media or sidecar file."""
    path = Path(path_str)
    if not path.exists() or not path.is_file():
        raise VideoOpsError(f"Input file not found: {path}")
    return path


def ensure_output_path(
    output_str: str,
    inputs: list[Path] | None = None,
    overwrite: bool = False,
) -> Path:
    """Validate output path and protect inputs/existing files unless `--overwrite` is set."""
    out = Path(output_str)
    out_resolved = out.resolve()
    for src in inputs or []:
        if src.resolve() == out_resolved:
            raise VideoOpsError(f"Refusing to overwrite input file: {src}")
    if out.exists():
        if out.is_dir():
            raise VideoOpsError(f"Output path is a directory: {out}")
        if not overwrite:
            raise VideoOpsError(
                f"Output already exists: {out}. Pass --overwrite or choose a new filename."
            )
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def load_preset(preset_path: str | None) -> dict[str, Any] | None:
    """Load and lightly validate a Video Studio JSON design-system preset."""
    if not preset_path:
        return None
    path = ensure_input_file(preset_path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VideoOpsError(f"Invalid JSON preset {path}: {exc}") from exc
    if not isinstance(data, dict) or not data.get("name"):
        raise VideoOpsError(f"Preset {path} must be a JSON object with a 'name' field")
    return data


def normalize_hex(color: str, default: str = "#FFFFFF") -> str:
    """Validate and uppercase a `#RRGGBB` color token."""
    candidate = (color or default).strip()
    if not HEX_COLOR_RE.match(candidate):
        raise VideoOpsError(f"Invalid #RRGGBB color token: {color!r}")
    return candidate.upper()


def hex_to_ffmpeg_color(color: str) -> str:
    """Convert `#RRGGBB` to FFmpeg `0xRRGGBB` syntax."""
    return "0x" + normalize_hex(color)[1:]


def hex_to_ass_color(color: str, alpha_hex: str = "00") -> str:
    """Convert `#RRGGBB` to ASS `&HAABBGGRR` color syntax."""
    clean = normalize_hex(color)[1:]
    rr, gg, bb = clean[0:2], clean[2:4], clean[4:6]
    return f"&H{alpha_hex.upper()}{bb}{gg}{rr}"


def escape_filter_value(value: str) -> str:
    """Escape filter argument characters (`\\`, `:`, `'`, `,`, `[`, `]`) safely."""
    escaped = value.replace("\\", "\\\\")
    for ch in (":", "'", ",", "[", "]"):
        escaped = escaped.replace(ch, f"\\{ch}")
    return escaped


def run_subprocess(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run FFmpeg/FFprobe command without a shell and raise VideoOpsError on failure."""
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = " | ".join(detail[-6:]) if detail else f"exit code {proc.returncode}"
        raise VideoOpsError(f"Command failed ({cmd[0]}): {tail}")
    return proc


def probe_media(path: Path, full: bool = False) -> dict[str, Any]:
    """Probe streams and container metadata with ffprobe."""
    ffprobe = require_binary("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = run_subprocess(cmd)
    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise VideoOpsError(f"Could not parse ffprobe output for {path}: {exc}") from exc

    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration_raw = fmt.get("duration") or (video_stream or {}).get("duration")
    duration = round(float(duration_raw), 6) if duration_raw else 0.0

    video_info = None
    if video_stream:
        width = int(video_stream.get("width") or 0)
        height = int(video_stream.get("height") or 0)
        gcd = math.gcd(width, height) if width > 0 and height > 0 else 1
        video_info = {
            "codec": video_stream.get("codec_name"),
            "width": width,
            "height": height,
            "aspectRatio": f"{width // gcd}:{height // gcd}" if width and height else None,
            "rFrameRate": video_stream.get("r_frame_rate"),
            "avgFrameRate": video_stream.get("avg_frame_rate"),
            "fps": parse_rate(video_stream.get("r_frame_rate"))
            or parse_rate(video_stream.get("avg_frame_rate")),
            "pixFmt": video_stream.get("pix_fmt"),
        }

    audio_info = None
    if audio_stream:
        audio_info = {
            "codec": audio_stream.get("codec_name"),
            "sampleRate": int(audio_stream["sample_rate"])
            if audio_stream.get("sample_rate")
            else None,
            "channels": int(audio_stream["channels"]) if audio_stream.get("channels") else None,
            "channelLayout": audio_stream.get("channel_layout"),
        }

    report: dict[str, Any] = {
        "input": str(path),
        "format": fmt.get("format_name"),
        "durationSeconds": duration,
        "sizeBytes": int(fmt["size"]) if fmt.get("size") else path.stat().st_size,
        "bitRate": int(fmt["bit_rate"]) if fmt.get("bit_rate") else None,
        "video": video_info,
        "audio": audio_info,
    }
    if full:
        report["raw"] = raw
    return report


def resolve_canvas(
    aspect: str | None,
    width: int | None,
    height: int | None,
    preset: dict[str, Any] | None,
) -> tuple[int, int]:
    """Resolve output width/height from CLI flags or preset canvas tokens."""
    if width is not None or height is not None:
        if width is None or height is None:
            raise VideoOpsError("Specify both --width and --height together")
        return even_dimension(width), even_dimension(height)
    if aspect:
        if aspect not in ASPECT_PRESETS:
            supported = ", ".join(ASPECT_PRESETS)
            raise VideoOpsError(f"Unsupported --aspect {aspect!r}; choose from {supported}")
        return ASPECT_PRESETS[aspect]
    if preset and isinstance(preset.get("canvas"), dict):
        canvas = preset["canvas"]
        w = int(canvas.get("width") or 1920)
        h = int(canvas.get("height") or 1080)
        return even_dimension(w), even_dimension(h)
    raise VideoOpsError("Specify --aspect, --width/--height, or --preset with canvas tokens")


def build_reframe_filter(
    mode: str,
    width: int,
    height: int,
    focus_x: float,
    focus_y: float,
    pad_color: str,
) -> tuple[str, bool]:
    """Return `(filter_expr, is_complex)` for `crop`, `blur-fill`, or `pad`."""
    if not (0.0 <= focus_x <= 1.0 and 0.0 <= focus_y <= 1.0):
        raise VideoOpsError("--focus-x and --focus-y must be between 0.0 and 1.0")
    if mode == "crop":
        expr = (
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:'round((iw-{width})*{focus_x:.4f})'"
            f":'round((ih-{height})*{focus_y:.4f})',"
            "setsar=1,format=yuv420p"
        )
        return expr, False
    if mode == "pad":
        ff_bg = hex_to_ffmpeg_color(pad_color)
        expr = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={ff_bg},"
            "setsar=1,format=yuv420p"
        )
        return expr, False
    if mode == "blur-fill":
        expr = (
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=24:4,eq=brightness=-0.12[bg];"
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]"
        )
        return expr, True
    raise VideoOpsError(f"Unsupported reframe mode: {mode!r}")


def build_ass_force_style(
    preset: dict[str, Any] | None,
    position: str,
    video_height: int,
) -> str:
    """Convert preset color/type/caption tokens into ASS `force_style` options."""
    alignment_map = {"bottom-safe": 2, "center": 5, "top": 8}
    if position not in alignment_map:
        raise VideoOpsError(f"Unsupported caption position: {position!r}")

    fg = "#F8FAFC"
    bg = "#0D1117"
    font_name = "Sans"
    font_size = max(18, round(video_height * 0.042))
    margin_v = max(24, round(video_height * 0.06))
    border_style = 1
    outline = 2
    shadow = 1
    bold = 1

    if preset:
        colors = preset.get("colors") or {}
        typography = preset.get("typography") or {}
        scale = typography.get("scale") or {}
        layout = preset.get("layout") or {}
        captions = preset.get("captions") or {}
        canvas = preset.get("canvas") or {}

        fg = colors.get("foreground", fg)
        bg = colors.get("surface") or colors.get("background") or bg
        raw_font = typography.get("body") or typography.get("display") or font_name
        font_name = str(raw_font).split(",")[0].strip()

        preset_h = int(canvas.get("height") or video_height)
        ratio = video_height / max(preset_h, 1)
        if isinstance(scale.get("caption"), (int, float)):
            # Map canvas pixel scale (~24-48px at 1080/1920) cleanly to libass script points.
            font_size = max(14, round(float(scale["caption"]) * ratio * 0.65))
        if isinstance(layout.get("safeMargin"), (int, float)):
            margin_v = max(18, round(float(layout["safeMargin"]) * ratio * 0.5))

        bg_mode = str(captions.get("background", "")).lower()
        if any(tag in bg_mode for tag in ("solid", "pill", "box")):
            border_style = 3
            outline = 8
            shadow = 0

    parts = [
        f"Fontname={font_name}",
        f"Fontsize={font_size}",
        f"Bold={bold}",
        f"PrimaryColour={hex_to_ass_color(fg, '00')}",
        f"OutlineColour={hex_to_ass_color(bg, '20')}",
        f"BackColour={hex_to_ass_color(bg, '30')}",
        f"BorderStyle={border_style}",
        f"Outline={outline}",
        f"Shadow={shadow}",
        f"Alignment={alignment_map[position]}",
        f"MarginV={margin_v}",
    ]
    return ",".join(parts)


def run_trim(args: argparse.Namespace) -> dict[str, Any]:
    """Cut a segment `[start, end]` using stream copy by default or frame-accurate encode."""
    src = ensure_input_file(args.input)
    out = ensure_output_path(args.output, [src], args.overwrite)
    ffmpeg = require_binary("ffmpeg")
    info = probe_media(src)
    media_duration = float(info["durationSeconds"] or 0.0)

    start_s = parse_timecode(args.start)
    if args.end is not None and args.duration is not None:
        raise VideoOpsError("Specify either --end or --duration, not both")
    if args.duration is not None:
        dur_s = parse_timecode(args.duration)
        if dur_s <= 0:
            raise VideoOpsError("--duration must be > 0")
        end_s = round(start_s + dur_s, 6)
    elif args.end is not None:
        end_s = parse_timecode(args.end)
    else:
        if media_duration <= 0:
            raise VideoOpsError("Could not determine media duration; specify --end or --duration")
        end_s = media_duration

    if end_s <= start_s:
        raise VideoOpsError(f"Trim end ({end_s}s) must be greater than start ({start_s}s)")
    if media_duration > 0 and start_s >= media_duration:
        raise VideoOpsError(f"Trim start ({start_s}s) >= media duration ({media_duration}s)")

    cmd = [ffmpeg, "-y", "-ss", f"{start_s:.6f}", "-to", f"{end_s:.6f}", "-i", str(src)]
    if args.accurate:
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                args.preset,
                "-crf",
                str(args.crf),
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
            ]
        )
        mode = "accurate"
    else:
        cmd.extend(["-c", "copy", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart"])
        mode = "stream-copy"
    cmd.append(str(out))
    run_subprocess(cmd)

    out_info = probe_media(out)
    return {
        "operation": "trim",
        "mode": mode,
        "input": str(src),
        "output": str(out),
        "startSeconds": start_s,
        "endSeconds": end_s,
        "durationSeconds": out_info["durationSeconds"],
        "keyframeNote": None
        if args.accurate
        else "Stream-copy aligns cuts to nearest keyframes; pass --accurate for exact frames.",
    }


def run_reframe(args: argparse.Namespace) -> dict[str, Any]:
    """Reframe a video to target dimensions/aspect using crop, blur-fill, or pad."""
    src = ensure_input_file(args.input)
    out = ensure_output_path(args.output, [src], args.overwrite)
    ffmpeg = require_binary("ffmpeg")
    preset = load_preset(args.preset)
    width, height = resolve_canvas(args.aspect, args.width, args.height, preset)
    pad_color = (preset or {}).get("colors", {}).get("background", "#0D1117")
    filter_expr, is_complex = build_reframe_filter(
        args.mode,
        width,
        height,
        args.focus_x,
        args.focus_y,
        pad_color,
    )
    src_info = probe_media(src)
    has_audio = src_info.get("audio") is not None

    cmd = [ffmpeg, "-y", "-i", str(src)]
    if is_complex:
        cmd.extend(["-filter_complex", filter_expr, "-map", "[v]"])
        if has_audio:
            cmd.extend(["-map", "0:a?"])
    else:
        cmd.extend(["-vf", filter_expr])

    cmd.extend(["-c:v", "libx264", "-preset", args.encode_preset, "-crf", str(args.crf)])
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(out)])
    run_subprocess(cmd)

    out_info = probe_media(out)
    return {
        "operation": "reframe",
        "mode": args.mode,
        "preset": preset["name"] if preset else None,
        "input": str(src),
        "output": str(out),
        "targetCanvas": {"width": width, "height": height},
        "video": out_info["video"],
        "durationSeconds": out_info["durationSeconds"],
    }


def run_caption(args: argparse.Namespace) -> dict[str, Any]:
    """Burn `.srt` or `.ass` captions into a video using preset design tokens."""
    src = ensure_input_file(args.input)
    sub = ensure_input_file(args.subtitles)
    out = ensure_output_path(args.output, [src, sub], args.overwrite)
    ffmpeg = require_binary("ffmpeg")
    preset = load_preset(args.preset)
    src_info = probe_media(src)
    if not src_info.get("video"):
        raise VideoOpsError(f"Input has no video stream: {src}")

    height = int(src_info["video"].get("height") or 1080)
    force_style = build_ass_force_style(preset, args.position, height)
    has_audio = src_info.get("audio") is not None

    with tempfile.TemporaryDirectory(prefix="video-studio-subs-") as tmpdir:
        safe_sub = Path(tmpdir) / f"captions{sub.suffix.lower() or '.srt'}"
        shutil.copy2(sub, safe_sub)
        if sub.suffix.lower() == ".ass" and preset is None:
            vf = f"ass={escape_filter_value(safe_sub.name)}"
        else:
            vf = f"subtitles={escape_filter_value(safe_sub.name)}:force_style='{force_style}'"
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(src.resolve()),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            args.encode_preset,
            "-crf",
            str(args.crf),
            "-pix_fmt",
            "yuv420p",
        ]
        if has_audio:
            cmd.extend(["-c:a", "copy"])
        else:
            cmd.append("-an")
        cmd.extend(["-movflags", "+faststart", str(out.resolve())])
        run_subprocess(cmd, cwd=Path(tmpdir))

    out_info = probe_media(out)
    return {
        "operation": "caption",
        "preset": preset["name"] if preset else None,
        "position": args.position,
        "input": str(src),
        "subtitles": str(sub),
        "output": str(out),
        "durationSeconds": out_info["durationSeconds"],
    }


def run_proxy(args: argparse.Namespace) -> dict[str, Any]:
    """Generate a fast lightweight editing proxy scaled cleanly to `--width`."""
    src = ensure_input_file(args.input)
    out = ensure_output_path(args.output, [src], args.overwrite)
    ffmpeg = require_binary("ffmpeg")
    target_w = even_dimension(args.width)
    src_info = probe_media(src)
    has_audio = src_info.get("audio") is not None

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(src),
        "-vf",
        f"scale='min({target_w},iw)':-2,setsar=1,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        str(args.crf),
    ]
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "128k"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(out)])
    run_subprocess(cmd)

    out_info = probe_media(out)
    return {
        "operation": "proxy",
        "input": str(src),
        "output": str(out),
        "video": out_info["video"],
        "sizeBytes": out_info["sizeBytes"],
    }


def compute_sample_timestamps(start: float, end: float, count: int) -> list[float]:
    """Return `count` evenly spaced frame timestamps strictly inside `[start, end)`."""
    if count <= 0:
        raise VideoOpsError("Frame count must be >= 1")
    span = max(end - start, 0.001)
    if count == 1:
        return [round(start + span * 0.5, 4)]
    step = span / count
    return [round(start + step * (idx + 0.5), 4) for idx in range(count)]


def run_contact_sheet(args: argparse.Namespace) -> dict[str, Any]:
    """Render an evenly sampled `cols x rows` contact sheet image from a video."""
    src = ensure_input_file(args.input)
    out = ensure_output_path(args.output, [src], args.overwrite)
    ffmpeg = require_binary("ffmpeg")
    if args.cols < 1 or args.rows < 1:
        raise VideoOpsError("--cols and --rows must be >= 1")
    tile_w = even_dimension(args.width)
    info = probe_media(src)
    duration = float(info["durationSeconds"] or 0.0)
    if duration <= 0:
        raise VideoOpsError(f"Could not determine duration for {src}")

    start_s = parse_timecode(args.start)
    end_s = parse_timecode(args.end) if args.end is not None else duration
    end_s = min(end_s, duration)
    if end_s <= start_s:
        raise VideoOpsError(f"Window end ({end_s}s) must exceed start ({start_s}s)")

    count = args.cols * args.rows
    timestamps = compute_sample_timestamps(start_s, end_s, count)
    bg_hex = hex_to_ffmpeg_color(args.bg)

    cmd = [ffmpeg, "-y"]
    for ts in timestamps:
        cmd.extend(["-ss", f"{ts:.4f}", "-i", str(src)])

    chains = []
    labels = []
    for idx in range(count):
        label = f"v{idx}"
        labels.append(f"[{label}]")
        chains.append(
            f"[{idx}:v]trim=end_frame=1,setpts=PTS-STARTPTS,scale={tile_w}:-2,setsar=1[{label}]"
        )
    concat_part = (
        f"{''.join(labels)}concat=n={count}:v=1:a=0,"
        f"tile={args.cols}x{args.rows}:padding={args.padding}:margin={args.padding}"
        f":color={bg_hex}[sheet]"
    )
    filter_complex = ";".join([*chains, concat_part])
    cmd.extend(["-filter_complex", filter_complex, "-map", "[sheet]", "-frames:v", "1", str(out)])
    run_subprocess(cmd)

    return {
        "operation": "contact-sheet",
        "input": str(src),
        "output": str(out),
        "columns": args.cols,
        "rows": args.rows,
        "tileWidth": tile_w,
        "timestamps": timestamps,
    }


def extract_loudnorm_metrics(stderr_text: str) -> dict[str, float] | None:
    """Parse FFmpeg `loudnorm=print_format=json` block from stderr."""
    match = re.search(r"\{\s*\"input_i\"\s*:.*?\}", stderr_text, re.DOTALL)
    if not match:
        return None
    data = json.loads(match.group(0))
    return {
        "integratedLufs": float(data["input_i"]),
        "truePeakDb": float(data["input_tp"]),
        "lra": float(data["input_lra"]),
        "threshold": float(data["input_thresh"]),
    }


def run_qc(args: argparse.Namespace) -> dict[str, Any]:
    """Inspect stream decode integrity, geometry, and loudness against delivery gates."""
    src = ensure_input_file(args.input)
    ffmpeg = require_binary("ffmpeg")
    info = probe_media(src)
    failures: list[str] = []
    warnings: list[str] = []

    video = info.get("video")
    audio = info.get("audio")
    if not video:
        failures.append("Missing video stream")
    else:
        if args.min_width and (video.get("width") or 0) < args.min_width:
            failures.append(f"Video width {video.get('width')} < min-width {args.min_width}")
        if args.min_height and (video.get("height") or 0) < args.min_height:
            failures.append(f"Video height {video.get('height')} < min-height {args.min_height}")

    if args.require_audio and not audio:
        failures.append("Missing required audio stream")

    decode_proc = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(src), "-f", "null", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    decode_errors = [line for line in decode_proc.stderr.splitlines() if line.strip()]
    if decode_proc.returncode != 0 or decode_errors:
        failures.append(f"Decode scan reported errors: {' | '.join(decode_errors[:4]) or 'failed'}")

    loudness = None
    if audio:
        ln_proc = run_subprocess(
            [
                ffmpeg,
                "-i",
                str(src),
                "-af",
                f"loudnorm=I={args.target_lufs}:TP={args.max_peak}:LRA=11:print_format=json",
                "-f",
                "null",
                "-",
            ]
        )
        loudness = extract_loudnorm_metrics(ln_proc.stderr)
        if loudness:
            if loudness["truePeakDb"] > args.max_peak:
                failures.append(
                    f"True peak {loudness['truePeakDb']:.2f} dBTP exceeds max {args.max_peak:.2f}"
                )
            delta = abs(loudness["integratedLufs"] - args.target_lufs)
            if delta > args.lufs_tolerance:
                msg = (
                    f"Integrated loudness {loudness['integratedLufs']:.2f} LUFS differs "
                    f"from target {args.target_lufs:.2f} by {delta:.2f} LU"
                )
                if args.strict_loudness:
                    failures.append(msg)
                else:
                    warnings.append(msg)

    report = {
        "operation": "qc",
        "passed": len(failures) == 0,
        "input": str(src),
        "durationSeconds": info["durationSeconds"],
        "video": video,
        "audio": audio,
        "loudness": loudness,
        "warnings": warnings,
        "failures": failures,
    }
    if failures and not args.allow_fail:
        raise VideoOpsError(json.dumps(report, indent=2))
    return report


OVERLAY_POSITIONS: dict[str, tuple[str, str]] = {
    "top-left": ("{m}", "{m}"),
    "top-right": ("W-w-{m}", "{m}"),
    "bottom-left": ("{m}", "H-h-{m}"),
    "bottom-right": ("W-w-{m}", "H-h-{m}"),
    "center": ("(W-w)/2", "(H-h)/2"),
}


def run_overlay(args: argparse.Namespace) -> dict[str, Any]:
    """Composite a meme cutaway, PiP reaction, or chroma-keyed overlay onto a base video."""
    ffmpeg = require_binary("ffmpeg")
    base = ensure_input_file(args.base)
    over = ensure_input_file(args.overlay)
    out = ensure_output_path(args.output, inputs=[base, over], overwrite=args.overwrite)

    base_info = probe_media(base)
    over_info = probe_media(over)
    if not base_info.get("video") or not over_info.get("video"):
        raise VideoOpsError("Both base and overlay inputs must contain a video stream")

    base_w = even_dimension(int(base_info["video"]["width"]))
    base_h = even_dimension(int(base_info["video"]["height"]))
    start = parse_timecode(args.start)
    max_over_dur = float(over_info.get("durationSeconds") or 0.0)
    clip_dur = parse_timecode(args.duration) if args.duration is not None else max_over_dur
    if clip_dur <= 0:
        raise VideoOpsError("Overlay duration must be > 0 seconds")
    if max_over_dur > 0:
        clip_dur = min(clip_dur, max_over_dur)
    end = round(start + clip_dur, 6)

    scale_frac = float(args.scale)
    if not (0.05 <= scale_frac <= 1.0):
        raise VideoOpsError(f"--scale must be between 0.05 and 1.0, got {scale_frac}")
    margin = max(0, int(args.margin))

    v_steps = [f"trim=start=0:duration={clip_dur:.6f}", f"setpts=PTS-STARTPTS+{start:.6f}/TB"]
    if args.mode == "cutaway":
        v_steps.extend([
            f"scale={base_w}:{base_h}:force_original_aspect_ratio=decrease",
            f"pad={base_w}:{base_h}:(ow-iw)/2:(oh-ih)/2:color=black",
            "setsar=1",
        ])
        pos_x, pos_y = "0", "0"
    else:
        target_w = even_dimension(max(16, int(round(base_w * scale_frac))))
        v_steps.extend([f"scale={target_w}:-2", "setsar=1"])
        if args.mode == "chroma":
            chroma_hex = hex_to_ffmpeg_color(args.chroma_color)
            v_steps.append(
                f"format=rgba,chromakey=color={chroma_hex}:similarity={args.similarity:.3f}:blend={args.blend:.3f}"
            )
        px_tmpl, py_tmpl = OVERLAY_POSITIONS[args.position]
        pos_x = px_tmpl.format(m=margin)
        pos_y = py_tmpl.format(m=margin)

    graph = [
        f"[0:v]setpts=PTS-STARTPTS[basev]",
        f"[1:v]{','.join(v_steps)}[ovv]",
        f"[basev][ovv]overlay=x={pos_x}:y={pos_y}:enable='between(t\\,{start:.6f}\\,{end:.6f})':eof_action=pass,format=yuv420p[vout]",
    ]

    cmd = [ffmpeg, "-y" if args.overwrite else "-n", "-i", str(base), "-i", str(over)]
    has_base_a = base_info.get("audio") is not None
    has_over_a = over_info.get("audio") is not None
    audio_mode = args.audio_mode

    maps = ["-map", "[vout]"]
    audio_out_mode = "none"
    if has_base_a or (has_over_a and audio_mode != "keep-base"):
        sr = (base_info.get("audio") or {}).get("sampleRate") or 48000
        dur = float(base_info.get("durationSeconds") or end)
        delay_ms = int(round(start * 1000))
        if audio_mode == "keep-base" or not has_over_a:
            if has_base_a:
                maps += ["-map", "0:a"]
                audio_out_mode = "copy-or-reencode-base"
        elif not has_base_a:
            graph.append(
                f"[1:a]atrim=start=0:duration={clip_dur:.6f},asetpts=PTS-STARTPTS,"
                f"aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={args.overlay_gain_db}dB,adelay={delay_ms}|{delay_ms},apad=whole_dur={dur:.6f}[aout]"
            )
            maps += ["-map", "[aout]"]
            audio_out_mode = "overlay-only"
        else:
            duck_gain = 0.0 if audio_mode == "replace" else 10 ** (args.base_duck_db / 20.0)
            base_expr = f"if(between(t\\,{start:.6f}\\,{end:.6f})\\,{duck_gain:.6f}\\,1.0)"
            graph.append(
                f"[0:a]aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume='{base_expr}':eval=frame[ba]"
            )
            graph.append(
                f"[1:a]atrim=start=0:duration={clip_dur:.6f},asetpts=PTS-STARTPTS,"
                f"aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"volume={args.overlay_gain_db}dB,adelay={delay_ms}|{delay_ms},apad=whole_dur={dur:.6f}[oa]"
            )
            graph.append("[ba][oa]amix=inputs=2:duration=first:normalize=0[aout]")
            maps += ["-map", "[aout]"]
            audio_out_mode = audio_mode

    cmd += [
        "-filter_complex", ";".join(graph),
        *maps,
        "-c:v", "libx264", "-preset", args.encode_preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p",
    ]
    if "-map" in maps and "[aout]" in maps:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    elif has_base_a and audio_out_mode == "copy-or-reencode-base":
        cmd += ["-c:a", "copy"]
    cmd += ["-movflags", "+faststart", str(out)]
    run_subprocess(cmd)
    return {
        "operation": "overlay",
        "mode": args.mode,
        "base": str(base),
        "overlay": str(over),
        "output": str(out),
        "window": {"start": start, "end": end, "duration": round(clip_dur, 6)},
        "audioMode": audio_out_mode,
        "result": probe_media(out),
    }


def run_concat(args: argparse.Namespace) -> dict[str, Any]:
    """Concatenate multiple clips cleanly onto a unified resolution, frame rate, and audio track."""
    ffmpeg = require_binary("ffmpeg")
    if len(args.inputs) < 2:
        raise VideoOpsError("concat requires at least 2 input video files")
    inputs = [ensure_input_file(p) for p in args.inputs]
    out = ensure_output_path(args.output, inputs=inputs, overwrite=args.overwrite)
    preset = load_preset(args.preset)
    probes = [probe_media(p) for p in inputs]
    for path, info in zip(inputs, probes):
        if not info.get("video"):
            raise VideoOpsError(f"Input lacks a video stream: {path}")

    first_v = probes[0]["video"]
    if args.aspect or args.width is not None or args.height is not None or preset is not None:
        target_w, target_h = resolve_canvas(args.aspect, args.width, args.height, preset)
    else:
        target_w = even_dimension(int(first_v["width"]))
        target_h = even_dimension(int(first_v["height"]))

    fps = float(args.fps or (preset or {}).get("canvas", {}).get("fps") or first_v.get("fps") or 30.0)
    any_audio = any(info.get("audio") is not None for info in probes)
    sr = 48000

    cmd = [ffmpeg, "-y" if args.overwrite else "-n"]
    for p in inputs:
        cmd += ["-i", str(p)]

    graph: list[str] = []
    concat_inputs: list[str] = []
    for idx, info in enumerate(probes):
        graph.append(
            f"[{idx}:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
            f"fps={fps:.4f},format=yuv420p[v{idx}]"
        )
        concat_inputs.append(f"[v{idx}]")
        if any_audio:
            dur = max(0.05, float(info.get("durationSeconds") or 0.1))
            if info.get("audio") is not None:
                graph.append(
                    f"[{idx}:a]aresample={sr},aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]"
                )
            else:
                graph.append(
                    f"aevalsrc=0|0:s={sr}:c=stereo:d={dur:.6f}[a{idx}]"
                )
            concat_inputs.append(f"[a{idx}]")

    a_count = 1 if any_audio else 0
    graph.append("".join(concat_inputs) + f"concat=n={len(inputs)}:v=1:a={a_count}" + ("[vout][aout]" if any_audio else "[vout]"))
    cmd += ["-filter_complex", ";".join(graph), "-map", "[vout]"]
    if any_audio:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", args.encode_preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    run_subprocess(cmd)
    return {
        "operation": "concat",
        "inputs": [str(p) for p in inputs],
        "output": str(out),
        "canvas": {"width": target_w, "height": target_h, "fps": fps},
        "result": probe_media(out),
    }


SILENCE_START_RE = re.compile(r"silence_start:\s*(-?[0-9]+(?:\.[0-9]+)?)")
SILENCE_END_RE = re.compile(r"silence_end:\s*(-?[0-9]+(?:\.[0-9]+)?)")
SCENE_TIME_RE = re.compile(r"pts_time:\s*([0-9]+(?:\.[0-9]+)?)")
SAFE_RELATIVE_RE = re.compile(r"^[A-Za-z]:/")


def parse_silence_events(stderr: str) -> list[tuple[float, float]]:
    """Parse FFmpeg `silencedetect` stderr into `[start, end]` silence ranges."""
    starts: list[float] = []
    ranges: list[tuple[float, float]] = []
    for line in stderr.splitlines():
        start_match = SILENCE_START_RE.search(line)
        if start_match:
            starts.append(max(0.0, float(start_match.group(1))))
            continue
        end_match = SILENCE_END_RE.search(line)
        if end_match and starts:
            start = starts.pop(0)
            end = max(start, float(end_match.group(1)))
            ranges.append((round(start, 6), round(end, 6)))
    return ranges


def keep_ranges_from_silence(
    silences: list[tuple[float, float]],
    duration: float,
    margin: float,
    min_keep: float = 0.05,
) -> list[tuple[float, float]]:
    """Invert silence ranges into keep windows, padding each cut by `margin` seconds."""
    if duration <= 0:
        raise VideoOpsError("Could not determine media duration for silence removal")
    if margin < 0:
        raise VideoOpsError("--margin must be >= 0")
    cuts: list[tuple[float, float]] = []
    for start, end in silences:
        cut_start = min(duration, max(0.0, start + margin))
        cut_end = min(duration, max(0.0, end - margin))
        if cut_end - cut_start >= min_keep:
            cuts.append((cut_start, cut_end))
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for cut_start, cut_end in cuts:
        if cut_start - cursor >= min_keep:
            keep.append((round(cursor, 6), round(cut_start, 6)))
        cursor = max(cursor, cut_end)
    if duration - cursor >= min_keep:
        keep.append((round(cursor, 6), round(duration, 6)))
    return keep


def parse_scene_times(stderr: str, min_gap: float = 0.4) -> list[float]:
    """Collect unique scene-change timestamps from FFmpeg `showinfo` output."""
    times: list[float] = []
    for line in stderr.splitlines():
        if "showinfo" not in line:
            continue
        match = SCENE_TIME_RE.search(line)
        if not match:
            continue
        value = float(match.group(1))
        if not times or value - times[-1] >= min_gap:
            times.append(round(value, 6))
    return times


def scene_ranges(times: list[float], duration: float, min_duration: float = 0.12) -> list[tuple[float, float]]:
    """Turn scene-change timestamps into contiguous `[start, end]` clip ranges."""
    if duration <= 0:
        raise VideoOpsError("Could not determine media duration for scene split")
    bounds = [0.0]
    for stamp in times:
        if min_duration <= stamp <= duration - min_duration:
            if stamp - bounds[-1] >= min_duration:
                bounds.append(stamp)
    bounds.append(duration)
    ranges: list[tuple[float, float]] = []
    for start, end in zip(bounds, bounds[1:]):
        if end - start >= min_duration:
            ranges.append((round(start, 6), round(end, 6)))
    return ranges or [(0.0, round(duration, 6))]


def atempo_chain(speed: float) -> str:
    """Build an FFmpeg `atempo` chain; each stage must stay inside 0.5–2.0."""
    if not math.isfinite(speed) or speed <= 0:
        raise VideoOpsError("--speed must be a positive finite number")
    if abs(speed - 1.0) < 1e-6:
        return "anull"
    filters: list[str] = []
    remaining = speed
    while remaining > 2.0 + 1e-9:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5 - 1e-9:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:.6f}")
    return ",".join(filters)


def detect_silence(
    src: Path,
    noise_db: float,
    min_silence: float,
) -> list[tuple[float, float]]:
    """Run FFmpeg silencedetect and return silence ranges."""
    ffmpeg = require_binary("ffmpeg")
    if min_silence <= 0:
        raise VideoOpsError("--min-silence must be > 0")
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(src),
            "-af",
            f"silencedetect=noise={noise_db:.2f}dB:d={min_silence:.3f}",
            "-f",
            "null",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = " | ".join(detail[-6:]) if detail else f"exit code {proc.returncode}"
        raise VideoOpsError(f"silencedetect failed: {tail}")
    return parse_silence_events(proc.stderr or "")


def detect_scene_cuts(src: Path, threshold: float, min_gap: float) -> list[float]:
    """Detect hard cuts with FFmpeg's scene score. No extra Python packages required."""
    ffmpeg = require_binary("ffmpeg")
    if not (0.0 < threshold < 1.0):
        raise VideoOpsError("--threshold must be between 0 and 1")
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-i",
            str(src),
            "-an",
            "-sn",
            "-vf",
            f"select='gt(scene\\,{threshold})',showinfo",
            "-f",
            "null",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = " | ".join(detail[-6:]) if detail else f"exit code {proc.returncode}"
        raise VideoOpsError(f"scene detection failed: {tail}")
    return parse_scene_times(proc.stderr or "", min_gap=min_gap)


def extract_accurate_segment(
    src: Path,
    dest: Path,
    start: float,
    end: float,
    encode_preset: str,
    crf: int,
    has_audio: bool,
) -> None:
    """Write a frame-accurate `[start, end]` segment to `dest`."""
    ffmpeg = require_binary("ffmpeg")
    duration = max(0.04, end - start)
    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{start:.6f}",
        "-i",
        str(src),
        "-t",
        f"{duration:.6f}",
        "-c:v",
        "libx264",
        "-preset",
        encode_preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
    ]
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(dest)])
    run_subprocess(cmd)


def concat_compatible_clips(
    inputs: list[Path],
    output: Path,
    encode_preset: str,
    crf: int,
) -> dict[str, Any]:
    """Join already-trimmed clips, scaling to the first clip's canvas."""
    if len(inputs) < 1:
        raise VideoOpsError("Need at least one clip to assemble")
    if len(inputs) == 1:
        shutil.copy2(inputs[0], output)
        return probe_media(output)
    ns = argparse.Namespace(
        inputs=[str(path) for path in inputs],
        output=str(output),
        aspect=None,
        width=None,
        height=None,
        preset=None,
        fps=None,
        encode_preset=encode_preset,
        crf=crf,
        overwrite=True,
    )
    first = probe_media(inputs[0])
    video = first.get("video") or {}
    ns.width = int(video.get("width") or 1280)
    ns.height = int(video.get("height") or 720)
    return run_concat(ns)["result"]


def run_silence(args: argparse.Namespace) -> dict[str, Any]:
    """Detect silence, optionally writing a tightened cut that keeps a short margin."""
    src = ensure_input_file(args.input)
    info = probe_media(src)
    if info.get("audio") is None:
        raise VideoOpsError("Silence detection requires an audio stream")
    duration = float(info["durationSeconds"] or 0.0)
    silences = detect_silence(src, args.noise_db, args.min_silence)
    keep = keep_ranges_from_silence(silences, duration, args.margin)
    report: dict[str, Any] = {
        "operation": "silence",
        "input": str(src),
        "durationSeconds": duration,
        "noiseDb": args.noise_db,
        "minSilenceSeconds": args.min_silence,
        "marginSeconds": args.margin,
        "silences": [{"start": start, "end": end} for start, end in silences],
        "keep": [{"start": start, "end": end} for start, end in keep],
        "removedSeconds": round(max(0.0, duration - sum(end - start for start, end in keep)), 6),
        "applied": False,
    }
    if not args.output:
        return report
    out = ensure_output_path(args.output, [src], args.overwrite)
    if not keep:
        raise VideoOpsError("Silence removal would delete the entire clip; lower --min-silence or raise --margin")
    with tempfile.TemporaryDirectory(prefix="video-studio-silence-") as tmpdir:
        segments: list[Path] = []
        for index, (start, end) in enumerate(keep, 1):
            segment = Path(tmpdir) / f"keep-{index:03d}.mp4"
            extract_accurate_segment(
                src, segment, start, end, args.encode_preset, args.crf, True
            )
            segments.append(segment)
        concat_compatible_clips(segments, out, args.encode_preset, args.crf)
    out_info = probe_media(out)
    report.update(
        {
            "applied": True,
            "output": str(out),
            "result": out_info,
        }
    )
    return report


def run_scenes(args: argparse.Namespace) -> dict[str, Any]:
    """Detect scene changes and optionally split the source into per-scene clips."""
    src = ensure_input_file(args.input)
    info = probe_media(src)
    if not info.get("video"):
        raise VideoOpsError(f"Input has no video stream: {src}")
    duration = float(info["durationSeconds"] or 0.0)
    cuts = detect_scene_cuts(src, args.threshold, args.min_gap)
    ranges = scene_ranges(cuts, duration)
    report: dict[str, Any] = {
        "operation": "scenes",
        "input": str(src),
        "threshold": args.threshold,
        "durationSeconds": duration,
        "cuts": cuts,
        "scenes": [
            {"index": index, "start": start, "end": end, "duration": round(end - start, 6)}
            for index, (start, end) in enumerate(ranges, 1)
        ],
        "split": False,
    }
    if not args.output_dir:
        return report
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    has_audio = info.get("audio") is not None
    for index, (start, end) in enumerate(ranges, 1):
        dest = out_dir / f"scene-{index:03d}.mp4"
        if dest.exists() and not args.overwrite:
            raise VideoOpsError(f"Output already exists: {dest}. Pass --overwrite or choose a new directory.")
        extract_accurate_segment(src, dest, start, end, args.encode_preset, args.crf, has_audio)
        written.append(str(dest))
    report.update({"split": True, "outputDir": str(out_dir), "outputs": written})
    return report


def run_speed(args: argparse.Namespace) -> dict[str, Any]:
    """Change playback speed while keeping audio pitch with an atempo chain."""
    src = ensure_input_file(args.input)
    out = ensure_output_path(args.output, [src], args.overwrite)
    ffmpeg = require_binary("ffmpeg")
    speed = float(args.speed)
    if not math.isfinite(speed) or speed <= 0:
        raise VideoOpsError("--speed must be a positive finite number")
    if speed < 0.25 or speed > 4.0:
        raise VideoOpsError("--speed must be between 0.25 and 4.0")
    info = probe_media(src)
    has_audio = info.get("audio") is not None
    video_filter = f"setpts=PTS/{speed:.6f},format=yuv420p"
    cmd = [ffmpeg, "-y", "-i", str(src), "-vf", video_filter]
    if has_audio:
        cmd.extend(["-af", atempo_chain(speed), "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            args.encode_preset,
            "-crf",
            str(args.crf),
            "-movflags",
            "+faststart",
            str(out),
        ]
    )
    run_subprocess(cmd)
    out_info = probe_media(out)
    return {
        "operation": "speed",
        "input": str(src),
        "output": str(out),
        "speed": speed,
        "durationSeconds": out_info["durationSeconds"],
        "result": out_info,
    }


def _safe_relative_path(path_str: str, label: str) -> Path:
    normalized = path_str.replace("\\", "/")
    path = Path(normalized)
    posix = Path(normalized)
    if path.is_absolute() or ".." in Path(normalized).parts or SAFE_RELATIVE_RE.match(normalized):
        raise VideoOpsError(f"{label} must be a safe relative path: {path_str}")
    if posix.as_posix().startswith("/"):
        raise VideoOpsError(f"{label} must be a safe relative path: {path_str}")
    return Path(normalized)


def load_project_manifest(path: Path) -> dict[str, Any]:
    """Load a Video Studio project manifest and check the fields render-project needs."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VideoOpsError(f"Invalid project JSON {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise VideoOpsError("Project manifest must be a JSON object")
    if data.get("schemaVersion") != "1.0.0":
        raise VideoOpsError("schemaVersion must be 1.0.0")
    sources = data.get("sources")
    tracks = data.get("tracks")
    if not isinstance(sources, list) or not sources:
        raise VideoOpsError("Project must include at least one source")
    if not isinstance(tracks, list) or not tracks:
        raise VideoOpsError("Project must include at least one track")
    source_ids = set()
    for index, source in enumerate(sources):
        if not isinstance(source, dict) or not source.get("id") or not source.get("path"):
            raise VideoOpsError(f"sources[{index}] needs id and path")
        _safe_relative_path(str(source["path"]), f"sources[{index}].path")
        source_ids.add(source["id"])
    video_tracks = [track for track in tracks if isinstance(track, dict) and track.get("type") == "video"]
    if not video_tracks:
        raise VideoOpsError("Project needs a video track to render")
    for track in video_tracks:
        clips = track.get("clips") or []
        if not isinstance(clips, list):
            raise VideoOpsError(f"track {track.get('id')} clips must be an array")
        for clip_index, clip in enumerate(clips):
            if not isinstance(clip, dict):
                raise VideoOpsError(f"track {track.get('id')} clips[{clip_index}] must be an object")
            source_id = clip.get("sourceId")
            if source_id not in source_ids:
                raise VideoOpsError(f"clip references unknown source: {source_id}")
            start = float(clip.get("start", 0))
            end = float(clip.get("end", 0))
            speed = float(clip.get("speed", 1) or 1)
            if end <= start:
                raise VideoOpsError("clip end must be greater than start")
            if speed <= 0:
                raise VideoOpsError("clip speed must be positive")
    return data


def run_render_project(args: argparse.Namespace) -> dict[str, Any]:
    """Render the first video track of a project manifest to a single MP4."""
    manifest_path = ensure_input_file(args.project)
    project = load_project_manifest(manifest_path)
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else manifest_path.parent.resolve()
    sources = {item["id"]: item for item in project["sources"]}
    video_track = next(track for track in project["tracks"] if track.get("type") == "video")
    clips = sorted(video_track.get("clips") or [], key=lambda clip: float(clip.get("timelineStart", 0)))
    if not clips:
        raise VideoOpsError("Video track has no clips to render")

    resolved_inputs: list[Path] = []
    for source in project["sources"]:
        candidate = (workspace / source["path"]).resolve()
        try:
            candidate.relative_to(workspace)
        except ValueError as exc:
            raise VideoOpsError(f"Source path escapes workspace: {source['path']}") from exc
        resolved_inputs.append(ensure_input_file(str(candidate)))

    out = ensure_output_path(args.output, resolved_inputs + [manifest_path], args.overwrite)
    canvas = project.get("canvas") or {}
    width = even_dimension(int(args.width or canvas.get("width") or 1920))
    height = even_dimension(int(args.height or canvas.get("height") or 1080))
    fps = float(args.fps or canvas.get("fps") or 30)

    with tempfile.TemporaryDirectory(prefix="video-studio-render-") as tmpdir:
        rendered: list[Path] = []
        for index, clip in enumerate(clips, 1):
            source_meta = sources[clip["sourceId"]]
            src = (workspace / source_meta["path"]).resolve()
            start = float(clip["start"])
            end = float(clip["end"])
            speed = float(clip.get("speed", 1) or 1)
            trimmed = Path(tmpdir) / f"clip-{index:03d}-trim.mp4"
            info = probe_media(src)
            extract_accurate_segment(
                src,
                trimmed,
                start,
                end,
                args.encode_preset,
                args.crf,
                info.get("audio") is not None,
            )
            current = trimmed
            if abs(speed - 1.0) >= 1e-6:
                sped = Path(tmpdir) / f"clip-{index:03d}-speed.mp4"
                run_speed(
                    argparse.Namespace(
                        input=str(current),
                        output=str(sped),
                        speed=speed,
                        encode_preset=args.encode_preset,
                        crf=args.crf,
                        overwrite=True,
                    )
                )
                current = sped
            framed = Path(tmpdir) / f"clip-{index:03d}.mp4"
            run_reframe(
                argparse.Namespace(
                    input=str(current),
                    output=str(framed),
                    aspect=None,
                    width=width,
                    height=height,
                    mode=args.reframe_mode,
                    preset=None,
                    focus_x=0.5,
                    focus_y=0.5,
                    encode_preset=args.encode_preset,
                    crf=args.crf,
                    overwrite=True,
                )
            )
            rendered.append(framed)
        assembled = Path(tmpdir) / "assembled.mp4"
        concat_compatible_clips(rendered, assembled, args.encode_preset, args.crf)
        current_out = assembled
        captions = project.get("captions") or []
        caption_file = None
        if args.subtitles:
            caption_file = ensure_input_file(args.subtitles)
        elif captions and isinstance(captions[0], dict) and captions[0].get("path"):
            caption_file = (workspace / str(captions[0]["path"])).resolve()
            if caption_file.is_file():
                caption_file = ensure_input_file(str(caption_file))
            else:
                caption_file = None
        if caption_file:
            captioned = Path(tmpdir) / "captioned.mp4"
            preset_path = None
            preset_name = ((project.get("design") or {}).get("preset"))
            if preset_name:
                for candidate in (
                    workspace / "presets" / f"{preset_name}.json",
                    Path(__file__).resolve().parents[3] / "presets" / f"{preset_name}.json",
                ):
                    if candidate.is_file():
                        preset_path = str(candidate)
                        break
            run_caption(
                argparse.Namespace(
                    input=str(current_out),
                    output=str(captioned),
                    subtitles=str(caption_file),
                    preset=preset_path,
                    position="bottom-safe",
                    encode_preset=args.encode_preset,
                    crf=args.crf,
                    overwrite=True,
                )
            )
            current_out = captioned
        shutil.copy2(current_out, out)

    result = probe_media(out)
    return {
        "operation": "render-project",
        "project": str(manifest_path),
        "output": str(out),
        "clipCount": len(clips),
        "canvas": {"width": width, "height": height, "fps": fps},
        "result": result,
    }


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI parser for all `video_ops.py` subcommands."""
    parser = argparse.ArgumentParser(
        description="Structured local FFmpeg editing, framing, caption, proxy, and QC helper."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_probe = sub.add_parser("probe", help="Inspect streams, dimensions, FPS, and container info.")
    p_probe.add_argument("input", help="Input media file")
    p_probe.add_argument("--full", action="store_true", help="Include raw ffprobe payload")

    p_trim = sub.add_parser("trim", help="Cut a clip range cleanly with stream copy or re-encode.")
    p_trim.add_argument("input", help="Input media file")
    p_trim.add_argument("-o", "--output", required=True, help="Output file path")
    p_trim.add_argument("--start", default="0", help="Start timestamp (seconds or HH:MM:SS.mmm)")
    p_trim.add_argument("--end", default=None, help="End timestamp (seconds or HH:MM:SS.mmm)")
    p_trim.add_argument("--duration", default=None, help="Segment duration (mutually exclusive)")
    p_trim.add_argument("--accurate", action="store_true", help="Re-encode for frame accuracy")
    p_trim.add_argument("--preset", default="medium", help="x264 preset when --accurate is set")
    p_trim.add_argument("--crf", type=int, default=18, help="x264 CRF when --accurate is set")
    p_trim.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_reframe = sub.add_parser("reframe", help="Reframe video for 16:9, 9:16, 1:1, 4:5, or preset.")
    p_reframe.add_argument("input", help="Input video file")
    p_reframe.add_argument("-o", "--output", required=True, help="Output video path")
    p_reframe.add_argument("--aspect", choices=list(ASPECT_PRESETS), default=None)
    p_reframe.add_argument("--width", type=int, default=None)
    p_reframe.add_argument("--height", type=int, default=None)
    p_reframe.add_argument(
        "--mode",
        choices=["crop", "blur-fill", "pad"],
        default="crop",
        help="Reframing strategy (default: crop)",
    )
    p_reframe.add_argument("--preset", default=None, help="Optional preset JSON path")
    p_reframe.add_argument("--focus-x", type=float, default=0.5, help="Horizontal crop focal 0..1")
    p_reframe.add_argument("--focus-y", type=float, default=0.5, help="Vertical crop focal 0..1")
    p_reframe.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_reframe.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_reframe.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_cap = sub.add_parser("caption", help="Burn .srt or .ass captions styled from a preset.")
    p_cap.add_argument("input", help="Input video file")
    p_cap.add_argument("-o", "--output", required=True, help="Output video path")
    p_cap.add_argument("--subtitles", required=True, help="Path to .srt or .ass file")
    p_cap.add_argument("--preset", default=None, help="Optional preset JSON path")
    p_cap.add_argument(
        "--position",
        choices=["bottom-safe", "center", "top"],
        default="bottom-safe",
        help="Caption vertical placement",
    )
    p_cap.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_cap.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_cap.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_proxy = sub.add_parser("proxy", help="Create a lightweight proxy video for fast review.")
    p_proxy.add_argument("input", help="Input video file")
    p_proxy.add_argument("-o", "--output", required=True, help="Output proxy file")
    p_proxy.add_argument("--width", type=int, default=960, help="Maximum proxy width")
    p_proxy.add_argument("--crf", type=int, default=26, help="Proxy x264 CRF")
    p_proxy.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_sheet = sub.add_parser("contact-sheet", help="Render an evenly sampled frame grid PNG.")
    p_sheet.add_argument("input", help="Input video file")
    p_sheet.add_argument("-o", "--output", required=True, help="Output image path (.png/.jpg)")
    p_sheet.add_argument("--cols", type=int, default=4, help="Grid columns")
    p_sheet.add_argument("--rows", type=int, default=3, help="Grid rows")
    p_sheet.add_argument("--width", type=int, default=320, help="Each frame tile width")
    p_sheet.add_argument("--start", default="0", help="Start timestamp")
    p_sheet.add_argument("--end", default=None, help="End timestamp")
    p_sheet.add_argument("--padding", type=int, default=8, help="Grid gutter in pixels")
    p_sheet.add_argument("--bg", default="#111318", help="Background hex color")
    p_sheet.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_qc = sub.add_parser("qc", help="Verify stream decode integrity, geometry, and loudness.")
    p_qc.add_argument("input", help="Media file to check")
    p_qc.add_argument("--target-lufs", type=float, default=-14.0, help="Target LUFS integrated")
    p_qc.add_argument("--lufs-tolerance", type=float, default=2.5, help="Warning/fail LU band")
    p_qc.add_argument("--max-peak", type=float, default=-1.0, help="Maximum true peak dBTP")
    p_qc.add_argument("--min-width", type=int, default=0, help="Minimum required video width")
    p_qc.add_argument("--min-height", type=int, default=0, help="Minimum required video height")
    p_qc.add_argument("--require-audio", action="store_true", help="Fail if audio is absent")
    p_qc.add_argument(
        "--strict-loudness",
        action="store_true",
        help="Fail instead of warn when integrated LUFS is outside tolerance",
    )
    p_qc.add_argument(
        "--allow-fail",
        action="store_true",
        help="Exit 0 with structured JSON report even when QC gates fail",
    )

    p_over = sub.add_parser("overlay", help="Composite a cutaway, corner PiP, or chroma-keyed clip onto a base video.")
    p_over.add_argument("base", help="Base video file")
    p_over.add_argument("overlay", help="Overlay / meme / B-roll video file")
    p_over.add_argument("-o", "--output", required=True, help="Output video path")
    p_over.add_argument("--start", default="0", help="Start timestamp on base timeline")
    p_over.add_argument("--duration", default=None, help="Overlay duration limit")
    p_over.add_argument("--mode", choices=["cutaway", "pip", "chroma"], default="cutaway")
    p_over.add_argument("--position", choices=list(OVERLAY_POSITIONS), default="top-right")
    p_over.add_argument("--scale", type=float, default=0.35, help="Overlay width fraction of base width (pip/chroma)")
    p_over.add_argument("--margin", type=int, default=36, help="Corner margin in pixels")
    p_over.add_argument("--chroma-color", default="#00FF00", help="Hex key color for chroma mode")
    p_over.add_argument("--similarity", type=float, default=0.14, help="Chroma similarity tolerance")
    p_over.add_argument("--blend", type=float, default=0.08, help="Chroma edge blend")
    p_over.add_argument("--audio-mode", choices=["mix", "replace", "keep-base"], default="mix")
    p_over.add_argument("--overlay-gain-db", type=float, default=-4.0, help="Overlay gain dB when mixed")
    p_over.add_argument("--base-duck-db", type=float, default=-10.0, help="Base audio attenuation dB during overlay")
    p_over.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_over.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_over.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_cat = sub.add_parser("concat", help="Join clips onto a unified resolution, fps, and stereo audio timeline.")
    p_cat.add_argument("inputs", nargs="+", help="Ordered input video files (>= 2)")
    p_cat.add_argument("-o", "--output", required=True, help="Output video path")
    p_cat.add_argument("--aspect", choices=list(ASPECT_PRESETS), default=None)
    p_cat.add_argument("--width", type=int, default=None)
    p_cat.add_argument("--height", type=int, default=None)
    p_cat.add_argument("--preset", default=None, help="Optional preset JSON path")
    p_cat.add_argument("--fps", type=float, default=None, help="Target FPS (defaults to preset or first clip)")
    p_cat.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_cat.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_cat.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_silence = sub.add_parser("silence", help="Detect silence, or remove it while keeping a short margin.")
    p_silence.add_argument("input", help="Input media file")
    p_silence.add_argument("-o", "--output", default=None, help="Write a tightened cut; omit to only report ranges")
    p_silence.add_argument("--noise-db", type=float, default=-30.0, help="Silence threshold in dB (default: -30)")
    p_silence.add_argument("--min-silence", type=float, default=0.45, help="Minimum silence duration in seconds")
    p_silence.add_argument("--margin", type=float, default=0.12, help="Seconds of silence kept around each cut")
    p_silence.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_silence.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_silence.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_scenes = sub.add_parser("scenes", help="Detect hard cuts with FFmpeg's scene score.")
    p_scenes.add_argument("input", help="Input video file")
    p_scenes.add_argument("--threshold", type=float, default=0.35, help="Scene score threshold (0-1)")
    p_scenes.add_argument("--min-gap", type=float, default=0.4, help="Ignore cuts closer than this many seconds")
    p_scenes.add_argument("--output-dir", default=None, help="Split each scene into this directory")
    p_scenes.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_scenes.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_scenes.add_argument("--overwrite", action="store_true", help="Overwrite existing scene files")

    p_speed = sub.add_parser("speed", help="Change playback speed while preserving audio pitch.")
    p_speed.add_argument("input", help="Input media file")
    p_speed.add_argument("-o", "--output", required=True, help="Output file path")
    p_speed.add_argument("--speed", type=float, required=True, help="Playback rate between 0.25 and 4.0")
    p_speed.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_speed.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_speed.add_argument("--overwrite", action="store_true", help="Overwrite existing output")

    p_render = sub.add_parser("render-project", help="Render a project.json video track to one MP4.")
    p_render.add_argument("project", help="Path to a Video Studio project manifest")
    p_render.add_argument("-o", "--output", required=True, help="Output video path")
    p_render.add_argument("--workspace", default=None, help="Root for relative source paths (defaults to the manifest folder)")
    p_render.add_argument("--width", type=int, default=None, help="Override canvas width")
    p_render.add_argument("--height", type=int, default=None, help="Override canvas height")
    p_render.add_argument("--fps", type=float, default=None, help="Override canvas fps")
    p_render.add_argument("--reframe-mode", choices=["crop", "blur-fill", "pad"], default="pad")
    p_render.add_argument("--subtitles", default=None, help="Optional .srt/.ass file to burn in")
    p_render.add_argument("--encode-preset", default="medium", help="x264 encoding preset")
    p_render.add_argument("--crf", type=int, default=18, help="x264 CRF quality target")
    p_render.add_argument("--overwrite", action="store_true", help="Overwrite existing output")
    return parser


HANDLERS = {
    "probe": lambda args: probe_media(ensure_input_file(args.input), full=args.full),
    "trim": run_trim,
    "reframe": run_reframe,
    "caption": run_caption,
    "proxy": run_proxy,
    "contact-sheet": run_contact_sheet,
    "qc": run_qc,
    "overlay": run_overlay,
    "concat": run_concat,
    "silence": run_silence,
    "scenes": run_scenes,
    "speed": run_speed,
    "render-project": run_render_project,
}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning 0 on success or 2 on validation/runtime failure."""
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = HANDLERS[args.command]
    try:
        result = handler(args)
    except VideoOpsError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
