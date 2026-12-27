"""Search and download free CC0 HDRIs, PBR textures, and 3D models from Poly Haven."""

from __future__ import annotations

import argparse
import json
import ssl
import urllib.request
from pathlib import Path

try:
    import certifi

    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = None

USER_AGENT = "yt-coding-video-director/1.0 (https://polyhaven.com)"


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"user-agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30, context=SSL_CONTEXT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"user-agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60, context=SSL_CONTEXT) as resp:
        dest.write_bytes(resp.read())


def search_assets(asset_type: str, query: str, limit: int = 10) -> list[dict]:
    assets = fetch_json(f"https://api.polyhaven.com/assets?t={asset_type}")
    q_terms = [t.lower() for t in query.split() if t.strip()]
    hits = []
    for aid, info in assets.items():
        blob = " ".join(
            [aid, info.get("name", ""), *info.get("tags", []), *info.get("categories", [])]
        ).lower()
        if all(t in blob for t in q_terms):
            hits.append(
                {
                    "id": aid,
                    "name": info.get("name"),
                    "tags": info.get("tags", []),
                    "categories": info.get("categories", []),
                    "download_count": info.get("download_count", 0),
                }
            )
    hits.sort(key=lambda x: x["download_count"], reverse=True)
    return hits[:limit]


def download_asset(asset_id: str, kind: str, resolution: str, out_dir: Path) -> dict:
    files = fetch_json(f"https://api.polyhaven.com/files/{asset_id}")
    downloaded = []
    asset_dir = out_dir / asset_id

    if kind == "hdris":
        hdri_block = files.get("hdri", {}).get(resolution, {})
        hdr_info = hdri_block.get("hdr") or hdri_block.get("exr")
        if not hdr_info:
            raise RuntimeError(f"Resolution {resolution!r} not found for HDRI {asset_id}")
        url = hdr_info["url"]
        dest = asset_dir / Path(url.split("?")[0]).name
        download_file(url, dest)
        downloaded.append(str(dest))

    elif kind == "textures":
        for map_name in ("Diffuse", "Rough", "nor_gl", "Displacement", "AO"):
            map_block = files.get(map_name, {}).get(resolution, {})
            fmt_info = map_block.get("jpg") or map_block.get("png")
            if fmt_info:
                url = fmt_info["url"]
                dest = asset_dir / Path(url.split("?")[0]).name
                download_file(url, dest)
                downloaded.append(str(dest))
    elif kind == "models":
        gltf_block = files.get("gltf", {}).get(resolution, {}).get("gltf")
        if gltf_block:
            url = gltf_block["url"]
            dest = asset_dir / Path(url.split("?")[0]).name
            download_file(url, dest)
            downloaded.append(str(dest))
            for rel, extra in (gltf_block.get("include") or {}).items():
                edest = asset_dir / rel
                download_file(extra["url"], edest)
                downloaded.append(str(edest))

    return {
        "id": asset_id,
        "kind": kind,
        "resolution": resolution,
        "license": "CC0 1.0 Universal (Poly Haven)",
        "source_url": f"https://polyhaven.com/a/{asset_id}",
        "files": downloaded,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Search and download CC0 assets from Poly Haven.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sp_search = sub.add_parser("search")
    sp_search.add_argument("--type", default="hdris", choices=["hdris", "textures", "models"])
    sp_search.add_argument("--query", required=True)
    sp_search.add_argument("--limit", type=int, default=8)

    sp_get = sub.add_parser("get")
    sp_get.add_argument("--id", required=True)
    sp_get.add_argument("--type", default="hdris", choices=["hdris", "textures", "models"])
    sp_get.add_argument("--res", default="2k")
    sp_get.add_argument("--out-dir", required=True)

    args = parser.parse_args()
    if args.cmd == "search":
        print(json.dumps(search_assets(args.type, args.query, args.limit), indent=2))
    elif args.cmd == "get":
        res = download_asset(args.id, args.type, args.res, Path(args.out_dir).resolve())
        print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

