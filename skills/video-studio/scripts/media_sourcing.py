#!/usr/bin/env python3
"""Safe opt-in meme audio, free SFX, and stock/public-domain clip sourcing for Video Studio.

Separates workflow modes intentionally:
- `editorial` (default-safe): royalty-free / CC0 / PDM / Wikimedia / Internet Archive PD sources.
- `creator` (explicit opt-in): adds MyInstants (regional & search), QuickSounds, and fair-use review tags
  for YouTube, Reels, Shorts, and commentary/meme edits.

Uses Python 3.10+ standard library only; FFmpeg/FFprobe optional for validation, normalization,
and offline synthetic SFX fallbacks. Network access is disabled unless `--allow-network` is passed.
"""

from __future__ import annotations

import argparse
import html as html_lib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

USER_AGENT = "video-studio-media-sourcing/1.0 (+https://github.com/playlikeboy/video-studio)"

EDITORIAL_SFX_SOURCES = ("mixkit-sfx", "openverse", "commons-audio")
CREATOR_SFX_SOURCES = ("myinstants", "quicksounds", "mixkit-sfx", "openverse", "commons-audio")
EDITORIAL_CLIP_SOURCES = ("mixkit-video", "commons-video", "archive-video", "pexels", "pixabay")
CREATOR_CLIP_SOURCES = ("memes-co-in", "mixkit-video", "archive-video", "commons-video", "pexels", "pixabay")

ANTI_BOT_MARKERS = (
    "just a moment...",
    "cf-turnstile",
    "verify you are human",
    "checking your browser before accessing",
    "attention required! | cloudflare",
    "g-recaptcha",
    "hcaptcha",
)

BROWSER_CLIP_SITES: dict[str, dict[str, Any]] = {
    "memes-co-in": {
        "name": "Memes.co.in",
        "url_template": "https://memes.co.in/search?q={q}",
        "api_supported": True,
        "mode": "creator",
        "best_for": "Indian & global video memes, green-screen meme templates, trending viral cuts",
        "license": "meme-template-review",
    },
    "playphrase": {
        "name": "PlayPhrase.me",
        "url_template": "https://www.playphrase.me/#/search?q={q}",
        "api_supported": False,
        "mode": "creator",
        "best_for": "Exact spoken English movie quote phrases synchronized to dialogue",
        "license": "quote-clip-fair-use-review",
    },
    "getyarn": {
        "name": "Yarn (getyarn.io)",
        "url_template": "https://getyarn.io/yarn-find?text={q}",
        "api_supported": False,
        "mode": "creator",
        "best_for": "Short 1-5s TV, comedy, animation & cinema reaction quote clips (often Cloudflare-gated)",
        "license": "quote-clip-fair-use-review",
    },
    "memesrc": {
        "name": "memeSRC",
        "url_template": "https://memesrc.com/search/{q_path}",
        "api_supported": False,
        "mode": "creator",
        "best_for": "TV comedy & pop-culture frames/clips across indexed sitcoms (Seinfeld, Office, Simpsons, etc.)",
        "license": "quote-clip-fair-use-review",
    },
}

REGIONAL_MYINSTANTS = {
    "global": "https://www.myinstants.com/en/index/us/",
    "in": "https://www.myinstants.com/en/index/in/",
    "us": "https://www.myinstants.com/en/index/us/",
    "uk": "https://www.myinstants.com/en/index/gb/",
    "gb": "https://www.myinstants.com/en/index/gb/",
    "br": "https://www.myinstants.com/en/index/br/",
    "id": "https://www.myinstants.com/en/index/id/",
}

MYINSTANTS_CATEGORIES = {
    "memes": "https://www.myinstants.com/en/categories/memes/",
    "reactions": "https://www.myinstants.com/en/categories/reactions/",
    "sound-effects": "https://www.myinstants.com/en/categories/sound%20effects/",
    "anime": "https://www.myinstants.com/en/categories/anime%20&%20manga/",
    "games": "https://www.myinstants.com/en/categories/games/",
    "viral": "https://www.myinstants.com/en/categories/viral/",
}

DEFAULT_MAX_AUDIO_BYTES = 24 * 1024 * 1024
DEFAULT_MAX_VIDEO_BYTES = 120 * 1024 * 1024
SRT_BLOCK_RE = re.compile(
    r"(?P<start>\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(?P<end>\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*\n(?P<text>.*?)(?=\n\s*\n|\Z)",
    re.DOTALL,
)
SAFE_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


class MediaSourcingError(RuntimeError):
    """Raised on validation, policy, network-gate, or media inspection errors."""


@dataclass
class MediaCandidate:
    source: str
    kind: str  # "sfx" | "clip"
    title: str
    slug: str
    page_url: str
    media_url: str
    license: str
    review_required: bool
    attribution: str = ""
    category: str = ""
    duration_sec: float | None = None
    thumbnail_url: str = ""
    rights_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def slugify(text: str, max_len: int = 64) -> str:
    cleaned = SAFE_SLUG_RE.sub("-", text.lower()).strip("-_")
    return (cleaned[:max_len] or "asset").strip("-_")


def require_network(allow_network: bool, action: str) -> None:
    if not allow_network:
        raise MediaSourcingError(
            f"{action} requires network access; pass --allow-network explicitly to opt in."
        )


def validate_https_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise MediaSourcingError(f"Only https:// URLs are allowed, got: {url!r}")
    host = (parsed.hostname or "").lower()
    if not host or host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise MediaSourcingError(f"Refusing local/loopback host: {host!r}")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
            raise MediaSourcingError(f"Refusing non-public IP address: {host!r}")
    except ValueError:
        pass
    return url.strip()


