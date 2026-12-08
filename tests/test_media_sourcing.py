from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "skills" / "video-studio" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import media_sourcing as ms  # noqa: E402
import sound_design as sd  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def no_network(*_args, **_kwargs):
    raise AssertionError("tests must not touch the live network")


class FakeHTTPResponse(io.BytesIO):
    def __init__(self, data: bytes, content_type: str = "audio/mpeg", content_length: int | None = None):
        super().__init__(data)
        self.headers = {"Content-Type": content_type}
        if content_length is not None:
            self.headers["Content-Length"] = str(content_length)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


MYINSTANTS_HTML = """
<div class="instant">
  <button onclick="play('/media/sounds/faaah.mp3', 'loader-1', 'FAAAH')">Play</button>
  <a href="/en/instant/faaah-63455/" class="instant-link link-secondary">FAAAH</a>
</div>
<div class="instant">
  <button onclick="play('/media/sounds/vine-boom.mp3', 'loader-2', 'VINE BOOM')">Play</button>
  <a href="/en/instant/vine-boom-70972/" class="instant-link link-secondary">VINE BOOM SOUND</a>
</div>
"""

QUICKSOUNDS_HTML = """
<div class="sound-card">
  <div data-track-id="32111" data-track-url="https://quicksounds.com/uploads/tracks/271311671_1244537923_472635350.mp3" class="track"></div>
  <div class="sound-titles">
    <div class="sound-tag"><a href="https://quicksounds.com/library/sounds/memes">memes</a></div>
    <div class="sound-title"><a href="https://quicksounds.com/sound/32111/vine-boom-spam-lol"><h3 id="sound-name32111">vine boom spam lol</h3></a></div>
  </div>
</div>
"""

MIXKIT_SFX_HTML = """
<div data-audio-player-preview-url-value="https://assets.mixkit.co/active_storage/sfx/1489/1489-preview.mp3">
  <h2 class="item-grid-card__title">
    Air woosh
  </h2>
</div>
"""

MIXKIT_VIDEO_HTML = """
<script type="application/ld+json">
{"@context":"https://schema.org","@graph":[
  {"@type":"VideoObject","@id":"https://mixkit.co/free-stock-video/surprised-man-4508/#video",
   "name":"Surprised man with hands on head",
   "thumbnailUrl":"https://assets.mixkit.co/videos/4508/4508-thumb-720-0.jpg",
   "contentUrl":"https://assets.mixkit.co/videos/4508/4508-1080.mp4"}
]}
</script>
"""


