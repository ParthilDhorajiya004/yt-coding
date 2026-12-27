"""Search, download, verify, and log free-licence real stock media (Rule 3 & Rule 8).

Zero paid APIs or keys required.
Supports:
- Wikimedia Commons real photos & videos (free public API, license metadata checked)
- Openverse public images API (free public API, commercial-ok CC/PD filters)
- Optional free Pexels / Pixabay REST search if PEXELS_API_KEY / PIXABAY_API_KEY env var exists
- Local asset inspection (ffprobe) & attribution logging into a project's sources.json
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import certifi

    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = None

USER_AGENT = "yt-coding-video-director/1.0 (https://commons.wikimedia.org)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
OPENVERSE_API = "https://api.openverse.org/v1/images/"
ALLOWED_LICENSE_RE = re.compile(
    r"(public domain|^pd\b|^pd-|cc0|cc[- ]by(?!.*\bnc\b)(?!.*\bnd\b)|cc-zero|pdm)",
    re.IGNORECASE,
)


def _http_json(url: str, headers: dict[str, str] | None = None, retries: int = 3) -> dict:
    import time

    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=30, context=SSL_CONTEXT) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503, 504) and attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            code = err.get("code", "")
            if "too-busy" in code and attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"API error ({code}): {err.get('info', err)}")
        return data
    raise RuntimeError(f"Request failed after {retries} retries: {url}")


def _clean_html(raw: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", raw or "")).strip()


def _is_license_safe(license_text: str) -> bool:
    if not license_text:
        return False
    low = license_text.lower()
    if "nc" in re.findall(r"[a-z]+", low) or "nd" in re.findall(r"[a-z]+", low):
        return False
    return bool(ALLOWED_LICENSE_RE.search(license_text))


def search_commons(query: str, media_type: str = "image", limit: int = 10) -> list[dict]:
    """Search Wikimedia Commons for real photos or videos of a specific place/subject."""
    search_q = query if media_type == "image" else f"{query} filetype:video"
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": search_q,
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "2160",
    }
    data = _http_json(f"{COMMONS_API}?{urllib.parse.urlencode(params)}")
    pages = sorted((data.get("query") or {}).get("pages", []), key=lambda p: p.get("index", 0))
    results: list[dict] = []
    for page in pages:
        ii = (page.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        if media_type == "video" and not mime.startswith("video/"):
            continue
        if media_type == "image" and not mime.startswith("image/"):
            continue
        md = ii.get("extmetadata", {})
        license_name = _clean_html(md.get("LicenseShortName", {}).get("value")) or _clean_html(
            md.get("UsageTerms", {}).get("value")
        )
        credit = _clean_html(md.get("Artist", {}).get("value")) or _clean_html(
            md.get("Credit", {}).get("value")
        )
        results.append(
            {
                "provider": "wikimedia_commons",
                "media_type": media_type,
                "title": page.get("title"),
                "width": ii.get("width"),
                "height": ii.get("height"),
                "duration_sec": ii.get("duration"),
                "mime": mime,
                "license": license_name,
                "license_safe": _is_license_safe(license_name),
                "credit": credit[:120],
                "source_url": ii.get("descriptionurl"),
                "download_url": ii.get("url") if media_type == "video" else (ii.get("thumburl") or ii.get("url")),
                "description": _clean_html(md.get("ImageDescription", {}).get("value"))[:180],
            }
        )
    return results


def search_commons_category(category: str, limit: int = 12) -> list[dict]:
    """List files in a specific Wikimedia Commons Category without CirrusSearch."""
    cat = category if category.startswith("Category:") else f"Category:{category}"
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "categorymembers",
        "gcmtitle": cat,
        "gcmtype": "file",
        "gcmlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "2160",
    }
    data = _http_json(f"{COMMONS_API}?{urllib.parse.urlencode(params)}")
    pages = (data.get("query") or {}).get("pages", [])
    results: list[dict] = []
    for page in pages:
        ii = (page.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        if not (mime.startswith("image/") or mime.startswith("video/")):
            continue
        md = ii.get("extmetadata", {})
        license_name = _clean_html(md.get("LicenseShortName", {}).get("value")) or _clean_html(
            md.get("UsageTerms", {}).get("value")
        )
        credit = _clean_html(md.get("Artist", {}).get("value")) or _clean_html(
            md.get("Credit", {}).get("value")
        )
        media_type = "video" if mime.startswith("video/") else "image"
        results.append(
            {
                "provider": "wikimedia_commons_cat",
                "media_type": media_type,
                "title": page.get("title"),
                "width": ii.get("width"),
                "height": ii.get("height"),
                "duration_sec": ii.get("duration"),
                "mime": mime,
                "license": license_name,
                "license_safe": _is_license_safe(license_name),
                "credit": credit[:120],
                "source_url": ii.get("descriptionurl"),
                "download_url": ii.get("url") if media_type == "video" else (ii.get("thumburl") or ii.get("url")),
                "description": _clean_html(md.get("ImageDescription", {}).get("value"))[:180],
            }
        )
    return results


def search_openverse(query: str, limit: int = 10) -> list[dict]:
    """Search Openverse CC0/PD/CC-BY photos without requiring an API key."""
    params = {
        "q": query,
        "page_size": str(min(limit, 20)),
        "license_type": "commercial,modification",
    }
    data = _http_json(f"{OPENVERSE_API}?{urllib.parse.urlencode(params)}")
    results: list[dict] = []
    for item in data.get("results", []):
        lic = f"{item.get('license', '').upper()} {item.get('license_version', '')}".strip()
        results.append(
            {
                "provider": f"openverse:{item.get('source', 'unknown')}",
                "media_type": "image",
                "title": item.get("title"),
                "width": item.get("width"),
                "height": item.get("height"),
                "duration_sec": None,
                "mime": item.get("filetype"),
                "license": lic,
                "license_safe": _is_license_safe(lic) or item.get("license") in {"cc0", "pdm", "by", "by-sa"},
                "credit": (item.get("creator") or "")[:120],
                "source_url": item.get("foreign_landing_url"),
                "download_url": item.get("url"),
                "description": (item.get("title") or "")[:180],
            }
        )
    return results


def search_pexels(query: str, media_type: str = "video", limit: int = 10) -> list[dict]:
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "PEXELS_API_KEY env var not set. Pexels API is free if you register, "
            "or download verified Pexels/Mixkit/Pixabay clips manually and log with 'record'."
        )
    endpoint = (
        f"https://api.pexels.com/videos/search?query={urllib.parse.quote(query)}&per_page={limit}"
        if media_type == "video"
        else f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&per_page={limit}"
    )
    data = _http_json(endpoint, headers={"Authorization": api_key})
    out: list[dict] = []
    if media_type == "video":
        for v in data.get("videos", []):
            files = sorted(v.get("video_files", []), key=lambda f: f.get("width", 0), reverse=True)
            best = files[0] if files else {}
            out.append(
                {
                    "provider": "pexels",
                    "media_type": "video",
                    "title": f"Pexels Video {v.get('id')}",
                    "width": best.get("width") or v.get("width"),
                    "height": best.get("height") or v.get("height"),
                    "duration_sec": v.get("duration"),
                    "mime": best.get("file_type", "video/mp4"),
                    "license": "Pexels License (Free, no attribution required)",
                    "license_safe": True,
                    "credit": (v.get("user") or {}).get("name", "Pexels Creator"),
                    "source_url": v.get("url"),
                    "download_url": best.get("link"),
                    "description": query,
                }
            )
    else:
        for p in data.get("photos", []):
            out.append(
                {
                    "provider": "pexels",
                    "media_type": "image",
                    "title": p.get("alt") or f"Pexels Photo {p.get('id')}",
                    "width": p.get("width"),
                    "height": p.get("height"),
                    "duration_sec": None,
                    "mime": "image/jpeg",
                    "license": "Pexels License (Free, no attribution required)",
                    "license_safe": True,
                    "credit": p.get("photographer", "Pexels Photographer"),
                    "source_url": p.get("url"),
                    "download_url": (p.get("src") or {}).get("original"),
                    "description": p.get("alt") or query,
                }
            )
    return out


def search_pixabay(query: str, media_type: str = "video", limit: int = 10) -> list[dict]:
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "PIXABAY_API_KEY env var not set. Pixabay API is free if you register, "
            "or download verified Pixabay/Mixkit/Pexels clips manually and log with 'record'."
        )
    base = "https://pixabay.com/api/videos/" if media_type == "video" else "https://pixabay.com/api/"
    url = f"{base}?key={urllib.parse.quote(api_key)}&q={urllib.parse.quote(query)}&per_page={max(3, min(limit, 50))}"
    data = _http_json(url)
    out: list[dict] = []
    for hit in data.get("hits", []):
        if media_type == "video":
            videos = hit.get("videos") or {}
            best = videos.get("large") or videos.get("medium") or videos.get("small") or {}
            out.append(
                {
                    "provider": "pixabay",
                    "media_type": "video",
                    "title": hit.get("tags") or f"Pixabay Video {hit.get('id')}",
                    "width": best.get("width"),
                    "height": best.get("height"),
                    "duration_sec": hit.get("duration"),
                    "mime": "video/mp4",
                    "license": "Pixabay Content License (Free, no attribution required)",
                    "license_safe": True,
                    "credit": hit.get("user", "Pixabay Creator"),
                    "source_url": hit.get("pageURL"),
                    "download_url": best.get("url"),
                    "description": hit.get("tags") or query,
                }
            )
        else:
            out.append(
                {
                    "provider": "pixabay",
                    "media_type": "image",
                    "title": hit.get("tags") or f"Pixabay Image {hit.get('id')}",
                    "width": hit.get("imageWidth"),
                    "height": hit.get("imageHeight"),
                    "duration_sec": None,
                    "mime": "image/jpeg",
                    "license": "Pixabay Content License (Free, no attribution required)",
                    "license_safe": True,
                    "credit": hit.get("user", "Pixabay Creator"),
                    "source_url": hit.get("pageURL"),
                    "download_url": hit.get("largeImageURL"),
                    "description": hit.get("tags") or query,
                }
            )
    return out


def probe_media(path: Path) -> dict:
    """Inspect local video/image metadata via ffprobe when available."""
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}
    info = json.loads(proc.stdout)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "width": v_stream.get("width"),
        "height": v_stream.get("height"),
        "codec": v_stream.get("codec_name"),
        "fps": v_stream.get("r_frame_rate"),
        "duration_sec": float(info.get("format", {}).get("duration", 0) or 0),
        "has_audio": a_stream is not None,
    }


def append_source_record(sources_file: Path, record: dict) -> None:
    sources_file.parent.mkdir(parents=True, exist_ok=True)
    if sources_file.exists():
        data = json.loads(sources_file.read_text(encoding="utf-8"))
        if isinstance(data, list):
            data = {"assets": data}
    else:
        data = {"assets": []}
    assets = data.setdefault("assets", [])
    assets = [a for a in assets if a.get("local_file") != record.get("local_file")]
    assets.append(record)
    data["assets"] = assets
    sources_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def download_url(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=90, context=SSL_CONTEXT) as resp:
        dest.write_bytes(resp.read())


def main() -> int:
    parser = argparse.ArgumentParser(description="Search, download, and log free-licence real stock media.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sp_search = sub.add_parser("search", help="Search free stock / Commons archives")
    sp_search.add_argument("--source", default="commons", choices=["commons", "commons-cat", "openverse", "pexels", "pixabay"])
    sp_search.add_argument("--type", default="image", choices=["image", "video"])
    sp_search.add_argument("--query", required=True)
    sp_search.add_argument("--limit", type=int, default=8)
    sp_search.add_argument("--only-safe", action="store_true", help="Only return verified free licenses")

    sp_dl = sub.add_parser("download", help="Download a URL and log attribution into sources.json")
    sp_dl.add_argument("--url", required=True)
    sp_dl.add_argument("--out", required=True, help="Destination file path")
    sp_dl.add_argument("--sources-json", help="Optional path to project sources.json")
    sp_dl.add_argument("--source-url", required=True, help="Origin page URL for attribution")
    sp_dl.add_argument("--license", required=True)
    sp_dl.add_argument("--credit", default="")
    sp_dl.add_argument("--depicted-place", required=True, help="Exact real place/subject shown (Rule 3)")

    sp_rec = sub.add_parser("record", help="Verify a manually saved local clip/photo and log into sources.json")
    sp_rec.add_argument("--file", required=True)
    sp_rec.add_argument("--sources-json", required=True)
    sp_rec.add_argument("--source-url", required=True)
    sp_rec.add_argument("--license", required=True)
    sp_rec.add_argument("--credit", default="")
    sp_rec.add_argument("--depicted-place", required=True)

    args = parser.parse_args()

    if args.cmd == "search":
        if args.source == "commons":
            rows = search_commons(args.query, media_type=args.type, limit=args.limit)
        elif args.source == "commons-cat":
            rows = search_commons_category(args.query, limit=args.limit)
        elif args.source == "openverse":
            rows = search_openverse(args.query, limit=args.limit)
        elif args.source == "pexels":
            rows = search_pexels(args.query, media_type=args.type, limit=args.limit)
        else:
            rows = search_pixabay(args.query, media_type=args.type, limit=args.limit)
        if args.only_safe:
            rows = [r for r in rows if r.get("license_safe")]
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "download":
        dest = Path(args.out)
        download_url(args.url, dest)
        meta = probe_media(dest)
        rec = {
            "local_file": str(dest),
            "download_url": args.url,
            "source_url": args.source_url,
            "license": args.license,
            "credit": args.credit,
            "depicted_place": args.depicted_place,
            "probe": meta,
        }
        if args.sources_json:
            append_source_record(Path(args.sources_json), rec)
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "record":
        fpath = Path(args.file)
        if not fpath.exists():
            raise FileNotFoundError(f"File not found: {fpath}")
        rec = {
            "local_file": str(fpath),
            "source_url": args.source_url,
            "license": args.license,
            "credit": args.credit,
            "depicted_place": args.depicted_place,
            "probe": probe_media(fpath),
        }
        append_source_record(Path(args.sources_json), rec)
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