def resolve_public_host(url: str) -> None:
    """Reject URLs whose DNS resolves to private/loopback/link-local addresses."""
    host = (urllib.parse.urlsplit(url).hostname or "").strip()
    if not host:
        raise MediaSourcingError("Missing URL hostname")
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return  # Let HTTP fetch raise its normal transport error if DNS fails.
    for info in infos:
        addr = info[4][0].split("%")[0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
            raise MediaSourcingError(f"Host {host!r} resolved to restricted address {addr}")


def safe_output_path(path_str: str, base_dir: Path | None = None) -> Path:
    """Resolve destination safely within base_dir (or cwd) without symlink escape or traversal."""
    raw = Path(path_str)
    if ".." in raw.parts:
        raise MediaSourcingError(f"Path traversal ('..') is forbidden: {path_str!r}")
    root = (base_dir or Path.cwd()).resolve()
    target = raw.resolve() if raw.is_absolute() else (root / raw).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        if not raw.is_absolute():
            raise MediaSourcingError(f"Destination escapes workspace root: {path_str!r}") from exc
    return target


def has_anti_bot_challenge(text: str) -> bool:
    lower = text[:8192].lower()
    return any(marker in lower for marker in ANTI_BOT_MARKERS)


def http_get_bytes(
    url: str,
    *,
    allow_network: bool,
    headers: dict[str, str] | None = None,
    max_bytes: int = DEFAULT_MAX_AUDIO_BYTES,
    timeout: int = 20,
    opener: Callable[..., Any] | None = None,
) -> tuple[bytes, dict[str, str]]:
    require_network(allow_network, f"Fetching {url}")
    clean_url = validate_https_url(url)
    if opener is None:
        resolve_public_host(clean_url)
    req_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    req = urllib.request.Request(clean_url, headers=req_headers)
    fn = opener or urllib.request.urlopen
    try:
        with fn(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in getattr(resp, "headers", {}).items()}
            length_raw = resp_headers.get("content-length")
            if length_raw and length_raw.isdigit() and int(length_raw) > max_bytes:
                raise MediaSourcingError(
                    f"Remote payload {int(length_raw)} bytes exceeds limit {max_bytes} bytes"
                )
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise MediaSourcingError(f"Downloaded bytes exceeded max limit ({max_bytes} bytes)")
                chunks.append(chunk)
            payload = b"".join(chunks)
            ctype = resp_headers.get("content-type", "").lower()
            if "html" in ctype or payload[:32].lstrip().lower().startswith(b"<"):
                if has_anti_bot_challenge(payload.decode("utf-8", "ignore")):
                    raise MediaSourcingError(
                        f"anti-bot-gated: {clean_url} returned a Cloudflare/CAPTCHA challenge. "
                        "Stop automated scraping and either ask the user or use open sources (memes-co-in, mixkit-video, commons-video)."
                    )
            return payload, resp_headers
    except urllib.error.HTTPError as exc:
        err_preview = ""
        try:
            err_preview = exc.read(4096).decode("utf-8", "ignore")
        except Exception:
            pass
        if has_anti_bot_challenge(err_preview):
            raise MediaSourcingError(
                f"anti-bot-gated: HTTP {exc.code} Cloudflare/CAPTCHA gate on {clean_url}. "
                "Never bypass challenges; let the user open/supply a direct clip URL or switch to open sources."
            ) from exc
        raise MediaSourcingError(f"HTTP {exc.code} fetching {clean_url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise MediaSourcingError(f"Network error fetching {clean_url}: {exc.reason}") from exc


def http_get_text(url: str, *, allow_network: bool, headers: dict[str, str] | None = None,
                  max_bytes: int = 4 * 1024 * 1024, opener: Callable[..., Any] | None = None) -> str:
    data, _ = http_get_bytes(url, allow_network=allow_network, headers=headers, max_bytes=max_bytes, opener=opener)
    return data.decode("utf-8", "replace")


# ---------------------------------------------------------------------------
# HTML / JSON Parsers (verified against live site responses + fixture-testable)
# ---------------------------------------------------------------------------

MYINSTANTS_CARD_RE = re.compile(
    r"""play\(\s*['"](?P<mp3>/media/sounds/[^'"]+\.mp3)['"]\s*,\s*['"][^'"]*['"]\s*,\s*['"](?P<title_js>[^'"]*)['"]\s*\)"""
    r""".*?<a\s+href=["'](?P<page>/en/instant/[^"']+)["'][^>]*class=["'][^"']*instant-link[^"']*["'][^>]*>(?P<title>[^<]+)</a>""",
    re.DOTALL | re.IGNORECASE,
)


def parse_myinstants_html(html_text: str, *, limit: int = 15, region: str = "global") -> list[MediaCandidate]:
    results: list[MediaCandidate] = []
    seen: set[str] = set()
    for match in MYINSTANTS_CARD_RE.finditer(html_text):
        mp3_path = match.group("mp3").strip()
        if mp3_path in seen:
            continue
        seen.add(mp3_path)
        title = html_lib.unescape(match.group("title")).strip() or html_lib.unescape(match.group("title_js")).strip()
        page_rel = match.group("page").strip()
        slug = slugify(page_rel.rstrip("/").split("/")[-1] or title)
        results.append(
            MediaCandidate(
                source="myinstants",
                kind="sfx",
                title=title,
                slug=slug,
                page_url=f"https://www.myinstants.com{page_rel}",
                media_url=f"https://www.myinstants.com{mp3_path}",
                license="soundboard-review",
                review_required=True,
                category=f"meme-{region}",
                rights_note=(
                    "Community-uploaded meme/reaction soundboard audio. Suitable for meme/commentary/fair-use "
                    "review workflows; clear rights separately before commercial or client delivery."
                ),
            )
        )
        if len(results) >= limit:
            break
    return results


QUICKSOUNDS_CARD_RE = re.compile(
    r"""data-track-id=["'](?P<id>\d+)["'][^>]*?data-track-url=["'](?P<mp3>https://quicksounds\.com/uploads/tracks/[^"']+\.mp3)["']"""
    r"""(?P<body>.*?)<a\s+href=["'](?P<page>https://quicksounds\.com/sound/\d+/[^"']+)["'][^>]*>\s*<h3[^>]*>(?P<title>[^<]+)</h3>""",
    re.DOTALL | re.IGNORECASE,
)
QUICKSOUNDS_TAG_RE = re.compile(r"""<div\s+class=["']sound-tag["']>\s*<a[^>]*>(?P<tag>[^<]+)</a>""", re.IGNORECASE)


def parse_quicksounds_html(html_text: str, *, limit: int = 15) -> list[MediaCandidate]:
    results: list[MediaCandidate] = []
    seen: set[str] = set()
    for match in QUICKSOUNDS_CARD_RE.finditer(html_text):
        mp3_url = match.group("mp3").strip()
        if mp3_url in seen:
            continue
        seen.add(mp3_url)
        title = html_lib.unescape(match.group("title")).strip()
        page_url = match.group("page").strip()
        tag_match = QUICKSOUNDS_TAG_RE.search(match.group("body"))
        tag = html_lib.unescape((tag_match.group("tag") if tag_match else "soundboard")).strip()
        results.append(
            MediaCandidate(
                source="quicksounds",
                kind="sfx",
                title=title,
                slug=slugify(f"{title}-{match.group('id')}"),
                page_url=page_url,
                media_url=mp3_url,
                license="soundboard-review",
                review_required=True,
                category=tag,
                rights_note=(
                    "QuickSounds community soundboard upload. Verify third-party/broadcast origin before "
                    "non-editorial commercial use."
                ),
            )
        )
        if len(results) >= limit:
            break
    return results


MIXKIT_SFX_CARD_RE = re.compile(
    r"""data-audio-player-preview-url-value=["'](?P<mp3>https://assets\.mixkit\.co/[^"']+\.mp3)["']"""
    r""".*?<h2[^>]*class=["'][^"']*item-grid-card__title[^"']*["'][^>]*>(?P<title>[^<]+)</h2>""",
    re.DOTALL | re.IGNORECASE,
)


def parse_mixkit_sfx_html(html_text: str, *, limit: int = 15) -> list[MediaCandidate]:
    results: list[MediaCandidate] = []
    seen: set[str] = set()
    for match in MIXKIT_SFX_CARD_RE.finditer(html_text):
        mp3_url = match.group("mp3").strip()
        if mp3_url in seen:
            continue
        seen.add(mp3_url)
        title = " ".join(html_lib.unescape(match.group("title")).split())
        results.append(
            MediaCandidate(
                source="mixkit-sfx",
                kind="sfx",
                title=title,
                slug=slugify(title),
                page_url="https://mixkit.co/free-sound-effects/",
                media_url=mp3_url,
                license="mixkit-free",
                review_required=False,
                category="royalty-free-sfx",
                rights_note="Mixkit Sound Effects Free License (commercial & non-commercial allowed; no standalone redistribution).",
            )
        )
        if len(results) >= limit:
            break
    # Fallback regex if title class changes slightly on Mixkit markup.
    if not results:
        for mp3_url in dict.fromkeys(re.findall(r"https://assets\.mixkit\.co/[^\s\"']+\.mp3", html_text)):
            item_id = mp3_url.rsplit("/", 1)[-1].split("-")[0]
            results.append(
                MediaCandidate(
                    source="mixkit-sfx",
                    kind="sfx",
                    title=f"Mixkit SFX {item_id}",
                    slug=f"mixkit-sfx-{slugify(item_id)}",
                    page_url="https://mixkit.co/free-sound-effects/",
                    media_url=mp3_url,
                    license="mixkit-free",
                    review_required=False,
                    category="royalty-free-sfx",
                    rights_note="Mixkit Sound Effects Free License.",
                )
            )
            if len(results) >= limit:
                break
    return results


JSON_LD_RE = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(?P<body>.*?)</script>', re.DOTALL | re.IGNORECASE)


def _iter_video_objects(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("@type") == "VideoObject" and isinstance(node.get("contentUrl"), str):
            found.append(node)
        for v in node.values():
            found.extend(_iter_video_objects(v))
    elif isinstance(node, list):
        for item in node:
            found.extend(_iter_video_objects(item))
    return found


def parse_mixkit_video_html(html_text: str, *, limit: int = 15) -> list[MediaCandidate]:
    results: list[MediaCandidate] = []
    seen: set[str] = set()
    for match in JSON_LD_RE.finditer(html_text):
        raw = match.group("body").strip()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for obj in _iter_video_objects(payload):
            mp4_url = str(obj.get("contentUrl", "")).strip()
            if not mp4_url.startswith("https://") or mp4_url in seen:
                continue
            seen.add(mp4_url)
            title = str(obj.get("name") or obj.get("description") or "Mixkit Stock Clip").strip()
            page_id = str(obj.get("@id") or "https://mixkit.co/free-stock-video/").split("#")[0]
            thumb = str(obj.get("thumbnailUrl") or "")
            results.append(
                MediaCandidate(
                    source="mixkit-video",
                    kind="clip",
                    title=title,
                    slug=slugify(title),
                    page_url=page_id,
                    media_url=mp4_url,
                    license="mixkit-free",
                    review_required=False,
                    category="stock-video",
                    thumbnail_url=thumb,
                    rights_note="Mixkit Video Free License (royalty-free for online/video projects; no standalone resale).",
                )
            )
            if len(results) >= limit:
                return results
    return results


def parse_commons_media_json(payload: dict[str, Any], *, kind: str, limit: int = 15) -> list[MediaCandidate]:
    pages = payload.get("query", {}).get("pages", {})
    key = "videoinfo" if "videoinfo" in str(pages) else "imageinfo"
    results: list[MediaCandidate] = []
    for page in pages.values():
        infos = page.get(key) or page.get("videoinfo") or page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        url = info.get("url", "")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        ext = info.get("extmetadata") or {}
        lic = str((ext.get("LicenseShortName") or {}).get("value") or "wikimedia-check").strip()
        artist = html_lib.unescape(re.sub(r"<[^>]+>", "", str((ext.get("Artist") or {}).get("value") or ""))).strip()
        title = str(page.get("title") or "").replace("File:", "", 1).strip()
        lic_lower = lic.lower()
        review_req = not any(tok in lic_lower for tok in ("cc0", "public domain", "pd", "cc by-sa", "cc-by-sa", "cc by", "cc-by"))
        attr = f'"{title}" by {artist or "Wikimedia Commons contributor"} ({lic})'
        dur = info.get("duration")
        results.append(
            MediaCandidate(
                source="commons-audio" if kind == "sfx" else "commons-video",
                kind=kind,
                title=title,
                slug=slugify(title),
                page_url=info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(page.get('title', ''))}",
                media_url=url,
                license=lic,
                review_required=review_req,
                attribution=attr,
                duration_sec=round(float(dur), 3) if isinstance(dur, (int, float)) else None,
                rights_note="Wikimedia Commons asset; follow specific CC/PD attribution requirements.",
            )
        )
        if len(results) >= limit:
            break
    return results


def parse_archive_search_json(payload: dict[str, Any], *, limit: int = 10) -> list[dict[str, str]]:
    docs = payload.get("response", {}).get("docs", [])
    items: list[dict[str, str]] = []
    for doc in docs:
        ident = doc.get("identifier")
        if not ident:
            continue
        items.append({
            "identifier": str(ident),
            "title": str(doc.get("title") or ident),
            "licenseurl": str(doc.get("licenseurl") or ""),
        })
        if len(items) >= limit:
            break
    return items


# ---------------------------------------------------------------------------
# Search orchestrators
# ---------------------------------------------------------------------------

def search_myinstants(
    query: str = "",
    *,
    region: str = "in",
    category: str | None = None,
    limit: int = 12,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    if query.strip():
        url = f"https://www.myinstants.com/en/search/?name={urllib.parse.quote_plus(query.strip())}"
    elif category and category.lower() in MYINSTANTS_CATEGORIES:
        url = MYINSTANTS_CATEGORIES[category.lower()]
    else:
        url = REGIONAL_MYINSTANTS.get(region.lower(), REGIONAL_MYINSTANTS["global"])
    html_text = http_get_text(url, allow_network=allow_network, opener=opener)
    return parse_myinstants_html(html_text, limit=limit, region=region)


def search_quicksounds(
    query: str = "",
    *,
    tag: str = "memes",
    limit: int = 12,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    if query.strip():
        url = f"https://quicksounds.com/search/filter/tracks/{urllib.parse.quote(query.strip())}"
    else:
        url = f"https://quicksounds.com/library/sounds/{urllib.parse.quote(tag.strip() or 'memes')}"
    html_text = http_get_text(url, allow_network=allow_network, opener=opener)
    return parse_quicksounds_html(html_text, limit=limit)


def search_mixkit_sfx(
    query: str = "",
    *,
    limit: int = 12,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    cleaned = query.strip()
    if not cleaned:
        html_text = http_get_text("https://mixkit.co/free-sound-effects/", allow_network=allow_network, opener=opener)
        return parse_mixkit_sfx_html(html_text, limit=limit)
    candidates_urls = [f"https://mixkit.co/free-sound-effects/{slugify(cleaned)}/"]
    tokens = [slugify(tok) for tok in cleaned.split() if len(tok.strip()) >= 3]
    for tok in reversed(tokens):
        url = f"https://mixkit.co/free-sound-effects/{tok}/"
        if url not in candidates_urls:
            candidates_urls.append(url)
    last_err: MediaSourcingError | None = None
    for url in candidates_urls:
        try:
            html_text = http_get_text(url, allow_network=allow_network, opener=opener)
            parsed = parse_mixkit_sfx_html(html_text, limit=limit)
            if parsed:
                return parsed
        except MediaSourcingError as exc:
            last_err = exc
    if last_err:
        raise last_err
    return []


def search_mixkit_video(
    query: str = "",
    *,
    limit: int = 12,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    slug = slugify(query or "reaction")
    url = f"https://mixkit.co/free-stock-video/{slug}/"
    html_text = http_get_text(url, allow_network=allow_network, opener=opener)
    return parse_mixkit_video_html(html_text, limit=limit)


def search_wikimedia(
    query: str,
    *,
    kind: str = "sfx",
    limit: int = 10,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    filetype = "audio" if kind == "sfx" else "video"
    prop = "videoinfo"
    params = urllib.parse.urlencode({
        "action": "query",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": f"filetype:{filetype} {query}".strip(),
        "gsrlimit": str(min(max(limit, 1), 25)),
        "prop": prop,
        "viprop": "url|mime|size|extmetadata",
        "format": "json",
    })
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    payload = json.loads(http_get_text(url, allow_network=allow_network, opener=opener))
    return parse_commons_media_json(payload, kind=kind, limit=limit)


def search_archive_clips(
    query: str,
    *,
    editorial_only: bool = True,
    limit: int = 6,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    q_expr = f"mediatype:movies AND ({query})"
    if editorial_only:
        q_expr += " AND (collection:prelinger OR licenseurl:*publicdomain* OR licenseurl:*zero*)"
    params = urllib.parse.urlencode({
        "q": q_expr,
        "fl[]": ["identifier", "title", "licenseurl"],
        "rows": str(min(max(limit, 1), 15)),
        "page": "1",
        "output": "json",
    }, doseq=True)
    search_url = f"https://archive.org/advancedsearch.php?{params}"
    payload = json.loads(http_get_text(search_url, allow_network=allow_network, opener=opener))
    results: list[MediaCandidate] = []
    for doc in parse_archive_search_json(payload, limit=limit):
        ident = doc["identifier"]
        meta = json.loads(
            http_get_text(f"https://archive.org/metadata/{urllib.parse.quote(ident)}", allow_network=allow_network, opener=opener)
        )
        mp4s = [f for f in meta.get("files", []) if str(f.get("name", "")).lower().endswith(".mp4")]
        if not mp4s:
            continue
        # Prefer smaller derivative .mp4 first if available so agent downloads stay lean.
        mp4s.sort(key=lambda item: int(item.get("size") or 9_999_999_999))
        filename = str(mp4s[0]["name"])
        lic = doc["licenseurl"] or str((meta.get("metadata") or {}).get("licenseurl") or "archive-check")
        is_pd = any(tok in lic.lower() for tok in ("publicdomain", "zero", "cc0"))
        results.append(
            MediaCandidate(
                source="archive-video",
                kind="clip",
                title=doc["title"],
                slug=slugify(ident),
                page_url=f"https://archive.org/details/{urllib.parse.quote(ident)}",
                media_url=f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(filename)}",
                license=lic,
                review_required=not is_pd,
                category="archive-movies",
                rights_note="Internet Archive item; inspect licenseurl / collection copyright status before commercial publishing.",
            )
        )
        if len(results) >= limit:
            break
    return results


def search_openverse_audio(
    query: str,
    *,
    limit: int = 10,
    licenses: str = "cc0,pdm",
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    params = urllib.parse.urlencode({
        "q": query,
        "license": licenses,
        "page_size": str(min(max(limit, 1), 20)),
    })
    url = f"https://api.openverse.org/v1/audio/?{params}"
    payload = json.loads(http_get_text(url, allow_network=allow_network, opener=opener))
    results: list[MediaCandidate] = []
    for item in payload.get("results", [])[:limit]:
        media_url = str(item.get("url") or "").strip()
        if not media_url.startswith("https://"):
            continue
        lic = str(item.get("license") or "").lower()
        results.append(
            MediaCandidate(
                source="openverse",
                kind="sfx",
                title=str(item.get("title") or "Openverse Audio"),
                slug=slugify(str(item.get("title") or item.get("id") or "openverse")),
                page_url=str(item.get("foreign_landing_url") or "https://openverse.org"),
                media_url=media_url,
                license=lic or "unknown",
                review_required=lic not in {"cc0", "pdm"},
                attribution=str(item.get("attribution") or ""),
                duration_sec=round(float(item["duration"]) / 1000.0, 3) if item.get("duration") else None,
                rights_note=f"Openverse audio ({lic}). Keep credits in assets.credits.md.",
            )
        )
    return results


def search_pexels_video(
    query: str,
    *,
    limit: int = 10,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        raise MediaSourcingError("PEXELS_API_KEY is not set; skipping Pexels API search.")
    url = f"https://api.pexels.com/videos/search?{urllib.parse.urlencode({'query': query, 'per_page': min(limit, 15)})}"
    payload = json.loads(http_get_text(url, allow_network=allow_network, headers={"Authorization": api_key}, opener=opener))
    results: list[MediaCandidate] = []
    for vid in payload.get("videos", [])[:limit]:
        files = sorted(
            [f for f in vid.get("video_files", []) if str(f.get("link", "")).startswith("https://")],
            key=lambda f: abs(int(f.get("width") or 1080) - 1080),
        )
        if not files:
            continue
        title = f"Pexels Clip {vid.get('id')}"
        results.append(
            MediaCandidate(
                source="pexels",
                kind="clip",
                title=title,
                slug=slugify(title),
                page_url=str(vid.get("url") or "https://www.pexels.com/"),
                media_url=str(files[0]["link"]),
                license="pexels-license",
                review_required=False,
                attribution=str((vid.get("user") or {}).get("name") or ""),
                duration_sec=float(vid["duration"]) if vid.get("duration") else None,
                thumbnail_url=str(vid.get("image") or ""),
                rights_note="Pexels free stock video license (check depicted trademarks/faces if commercial ad).",
            )
        )
    return results


def search_pixabay_video(
    query: str,
    *,
    limit: int = 10,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        raise MediaSourcingError("PIXABAY_API_KEY is not set; skipping Pixabay API search.")
    url = f"https://pixabay.com/api/videos/?{urllib.parse.urlencode({'key': api_key, 'q': query, 'per_page': min(max(limit, 3), 20)})}"
    payload = json.loads(http_get_text(url, allow_network=allow_network, opener=opener))
    results: list[MediaCandidate] = []
    for hit in payload.get("hits", [])[:limit]:
        vids = hit.get("videos") or {}
        chosen = vids.get("medium") or vids.get("small") or vids.get("large") or {}
        media_url = str(chosen.get("url") or "")
        if not media_url.startswith("https://"):
            continue
        tags = str(hit.get("tags") or f"Pixabay {hit.get('id')}")
        results.append(
            MediaCandidate(
                source="pixabay",
                kind="clip",
                title=tags.split(",")[0].strip().title(),
                slug=slugify(tags),
                page_url=str(hit.get("pageURL") or "https://pixabay.com/videos/"),
                media_url=media_url,
                license="pixabay-content-license",
                review_required=False,
                attribution=str(hit.get("user") or ""),
                duration_sec=float(hit["duration"]) if hit.get("duration") else None,
                rights_note="Pixabay Content License (royalty-free; no standalone resale).",
            )
        )
    return results


ISO_DUR_RE = re.compile(r"^PT(?:(?P<h>\d+)H)?(?:(?P<m>\d+)M)?(?:(?P<s>\d+(?:\.\d+)?)S)?$", re.I)


def parse_iso_duration(raw: str | None) -> float | None:
    if not raw:
        return None
    m = ISO_DUR_RE.match(str(raw).strip())
    if not m:
        return None
    h = int(m.group("h") or 0)
    mins = int(m.group("m") or 0)
    sec = float(m.group("s") or 0)
    return round(h * 3600 + mins * 60 + sec, 3)


def normalize_https_api_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("http://api.memes.co.in/"):
        cleaned = "https://" + cleaned[len("http://"):]
    return cleaned


def parse_memes_co_in_json(
    payload: dict[str, Any],
    *,
    resolved_urls: dict[int, tuple[str, bool]] | dict[int, str] | None = None,
    limit: int = 10,
) -> list[MediaCandidate]:
    rows = payload.get("results") or []
    resolved_urls = resolved_urls or {}
    results: list[MediaCandidate] = []
    for item in rows[:limit]:
        vid_id = item.get("id")
        if vid_id is None:
            continue
        vid_int = int(vid_id)
        title = str(item.get("title") or f"Memes.co.in {vid_int}").strip()
        thumb_path = str(item.get("thumbnail_path") or "").lstrip("/")
        thumb_url = f"https://api.memes.co.in/media/{thumb_path}" if thumb_path else ""
        res_entry = resolved_urls.get(vid_int)
        if isinstance(res_entry, tuple):
            media_url, watermarked = res_entry
        elif isinstance(res_entry, str):
            media_url, watermarked = res_entry, ("/watermarked/" in res_entry)
        else:
            media_url = normalize_https_api_url(str(item.get("download_url") or ""))
            watermarked = False
        if not media_url.startswith("https://"):
            continue
        cat = str(item.get("categoryname") or "meme-template").strip()
        wm_note = " Note: free unauthenticated preview is watermarked." if watermarked else ""
        results.append(
            MediaCandidate(
                source="memes-co-in",
                kind="clip",
                title=title,
                slug=slugify(f"{title}-{vid_int}"),
                page_url=f"https://memes.co.in/search?q={urllib.parse.quote_plus(title[:40])}",
                media_url=media_url,
                license="meme-template-review",
                review_required=True,
                category=cat,
                duration_sec=parse_iso_duration(item.get("length")),
                thumbnail_url=thumb_url,
                rights_note=(
                    "Memes.co.in creator meme template (Indian & viral memes / green-screen clips). "
                    f"Use only in `--mode creator`; verify copyright/brand clearance before commercial ads.{wm_note}"
                ),
            )
        )
    return results


def search_memes_co_in(
    query: str = "",
    *,
    limit: int = 6,
    allow_network: bool = False,
    opener: Callable[..., Any] | None = None,
) -> list[MediaCandidate]:
    base = "https://api.memes.co.in/api/meme-videos"
    url = f"{base}?{urllib.parse.urlencode({'q': query.strip()})}" if query.strip() else f"{base}?page=1"
    payload = json.loads(http_get_text(url, allow_network=allow_network, opener=opener))
    resolved: dict[int, str] = {}
    for item in (payload.get("results") or [])[:limit]:
        vid_id = item.get("id")
        if vid_id is None:
            continue
        vid_int = int(vid_id)
        dl_endpoint = normalize_https_api_url(str(item.get("download_url") or f"{base}/{vid_int}/download"))
        try:
            dl_info = json.loads(http_get_text(dl_endpoint, allow_network=allow_network, opener=opener))
            direct = normalize_https_api_url(str(dl_info.get("download_url") or ""))
            if direct.startswith("https://"):
                resolved[vid_int] = (direct, bool(dl_info.get("is_watermarked", False)))
        except (MediaSourcingError, json.JSONDecodeError):
            continue
    return parse_memes_co_in_json(payload, resolved_urls=resolved, limit=limit)


def resolve_sources(requested: list[str], *, kind: str, mode: str) -> list[str]:
    allowed = (
        CREATOR_SFX_SOURCES if (kind == "sfx" and mode == "creator")
        else EDITORIAL_SFX_SOURCES if kind == "sfx"
        else CREATOR_CLIP_SOURCES if mode == "creator"
        else EDITORIAL_CLIP_SOURCES
    )
    if not requested or requested == ["auto"]:
        defaults = list(allowed)
        if kind == "clip":
            # Only probe Pexels/Pixabay when API keys exist unless explicitly named.
            defaults = [
                src for src in defaults
                if (src != "pexels" or os.environ.get("PEXELS_API_KEY"))
                and (src != "pixabay" or os.environ.get("PIXABAY_API_KEY"))
            ]
        return defaults
    out: list[str] = []
    for src in requested:
        if src in {"myinstants", "quicksounds", "memes-co-in"} and mode != "creator":
            raise MediaSourcingError(
                f"Source {src!r} is disabled in `editorial` mode to protect commercial/client edits. "
                "Re-run with `--mode creator` only for meme/YouTube/Reels creator workflows."
            )
        if src not in allowed:
            raise MediaSourcingError(f"Unknown or unsupported {kind} source {src!r}. Allowed in {mode}: {', '.join(allowed)}")
        out.append(src)
    return out


def run_search_sfx(args: argparse.Namespace) -> dict[str, Any]:
    sources = resolve_sources(args.sources, kind="sfx", mode=args.mode)
    all_items: list[MediaCandidate] = []
    errors: dict[str, str] = {}
    for src in sources:
        try:
            if src == "myinstants":
                items = search_myinstants(
                    args.query, region=args.region, category=args.category,
                    limit=args.limit, allow_network=args.allow_network,
                )
            elif src == "quicksounds":
                items = search_quicksounds(
                    args.query, tag=args.category or "memes",
                    limit=args.limit, allow_network=args.allow_network,
                )
            elif src == "mixkit-sfx":
                items = search_mixkit_sfx(args.query, limit=args.limit, allow_network=args.allow_network)
            elif src == "openverse":
                if not args.query.strip():
                    continue
                items = search_openverse_audio(args.query, limit=args.limit, allow_network=args.allow_network)
            elif src == "commons-audio":
                if not args.query.strip():
                    continue
                items = search_wikimedia(args.query, kind="sfx", limit=args.limit, allow_network=args.allow_network)
            else:
                items = []
            all_items.extend(items)
        except MediaSourcingError as exc:
            errors[src] = str(exc)
            if not args.allow_network:
                raise
    return {
        "mode": args.mode,
        "query": args.query,
        "region": args.region,
        "count": len(all_items),
        "results": [item.to_dict() for item in all_items],
        "errors": errors,
    }


def run_search_clips(args: argparse.Namespace) -> dict[str, Any]:
    sources = resolve_sources(args.sources, kind="clip", mode=args.mode)
    all_items: list[MediaCandidate] = []
    errors: dict[str, str] = {}
    for src in sources:
        try:
            if src == "memes-co-in":
                items = search_memes_co_in(args.query, limit=min(args.limit, 6), allow_network=args.allow_network)
            elif src == "mixkit-video":
                items = search_mixkit_video(args.query, limit=args.limit, allow_network=args.allow_network)
            elif src == "archive-video":
                items = search_archive_clips(
                    args.query or "reaction",
                    editorial_only=(args.mode == "editorial"),
                    limit=min(args.limit, 5),
                    allow_network=args.allow_network,
                )
            elif src == "commons-video":
                items = search_wikimedia(args.query or "reaction", kind="clip", limit=args.limit, allow_network=args.allow_network)
            elif src == "pexels":
                items = search_pexels_video(args.query, limit=args.limit, allow_network=args.allow_network)
            elif src == "pixabay":
                items = search_pixabay_video(args.query, limit=args.limit, allow_network=args.allow_network)
            else:
                items = []
            all_items.extend(items)
        except MediaSourcingError as exc:
            errors[src] = str(exc)
            if not args.allow_network:
                raise
    return {
        "mode": args.mode,
        "query": args.query,
        "count": len(all_items),
        "results": [item.to_dict() for item in all_items],
        "errors": errors,
        "notes": (
            "Need a specific iconic TV/movie/YouTube meme cut not on stock libraries? Supply the approved URL "
            "explicitly via `yt-dlp --download-sections \"*START-END\"` and review fair-use clearance."
            if args.mode == "creator"
            else "Editorial mode filtered strictly to Mixkit/Wikimedia/Archive-PD/licensed stock sources."
        ),
    }


# ---------------------------------------------------------------------------
# Download, FFprobe Validation, Manifest & Credits Ledger
# ---------------------------------------------------------------------------

def probe_media_file(path: Path) -> dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {"probed": False, "reason": "ffprobe not found"}
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise MediaSourcingError(f"ffprobe rejected downloaded file {path.name}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    if not streams:
        raise MediaSourcingError(f"Downloaded file {path.name} contains no valid audio/video streams")
    dur_raw = (data.get("format") or {}).get("duration") or streams[0].get("duration")
    return {
        "probed": True,
        "duration": round(float(dur_raw), 3) if dur_raw else None,
        "hasVideo": any(s.get("codec_type") == "video" for s in streams),
        "hasAudio": any(s.get("codec_type") == "audio" for s in streams),
        "codecs": [s.get("codec_name") for s in streams],
    }


def transcode_wav_48k(src: Path, dest_wav: Path) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MediaSourcingError("ffmpeg not found on PATH; cannot normalize audio to 48kHz WAV")
    proc = subprocess.run(
        [ffmpeg, "-y", "-i", str(src), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(dest_wav)],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise MediaSourcingError(f"ffmpeg conversion failed for {src.name}: {proc.stderr.splitlines()[-3:]}")
    return dest_wav


def append_credits(credits_path: Path, entry: dict[str, Any]) -> None:
    header = "# Media Assets Credits & Rights Log\n\n| File | Source | License | Review Required | Page / Attribution |\n|---|---|---|---|---|\n"
    if not credits_path.exists():
        credits_path.write_text(header, encoding="utf-8")
    row = (
        f"| `{entry['file']}` | {entry['source']} | `{entry['license']}` | "
        f"{'YES — verify rights' if entry.get('reviewRequired') else 'No'} | "
        f"{entry.get('attribution') or entry.get('pageUrl', '')} |\n"
    )
    with credits_path.open("a", encoding="utf-8") as fh:
        fh.write(row)


def update_manifest(manifest_path: Path, entry: dict[str, Any]) -> None:
    if manifest_path.exists():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        data = {"schemaVersion": "1.0.0", "assets": []}
    data["assets"] = [a for a in data.get("assets", []) if a.get("file") != entry["file"]]
    data["assets"].append(entry)
    manifest_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def download_candidate(
    candidate: MediaCandidate,
    out_dir: Path,
    *,
    allow_network: bool,
    wav_48k: bool = False,
    max_mb: float | None = None,
    skip_probe: bool = False,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    default_limit = DEFAULT_MAX_AUDIO_BYTES if candidate.kind == "sfx" else DEFAULT_MAX_VIDEO_BYTES
    limit_bytes = int(max_mb * 1024 * 1024) if max_mb else default_limit
    raw_bytes, headers = http_get_bytes(
        candidate.media_url, allow_network=allow_network, max_bytes=limit_bytes, opener=opener
    )
    ctype = headers.get("content-type", "").lower()
    if "text/html" in ctype or raw_bytes[:15].lstrip().lower().startswith(b"<!doctype html"):
        raise MediaSourcingError(
            f"Endpoint {candidate.media_url} returned HTML instead of binary media (anti-bot or broken link)."
        )
    ext = Path(urllib.parse.urlsplit(candidate.media_url).path).suffix.lower()
    if ext not in {".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm", ".mov"}:
        ext = ".mp3" if candidate.kind == "sfx" else ".mp4"
    filename = f"{slugify(candidate.source)}-{slugify(candidate.title)}{ext}"
    dest = out_dir / filename
    dest.write_bytes(raw_bytes)
    probe_info = {"probed": False} if skip_probe else probe_media_file(dest)
    final_path = dest
    if wav_48k and candidate.kind == "sfx":
        wav_path = out_dir / f"{dest.stem}.wav"
        transcode_wav_48k(dest, wav_path)
        dest.unlink(missing_ok=True)
        final_path = wav_path
        probe_info = probe_media_file(final_path)

    entry = {
        "file": final_path.name,
        "path": str(final_path),
        "kind": candidate.kind,
        "source": candidate.source,
        "title": candidate.title,
        "license": candidate.license,
        "reviewRequired": candidate.review_required,
        "attribution": candidate.attribution,
        "pageUrl": candidate.page_url,
        "mediaUrl": candidate.media_url,
        "bytes": final_path.stat().st_size,
        "downloadedAt": datetime.now(timezone.utc).isoformat(),
        "probe": probe_info,
    }
    update_manifest(out_dir / "manifest.json", entry)
    append_credits(out_dir / "assets.credits.md", entry)
    return entry


def run_download(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = safe_output_path(args.out_dir)
    if args.url:
        creator_hosts = ("myinstants.com", "quicksounds.com", "memes.co.in", "playphrase.me", "getyarn.io", "memesrc.com")
        if args.mode != "creator" and any(h in args.url.lower() for h in creator_hosts):
            raise MediaSourcingError("Creator soundboard / meme / movie-quote URLs require `--mode creator`.")
        candidate = MediaCandidate(
            source=args.source or "direct-url",
            kind=args.kind,
            title=args.title or Path(urllib.parse.urlsplit(args.url).path).stem or "custom-asset",
            slug=slugify(args.title or "custom-asset"),
            page_url=args.url,
            media_url=args.url,
            license=args.license or ("soundboard-review" if args.mode == "creator" else "user-verified"),
            review_required=(args.mode == "creator" or not args.license),
        )
        entry = download_candidate(
            candidate, out_dir, allow_network=args.allow_network,
            wav_48k=args.wav_48k, max_mb=args.max_mb, skip_probe=args.skip_probe,
        )
        return {"downloaded": [entry]}

    # Search-first download (`--query`)
    ns = argparse.Namespace(
        query=args.query or "",
        sources=args.sources,
        mode=args.mode,
        region=args.region,
        category=args.category,
        limit=max(args.limit, 1),
        allow_network=args.allow_network,
    )
    search_res = run_search_sfx(ns) if args.kind == "sfx" else run_search_clips(ns)
    candidates = [MediaCandidate(**row) for row in search_res["results"][: args.top]]
    if not candidates:
        raise MediaSourcingError(f"No downloadable candidates matched query {args.query!r}")
    downloaded = [
        download_candidate(
            cand, out_dir, allow_network=args.allow_network,
            wav_48k=args.wav_48k, max_mb=args.max_mb, skip_probe=args.skip_probe,
        )
        for cand in candidates
    ]
    return {"downloaded": downloaded, "creditsFile": str(out_dir / "assets.credits.md")}


# ---------------------------------------------------------------------------
# Offline FFmpeg Synthetic Fallback SFX (inspired by sfx_generator principles)
# ---------------------------------------------------------------------------

SYNTH_RECIPES: dict[str, tuple[str, float, str]] = {
    "whoosh": (
        "anoisesrc=color=pink:duration=0.45,afade=t=in:st=0:d=0.14,afade=t=out:st=0.22:d=0.23,bandpass=f=900:width_type=h:width=750,volume=0.8",
        0.45,
        "Filtered pink-noise transition sweep",
    ),
    "impact": (
        "aevalsrc='0.7*sin(2*PI*(95-55*t)*t)*exp(-5.5*t)+0.25*random(0)*exp(-14*t)':d=0.55:s=48000",
        0.55,
        "Punchy sub-bass drop + transient snap",
    ),
    "ui-pop": (
        "aevalsrc='0.75*sin(2*PI*(520+260*t)*t)*exp(-22*t)':d=0.18:s=48000",
        0.18,
        "Short upward pitch-envelope bubble pop",
    ),
    "glitch": (
        "anoisesrc=color=white:duration=0.28,acrusher=bits=4:mode=log:mix=0.9,bandpass=f=1800:width_type=h:width=1600,afade=t=out:st=0.16:d=0.12",
        0.28,
        "Bitcrushed digital datamosh glitch burst",
    ),
    "riser": (
        "anoisesrc=color=pink:duration=1.20,afade=t=in:st=0.05:d=1.05,lowpass=f=3200,volume=0.5",
        1.20,
        "1.2s pre-drop tension swell",
    ),
    "sad-drop": (
        "aevalsrc='0.55*sin(2*PI*(340-110*t)*t)*exp(-2.8*t)':d=0.75:s=48000",
        0.75,
        "Downward pitch comedic fail drop",
    ),
}


def run_synth_fallback(args: argparse.Namespace) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MediaSourcingError("ffmpeg not found on PATH; cannot synthesize fallback SFX.")
    out_dir = safe_output_path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = list(SYNTH_RECIPES) if "all" in args.effects else args.effects
    created: list[dict[str, Any]] = []
    for name in names:
        if name not in SYNTH_RECIPES:
            raise MediaSourcingError(f"Unknown synthetic effect {name!r}; choose from {', '.join(SYNTH_RECIPES)} or all")
        expr, dur, desc = SYNTH_RECIPES[name]
        out_path = out_dir / f"synth-{name}.wav"
        cmd = [ffmpeg, "-y", "-f", "lavfi", "-i", expr, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise MediaSourcingError(f"FFmpeg synthesis failed for {name}: {proc.stderr.splitlines()[-3:]}")
        created.append({"effect": name, "path": str(out_path), "duration": dur, "license": "generated-cc0", "notes": desc})
    return {"synthesized": created}


# ---------------------------------------------------------------------------
# Transcript / Cut -> Meme & Retention Cue Planner (outputs sound_design v1 cues)
# ---------------------------------------------------------------------------

CREATOR_CUE_RULES: list[tuple[re.Pattern[str], str, str, str, float, bool]] = [
    # (keyword regex, cue category, primary search query, editorial fallback sound, gainDb, musicDrop)
    (re.compile(r"\b(what|wait|hold on|kya|hein|sach mein|really|seriously|bro)\b", re.I),
     "comedy-shock", "vine boom", "impact", -10.0, True),
    (re.compile(r"\b(fail|wrong|error|mistake|rip|broken|crash|gaya|khatam|bye)\b", re.I),
     "fail-stinger", "error sound effect", "sad-drop", -10.5, True),
    (re.compile(r"\b(money|rich|crore|lakh|million|profit|salary|paisa|cash)\b", re.I),
     "money-pop", "cha ching money", "ui-pop", -11.0, False),
    (re.compile(r"\b(secret|trick|hack|truth|actually|exposed|hidden|twist)\b", re.I),
     "plot-twist", "dramatic boom", "riser", -9.5, True),
    (re.compile(r"\b(crazy|insane|unbelievable|omg|baap re|shocking|wtf)\b", re.I),
     "reaction-meme", "bruh", "glitch", -10.0, True),
    (re.compile(r"\b(step|first|second|next|number|now|watch this|look)\b", re.I),
     "transition", "whoosh transition", "whoosh", -13.0, False),
]


def _srt_ts_to_sec(raw: str) -> float:
    clean = raw.replace(",", ".").strip()
    h, m, s = clean.split(":")
    return round(int(h) * 3600 + int(m) * 60 + float(s), 3)


def parse_transcript_segments(path: Path) -> list[dict[str, Any]]:
    raw = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(raw)
        segs = payload.get("segments") or payload.get("words") or (payload if isinstance(payload, list) else [])
        out: list[dict[str, Any]] = []
        for seg in segs:
            if not isinstance(seg, dict):
                continue
            start = seg.get("start") if seg.get("start") is not None else (float(seg.get("startMs", 0)) / 1000.0)
            end = seg.get("end") if seg.get("end") is not None else (float(seg.get("endMs", start * 1000)) / 1000.0)
            text = str(seg.get("text") or seg.get("word") or "").strip()
            if text:
                out.append({"start": round(float(start), 3), "end": round(float(end), 3), "text": text})
        return out
    segments: list[dict[str, Any]] = []
    body = re.sub(r"^WEBVTT.*?\n\n", "", raw, flags=re.DOTALL)
    for match in SRT_BLOCK_RE.finditer(body):
        text = " ".join(line.strip() for line in match.group("text").splitlines() if line.strip())
        if text:
            segments.append({
                "start": _srt_ts_to_sec(match.group("start")),
                "end": _srt_ts_to_sec(match.group("end")),
                "text": text,
            })
    return segments


def build_suggested_plan(
    segments: list[dict[str, Any]],
    *,
    cut_times: list[float] | None = None,
    mode: str = "creator",
    min_gap: float = 2.4,
    pattern_interrupt_sec: float = 4.0,
    sfx_dir: str = "sfx",
    use_synth_fallback: bool = True,
) -> dict[str, Any]:
    cues: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = []
    last_time = -999.0

    # Hook stinger rule (<1s opening pattern interrupt for creator mode)
    if segments and segments[0]["start"] <= 1.2 and mode == "creator":
        cue_id = "hook-001"
        t = round(max(0.05, segments[0]["start"]), 3)
        synth_file = f"{sfx_dir}/synth-whoosh.wav"
        cues.append({
            "id": cue_id,
            "at": t,
            "file": synth_file if use_synth_fallback else f"{sfx_dir}/hook-whoosh.mp3",
            "license": "generated-cc0" if use_synth_fallback else "pending-search",
            "gainDb": -11.5,
            "align": "peak",
        })
        recommendations.append({
            "cueId": cue_id,
            "at": t,
            "reason": "Opening <1s hook energy without black fade-in",
            "searchQuery": "whoosh impact",
            "preferredSources": ["mixkit-sfx", "myinstants"] if mode == "creator" else ["mixkit-sfx"],
            "musicDrop": False,
            "cutawayIdea": "Quick hook caption + zoom punch-in",
        })
        last_time = t

    for seg in segments:
        t = float(seg["start"])
        if t - last_time < min_gap:
            continue
        matched = None
        for pattern, cat, query, synth_name, gain_db, music_drop in CREATOR_CUE_RULES:
            if pattern.search(seg["text"]):
                matched = (cat, query, synth_name, gain_db, music_drop)
                break
        if matched:
            cat, query, synth_name, gain_db, music_drop = matched
            cue_id = f"{cat}-{len(cues) + 1:03d}"
            sfx_name = synth_name if (mode == "editorial" or use_synth_fallback) else slugify(query)
            cues.append({
                "id": cue_id,
                "at": round(t, 3),
                "file": f"{sfx_dir}/synth-{sfx_name}.wav" if use_synth_fallback else f"{sfx_dir}/{sfx_name}.mp3",
                "license": "generated-cc0" if use_synth_fallback else "pending-search",
                "gainDb": gain_db,
                "align": "peak",
            })
            recommendations.append({
                "cueId": cue_id,
                "at": round(t, 3),
                "matchedLine": seg["text"],
                "category": cat,
                "searchQuery": query if mode == "creator" else synth_name,
                "preferredSources": (["myinstants", "quicksounds", "mixkit-sfx"] if mode == "creator" else ["mixkit-sfx"]),
                "musicDrop": music_drop,
                "cutawayIdea": "2s reaction meme cutaway or PiP punch" if mode == "creator" else "Supporting B-roll or UI callout",
            })
            last_time = t
        elif pattern_interrupt_sec > 0 and (t - last_time) >= pattern_interrupt_sec:
            cue_id = f"pace-{len(cues) + 1:03d}"
            cues.append({
                "id": cue_id,
                "at": round(t, 3),
                "file": f"{sfx_dir}/synth-ui-pop.wav" if use_synth_fallback else f"{sfx_dir}/ui-pop.mp3",
                "license": "generated-cc0" if use_synth_fallback else "pending-search",
                "gainDb": -13.0,
                "align": "peak",
            })
            recommendations.append({
                "cueId": cue_id,
                "at": round(t, 3),
                "matchedLine": seg["text"],
                "category": "pattern-interrupt",
                "searchQuery": "ui pop",
                "preferredSources": ["mixkit-sfx"],
                "musicDrop": False,
                "cutawayIdea": "Reframe / B-roll switch / keyword pop to prevent retention drop",
            })
            last_time = t

    for cut in (cut_times or []):
        if any(abs(float(c["at"]) - cut) < min_gap for c in cues):
            continue
        cue_id = f"cut-{len(cues) + 1:03d}"
        cues.append({
            "id": cue_id,
            "at": round(float(cut), 3),
            "file": f"{sfx_dir}/synth-whoosh.wav" if use_synth_fallback else f"{sfx_dir}/whoosh.mp3",
            "license": "generated-cc0" if use_synth_fallback else "pending-search",
            "gainDb": -13.5,
            "align": "peak",
        })

    cues.sort(key=lambda item: item["at"])
    cue_sheet = {
        "schemaVersion": "1.0.0",
        "cues": cues,
        "duck": {"enabled": True, "thresholdDb": -30, "ratio": 6, "attackMs": 20, "releaseMs": 250},
        "loudness": {"integrated": -14, "truePeak": -1.5, "lra": 11},
    }
    return {
        "mode": mode,
        "cueSheet": cue_sheet,
        "recommendations": recommendations,
        "notes": [
            "Keep SFX peaks <= -8 dB to -13 dB relative to dialogue peak to avoid listener startle (+7 dB rule).",
            "When `musicDrop` is true, mute/fade out background music 150ms before the punchline for comedic contrast.",
        ],
    }


def run_suggest_cues(args: argparse.Namespace) -> dict[str, Any]:
    transcript_path = Path(args.transcript)
    if not transcript_path.is_file():
        raise MediaSourcingError(f"Transcript file not found: {transcript_path}")
    segments = parse_transcript_segments(transcript_path)
    cut_times = [float(x) for x in (args.cuts or [])]
    plan = build_suggested_plan(
        segments,
        cut_times=cut_times,
        mode=args.mode,
        min_gap=args.min_gap,
        pattern_interrupt_sec=args.pattern_interrupt,
        sfx_dir=args.sfx_dir,
        use_synth_fallback=not args.no_synth_paths,
    )
    if args.out_cues:
        out_cues = safe_output_path(args.out_cues)
        out_cues.parent.mkdir(parents=True, exist_ok=True)
        out_cues.write_text(json.dumps(plan["cueSheet"], indent=2) + "\n", encoding="utf-8")
    return plan


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_site_urls(query: str, *, mode: str = "creator", region: str = "in") -> dict[str, Any]:
    """Generate clean search URLs and safe agent-browser commands without guessing private endpoints."""
    q = query.strip() or "reaction"
    q_plus = urllib.parse.quote_plus(q)
    q_path = urllib.parse.quote(q)
    entries: list[dict[str, Any]] = []
    if mode == "creator":
        for key, meta in BROWSER_CLIP_SITES.items():
            url = meta["url_template"].format(q=q_plus, q_path=q_path)
            entries.append({
                "id": key,
                "name": meta["name"],
                "searchUrl": url,
                "apiSupported": meta["api_supported"],
                "bestFor": meta["best_for"],
                "license": meta["license"],
                "agentBrowserWorkflow": [
                    f'agent-browser open "{url}"',
                    "agent-browser wait --load networkidle",
                    "agent-browser snapshot -i",
                    "# STOP if page displays Cloudflare/Turnstile/CAPTCHA ('Just a moment' / 'Verify you are human').",
                    "# Inspect <video src> or direct download URL via accessibility refs / eval, then download with media_sourcing.py --url",
                ],
            })
        entries.extend([
            {
                "id": "myinstants",
                "name": "MyInstants",
                "searchUrl": f"https://www.myinstants.com/en/search/?name={q_plus}",
                "trendingUrl": REGIONAL_MYINSTANTS.get(region, REGIONAL_MYINSTANTS["global"]),
                "apiSupported": True,
                "bestFor": "Meme & regional soundboard MP3s",
                "license": "soundboard-review",
            },
            {
                "id": "quicksounds",
                "name": "QuickSounds",
                "searchUrl": f"https://quicksounds.com/search/filter/tracks/{q_path}",
                "apiSupported": True,
                "bestFor": "Meme / anime / viral MP3 tracks",
                "license": "soundboard-review",
            },
        ])
    entries.extend([
        {
            "id": "mixkit-video",
            "name": "Mixkit Free Stock Video",
            "searchUrl": f"https://mixkit.co/free-stock-video/{slugify(q)}/",
            "apiSupported": True,
            "bestFor": "Clean royalty-free reaction & B-roll MP4s (safe for corporate & editorial)",
            "license": "mixkit-free",
        },
        {
            "id": "commons-video",
            "name": "Wikimedia Commons Video",
            "searchUrl": f"https://commons.wikimedia.org/w/index.php?search=filetype:video+{q_plus}",
            "apiSupported": True,
            "bestFor": "Public-domain / CC-licensed real footage",
            "license": "cc-or-pd",
        },
        {
            "id": "archive-video",
            "name": "Internet Archive Movies",
            "searchUrl": f"https://archive.org/search?query=mediatype%3Amovies+AND+{q_plus}",
            "apiSupported": True,
            "bestFor": "Public-domain films, cartoons, and vintage meme clips",
            "license": "archive-check",
        },
    ])
    return {"query": q, "mode": mode, "sites": entries}


NEED_PROFILES: list[tuple[re.Pattern[str], dict[str, Any]]] = [
    (
        re.compile(r"\b(corporate|saas|product demo|b2b|client|pitch|documentary|investor|tutorial|clean)\b", re.I),
        {
            "category": "clean-editorial",
            "recommendedMode": "editorial",
            "clipSources": ["mixkit-video", "commons-video", "archive-video"],
            "sfxSources": ["mixkit-sfx", "openverse"],
            "overlayMode": "cutaway",
            "recommendedGainDb": -14.0,
            "pacingIntervalSec": 6.0,
            "rationale": "Commercial/client intent detected — block soundboard memes and copyrighted movie quotes automatically.",
        },
    ),
    (
        re.compile(r"\b(green\s*screen|chroma|overlay|subscribe button|explosion|meme template|indian meme|desi|hinglish|bollywood|akshay|cid|hera pheri)\b", re.I),
        {
            "category": "indian-or-template-meme",
            "recommendedMode": "creator",
            "clipSources": ["memes-co-in", "mixkit-video"],
            "sfxSources": ["myinstants", "quicksounds"],
            "overlayMode": "chroma",
            "recommendedGainDb": -10.0,
            "pacingIntervalSec": 3.0,
            "rationale": "Indian / green-screen meme template intent — route first to `memes.co.in` API & MyInstants (`--region in`), composite with `video_ops.py overlay --mode chroma` or `cutaway`.",
        },
    ),
    (
        re.compile(r"\b(movie quote|dialogue|scene quote|sitcom|seinfeld|the office|simpsons|sopranos|playphrase|getyarn|memesrc|punchline clip)\b", re.I),
        {
            "category": "movie-or-tv-quote",
            "recommendedMode": "creator",
            "clipSources": ["playphrase", "memesrc", "getyarn", "archive-video"],
            "sfxSources": ["myinstants", "quicksounds", "mixkit-sfx"],
            "overlayMode": "cutaway",
            "recommendedGainDb": -9.0,
            "pacingIntervalSec": 3.5,
            "rationale": "Exact dialogue/movie quote cut intent — inspect PlayPhrase.me or memeSRC via `agent-browser` (or Yarn if user clears Cloudflare gate), trim exact line, duck music out during quote.",
        },
    ),
    (
        re.compile(r"\b(reel|short|tiktok|youtube|vlog|gaming|roast|reaction|commentary|retention|meme)\b", re.I),
        {
            "category": "creator-retention-meme",
            "recommendedMode": "creator",
            "clipSources": ["memes-co-in", "mixkit-video", "archive-video", "commons-video"],
            "sfxSources": ["myinstants", "quicksounds", "mixkit-sfx"],
            "overlayMode": "pip",
            "recommendedGainDb": -10.5,
            "pacingIntervalSec": 3.0,
            "rationale": "Creator Reels/Shorts/YouTube retention edit — combine peak-aligned MyInstants/QuickSounds hits (`<= -10 dB` under voice) with 2-4s reaction PiPs/cutaways.",
        },
    ),
]


NEED_STOPWORDS = frozenset({
    "with", "and", "for", "the", "this", "that", "from", "into", "reel", "reels", "short", "shorts",
    "video", "videos", "youtube", "edit", "meme", "memes", "template", "green", "screen", "indian",
    "hinglish", "creator", "make", "add", "clip", "clips", "sound", "audio", "sfx", "want", "need",
})


def analyze_creator_need(
    prompt_text: str = "",
    *,
    transcript_path: str | None = None,
    region: str = "in",
) -> dict[str, Any]:
    """Classify the editing brief + optional transcript into concrete sourcing routes and search queries."""
    combined = prompt_text.strip()
    transcript_segments: list[dict[str, Any]] = []
    if transcript_path:
        tpath = Path(transcript_path)
        if not tpath.is_file():
            raise MediaSourcingError(f"Transcript file not found: {tpath}")
        transcript_segments = parse_transcript_segments(tpath)
        combined = f"{combined}\n" + " ".join(seg["text"] for seg in transcript_segments[:60])

    profile = NEED_PROFILES[-1][1]
    for pattern, candidate_profile in NEED_PROFILES:
        if pattern.search(combined):
            profile = candidate_profile
            break

    queries: list[str] = []
    prompt_tokens = [
        tok for tok in re.findall(r"[A-Za-z0-9']+", prompt_text)
        if len(tok) > 2 and tok.lower() not in NEED_STOPWORDS
    ]
    if prompt_tokens:
        queries.append(" ".join(prompt_tokens[:3]))
    for kw_pat, _, q_term, _, _, _ in CREATOR_CUE_RULES:
        if kw_pat.search(combined) and q_term not in queries:
            queries.append(q_term)
    if not queries:
        queries = ["shocked reaction", "whoosh transition", "vine boom"]

    mode = profile["recommendedMode"]
    plan = build_suggested_plan(transcript_segments, mode=mode) if transcript_segments else None
    site_map = build_site_urls(queries[0], mode=mode, region=region)
    return {
        "prompt": prompt_text.strip(),
        "diagnosis": profile,
        "suggestedSearchQueries": queries[:6],
        "recommendedWorkflowSteps": [
            f"1. Run in `--mode {mode}` (keeps clean client projects insulated from meme assets).",
            f"2. Direct API/HTML search first: `media_sourcing.py search-clips \"{queries[0]}\" --mode {mode} --allow-network` & `search-sfx`.",
            "3. For SPA quote sites (playphrase.me / memesrc.com), use `agent-browser` on the URLs from `siteUrls` (stop immediately if a CAPTCHA/Cloudflare gate appears).",
            f"4. Composite visual inserts cleanly via `video_ops.py overlay --mode {profile['overlayMode']}` and audio cues via `sound_design.py render`.",
        ],
        "siteUrls": site_map["sites"],
        "cuePreview": plan["recommendations"][:8] if plan else [],
    }


def run_site_urls(args: argparse.Namespace) -> dict[str, Any]:
    return build_site_urls(args.query, mode=args.mode, region=args.region)


def run_analyze_need(args: argparse.Namespace) -> dict[str, Any]:
    return analyze_creator_need(args.prompt, transcript_path=args.transcript, region=args.region)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media_sourcing.py",
        description="Search/download meme SFX & free B-roll clips and generate sound_design cues cleanly.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common_mode(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--mode",
            choices=["editorial", "creator"],
            default="editorial",
            help="Use `editorial` (default-safe clean SFX/stock) or `creator` (opt-in MyInstants/QuickSounds memes).",
        )
        p.add_argument(
            "--allow-network",
            action="store_true",
            help="Required opt-in flag before performing any HTTPS request.",
        )

    p_sfx = sub.add_parser("search-sfx", help="Search meme soundboards (creator mode) and clean SFX libraries.")
    add_common_mode(p_sfx)
    p_sfx.add_argument("query", nargs="?", default="", help="Search terms (empty = regional/category trending)")
    p_sfx.add_argument("--sources", nargs="+", default=["auto"], help="Sources or 'auto'")
    p_sfx.add_argument("--region", default="in", choices=list(REGIONAL_MYINSTANTS), help="MyInstants regional chart (default: in)")
    p_sfx.add_argument("--category", default=None, help="Optional category/tag filter")
    p_sfx.add_argument("--limit", type=int, default=10, help="Max results per source")

    p_clip = sub.add_parser("search-clips", help="Search free stock, Wikimedia Commons, and Internet Archive video clips.")
    add_common_mode(p_clip)
    p_clip.add_argument("query", nargs="?", default="reaction", help="Clip / emotion / B-roll query")
    p_clip.add_argument("--sources", nargs="+", default=["auto"], help="Sources or 'auto'")
    p_clip.add_argument("--limit", type=int, default=8, help="Max results per source")

    p_dl = sub.add_parser("download", help="Download curated SFX/clip assets, validate with ffprobe, and write credits.")
    add_common_mode(p_dl)
    p_dl.add_argument("--kind", choices=["sfx", "clip"], default="sfx")
    p_dl.add_argument("--url", default=None, help="Direct HTTPS media URL to download")
    p_dl.add_argument("--query", default=None, help="Search query when not supplying --url")
    p_dl.add_argument("--sources", nargs="+", default=["auto"])
    p_dl.add_argument("--region", default="in", choices=list(REGIONAL_MYINSTANTS))
    p_dl.add_argument("--category", default=None)
    p_dl.add_argument("--source", default=None, help="Source label when using --url")
    p_dl.add_argument("--title", default=None, help="Friendly asset title when using --url")
    p_dl.add_argument("--license", default=None, help="Explicit license tag when using --url")
    p_dl.add_argument("--out-dir", default="sourced-media", help="Workspace-relative output folder")
    p_dl.add_argument("--top", type=int, default=1, help="Number of top search hits to download (default: 1)")
    p_dl.add_argument("--limit", type=int, default=8, help="Search pool size")
    p_dl.add_argument("--max-mb", type=float, default=None, help="Override size cap in MB")
    p_dl.add_argument("--wav-48k", action="store_true", help="Convert downloaded SFX to 48kHz stereo PCM WAV")
    p_dl.add_argument("--skip-probe", action="store_true", help="Skip ffprobe verification (metadata-only tests)")

    p_synth = sub.add_parser("synth-fallback", help="Render offline CC0 FFmpeg SFX staples (whoosh, impact, ui-pop, glitch, riser, sad-drop).")
    p_synth.add_argument("--out-dir", default="sfx", help="Output folder")
    p_synth.add_argument("--effects", nargs="+", default=["all"], help="Effect names or 'all'")

    p_sug = sub.add_parser("suggest-cues", help="Match SRT/VTT/Whisper transcripts to SFX cues & meme cutaway suggestions.")
    p_sug.add_argument("transcript", help="Path to .srt, .vtt, or Whisper JSON")
    p_sug.add_argument("--mode", choices=["editorial", "creator"], default="creator")
    p_sug.add_argument("--min-gap", type=float, default=2.4, help="Minimum seconds between consecutive SFX hits")
    p_sug.add_argument("--pattern-interrupt", type=float, default=4.0, help="Max quiet stretch before pacing cue (0 disables)")
    p_sug.add_argument("--cuts", nargs="*", default=[], help="Optional cut timestamps in seconds")
    p_sug.add_argument("--sfx-dir", default="sfx", help="Relative SFX folder inside cue paths")
    p_sug.add_argument("--no-synth-paths", action="store_true", help="Emit .mp3 placeholder filenames instead of synth-*.wav")
    p_sug.add_argument("--out-cues", default=None, help="Optional file path to save sound_design.py cues.json")

    p_urls = sub.add_parser("site-urls", help="Generate creator search URLs & agent-browser workflow commands (memes.co.in, playphrase.me, getyarn.io, memesrc.com, etc.).")
    p_urls.add_argument("query", nargs="?", default="reaction", help="Quote or meme search phrase")
    p_urls.add_argument("--mode", choices=["editorial", "creator"], default="creator")
    p_urls.add_argument("--region", default="in", choices=list(REGIONAL_MYINSTANTS))

    p_need = sub.add_parser("analyze-need", help="Diagnose editing brief + transcript to choose editorial vs creator mode, sites, and overlay strategy.")
    p_need.add_argument("prompt", nargs="?", default="", help="Project description or editing goal")
    p_need.add_argument("--transcript", default=None, help="Optional .srt/.vtt/Whisper JSON path")
    p_need.add_argument("--region", default="in", choices=list(REGIONAL_MYINSTANTS))

    return parser


HANDLERS = {
    "search-sfx": run_search_sfx,
    "search-clips": run_search_clips,
    "download": run_download,
    "synth-fallback": run_synth_fallback,
    "suggest-cues": run_suggest_cues,
    "site-urls": run_site_urls,
    "analyze-need": run_analyze_need,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = HANDLERS[args.command](args)
    except MediaSourcingError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