class MediaSourcingTests(unittest.TestCase):
    def setUp(self) -> None:
        guard = patch("urllib.request.urlopen", side_effect=no_network)
        guard.start()
        self.addCleanup(guard.stop)

    def test_network_gate_and_editorial_mode_isolation(self) -> None:
        with self.assertRaisesRegex(ms.MediaSourcingError, "--allow-network"):
            ms.search_myinstants("vine", allow_network=False)

        with self.assertRaisesRegex(ms.MediaSourcingError, "editorial"):
            ms.resolve_sources(["myinstants"], kind="sfx", mode="editorial")
        with self.assertRaisesRegex(ms.MediaSourcingError, "editorial"):
            ms.resolve_sources(["quicksounds"], kind="sfx", mode="editorial")

        ed_defaults = ms.resolve_sources(["auto"], kind="sfx", mode="editorial")
        self.assertNotIn("myinstants", ed_defaults)
        self.assertNotIn("quicksounds", ed_defaults)

        creator_defaults = ms.resolve_sources(["auto"], kind="sfx", mode="creator")
        self.assertIn("myinstants", creator_defaults)
        self.assertIn("quicksounds", creator_defaults)

    def test_parsers_extract_clean_candidates(self) -> None:
        mi = ms.parse_myinstants_html(MYINSTANTS_HTML, region="in")
        self.assertEqual(len(mi), 2)
        self.assertEqual(mi[0].title, "FAAAH")
        self.assertEqual(mi[0].media_url, "https://www.myinstants.com/media/sounds/faaah.mp3")
        self.assertTrue(mi[0].review_required)

        qs = ms.parse_quicksounds_html(QUICKSOUNDS_HTML)
        self.assertEqual(len(qs), 1)
        self.assertEqual(qs[0].title, "vine boom spam lol")
        self.assertEqual(qs[0].category, "memes")
        self.assertTrue(qs[0].review_required)

        mx_s = ms.parse_mixkit_sfx_html(MIXKIT_SFX_HTML)
        self.assertEqual(len(mx_s), 1)
        self.assertEqual(mx_s[0].title, "Air woosh")
        self.assertFalse(mx_s[0].review_required)
        self.assertEqual(mx_s[0].license, "mixkit-free")

        mx_v = ms.parse_mixkit_video_html(MIXKIT_VIDEO_HTML)
        self.assertEqual(len(mx_v), 1)
        self.assertEqual(mx_v[0].kind, "clip")
        self.assertEqual(mx_v[0].media_url, "https://assets.mixkit.co/videos/4508/4508-1080.mp4")

        commons = ms.parse_commons_media_json({
            "query": {"pages": {"1": {
                "title": "File:Shock (1946).webm",
                "videoinfo": [{
                    "url": "https://upload.wikimedia.org/wikipedia/commons/6/6d/Shock.webm",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Shock_(1946).webm",
                    "duration": 12.5,
                    "extmetadata": {"LicenseShortName": {"value": "Public domain"}, "Artist": {"value": "Classic Studio"}},
                }],
            }}}
        }, kind="clip")
        self.assertEqual(len(commons), 1)
        self.assertFalse(commons[0].review_required)
        self.assertEqual(commons[0].duration_sec, 12.5)

    def test_url_and_path_security_guards(self) -> None:
        for bad_url in (
            "http://example.com/a.mp3",
            "https://localhost/a.mp3",
            "https://127.0.0.1/a.mp3",
            "https://10.0.0.5/a.mp3",
        ):
            with self.subTest(bad_url=bad_url), self.assertRaises(ms.MediaSourcingError):
                ms.validate_https_url(bad_url)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ms.MediaSourcingError, "Path traversal"):
                ms.safe_output_path("../../escape", base_dir=root)

    def test_download_writes_manifest_and_credits_and_rejects_html(self) -> None:
        cand = ms.MediaCandidate(
            source="myinstants",
            kind="sfx",
            title="Vine Boom",
            slug="vine-boom",
            page_url="https://www.myinstants.com/en/instant/vine-boom/",
            media_url="https://www.myinstants.com/media/sounds/vine-boom.mp3",
            license="soundboard-review",
            review_required=True,
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "sfx"
            entry = ms.download_candidate(
                cand,
                out_dir,
                allow_network=True,
                skip_probe=True,
                opener=lambda _req, timeout=20: FakeHTTPResponse(b"ID3fake-mp3-bytes"),
            )
            self.assertTrue((out_dir / entry["file"]).is_file())
            manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["assets"][0]["license"], "soundboard-review")
            credits = (out_dir / "assets.credits.md").read_text(encoding="utf-8")
            self.assertIn("YES — verify rights", credits)

            with self.assertRaisesRegex(ms.MediaSourcingError, "HTML"):
                ms.download_candidate(
                    cand,
                    out_dir,
                    allow_network=True,
                    skip_probe=True,
                    opener=lambda _req, timeout=20: FakeHTTPResponse(b"<!DOCTYPE html><html>blocked</html>", content_type="text/html"),
                )

    def test_suggest_cues_produces_valid_sound_design_schema(self) -> None:
        srt_text = (
            "1\n00:00:00,200 --> 00:00:01,500\nWait what did he just say?\n\n"
            "2\n00:00:03,200 --> 00:00:05,000\nThat huge mistake broke the server\n\n"
            "3\n00:00:08,500 --> 00:00:10,000\nCompletely normal explanation here\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            srt = work / "captions.srt"
            srt.write_text(srt_text, encoding="utf-8")
            cues_file = work / "cues.json"

            segs = ms.parse_transcript_segments(srt)
            plan = ms.build_suggested_plan(segs, cut_times=[6.0], mode="creator")
            cues_file.write_text(json.dumps(plan["cueSheet"], indent=2), encoding="utf-8")

            loaded = sd.load_cue_list(cues_file)
            self.assertEqual(loaded["schemaVersion"], "1.0.0")
            self.assertGreaterEqual(len(loaded["cues"]), 3)
            self.assertEqual(loaded["loudness"]["integrated"], -14)
            self.assertEqual(loaded["duck"]["thresholdDb"], -30)
            # Confirm anti-startle gain guard (never louder than -6 dB)
            for cue in loaded["cues"]:
                self.assertLessEqual(cue["gainDb"], -6.0)
                self.assertEqual(cue["align"], "peak")
            if HAS_FFMPEG:
                synth_args = ms.build_parser().parse_args(
                    ["synth-fallback", "--out-dir", str(work / "sfx"), "--effects", "all"]
                )
                ms.run_synth_fallback(synth_args)
                media = {"duration": 12.0, "fps": "30", "hasAudio": True}
                resolved = sd.plan(loaded, media)
                self.assertEqual(len(resolved["cues"]), len(loaded["cues"]))

    @unittest.skipUnless(HAS_FFMPEG, "FFmpeg required for synthetic SFX test")
    def test_synth_fallback_renders_all_wavs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = ms.run_synth_fallback(
                ms.build_parser().parse_args(["synth-fallback", "--out-dir", tmp, "--effects", "whoosh", "ui-pop"])
            )
            self.assertEqual(len(res["synthesized"]), 2)
            for item in res["synthesized"]:
                self.assertTrue(Path(item["path"]).is_file())
                self.assertGreater(Path(item["path"]).stat().st_size, 1000)

    def test_routing_guardrails_documented_in_skills(self) -> None:
        main_skill = (ROOT / "skills" / "video-studio" / "SKILL.md").read_text(encoding="utf-8")
        meme_skill = (ROOT / "skills" / "creator-meme-audio" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Clean / Editorial / Corporate Mode", main_skill)
        self.assertIn("Creator / Meme / Retention Mode", main_skill)
        self.assertIn("--mode creator", meme_skill)
        self.assertIn("agent-browser", meme_skill)
        self.assertIn("memes.co.in", meme_skill)
        self.assertIn("playphrase.me", meme_skill)
        self.assertIn("getyarn.io", meme_skill)
        self.assertIn("memesrc.com", meme_skill)

    def test_memes_co_in_parser_and_creator_gate(self) -> None:
        with self.assertRaisesRegex(ms.MediaSourcingError, "editorial"):
            ms.resolve_sources(["memes-co-in"], kind="clip", mode="editorial")

        sample = {
            "count": 1,
            "results": [{
                "id": 4190,
                "title": "Akshay Meme Template",
                "thumbnail_path": "memesvideo/thumbnail/thumb.webp",
                "length": "PT1M12S",
                "categoryname": "Popular Memes",
                "download_url": "http://api.memes.co.in/api/meme-videos/4190/download",
            }],
        }
        items = ms.parse_memes_co_in_json(
            sample,
            resolved_urls={4190: ("https://api.memes.co.in/storage/memesvideo/video/clip.mp4", False)},
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].media_url, "https://api.memes.co.in/storage/memesvideo/video/clip.mp4")
        self.assertEqual(items[0].duration_sec, 72.0)
        self.assertTrue(items[0].review_required)

    def test_anti_bot_challenge_detection_refuses_bypass(self) -> None:
        with self.assertRaisesRegex(ms.MediaSourcingError, "anti-bot-gated"):
            ms.http_get_bytes(
                "https://getyarn.io/yarn-find?text=bruh",
                allow_network=True,
                opener=lambda _req, timeout=20: FakeHTTPResponse(
                    b"<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>cf-turnstile</body></html>",
                    content_type="text/html",
                ),
            )

    def test_site_urls_and_analyze_need_diagnosis(self) -> None:
        ed_sites = {s["id"] for s in ms.build_site_urls("typing", mode="editorial")["sites"]}
        self.assertNotIn("playphrase", ed_sites)
        self.assertNotIn("getyarn", ed_sites)
        self.assertNotIn("memesrc", ed_sites)
        self.assertNotIn("memes-co-in", ed_sites)

        cr_sites = {s["id"]: s for s in ms.build_site_urls("wait a minute", mode="creator")["sites"]}
        for site_id in ("memes-co-in", "playphrase", "getyarn", "memesrc", "myinstants", "quicksounds"):
            self.assertIn(site_id, cr_sites)
        self.assertIn("agentBrowserWorkflow", cr_sites["playphrase"])

        corp = ms.analyze_creator_need("Clean B2B SaaS product demo for enterprise client")
        self.assertEqual(corp["diagnosis"]["recommendedMode"], "editorial")

        indian = ms.analyze_creator_need("Indian Hinglish gaming Reel with Akshay Kumar green screen")
        self.assertEqual(indian["diagnosis"]["recommendedMode"], "creator")
        self.assertEqual(indian["diagnosis"]["overlayMode"], "chroma")
        self.assertIn("memes-co-in", indian["diagnosis"]["clipSources"])

        quote = ms.analyze_creator_need("Find a punchline movie quote scene from playphrase or memesrc")
        self.assertEqual(quote["diagnosis"]["category"], "movie-or-tv-quote")
        self.assertIn("playphrase", quote["diagnosis"]["clipSources"])


if __name__ == "__main__":
    unittest.main()
