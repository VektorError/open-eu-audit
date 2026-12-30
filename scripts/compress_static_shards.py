#!/usr/bin/env python3
"""
Compress static official EU catalog shards (site/data/case_shards/**/*.json)
and organisation profile shards (site/data/orgs/*.json) into compact .json.gz
files (level 6, deterministic mtime=0) and remove uncompressed .json duplicates.

Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_DATA_DIR = ROOT_DIR / "site" / "data"


def compress_tree(target_dir: Path) -> tuple[int, int, int]:
    count = 0
    raw_total = 0
    gz_total = 0
    for json_path in sorted(target_dir.rglob("*.json")):
        raw = json_path.read_bytes()
        # Normalize to compact UTF-8 JSON for maximum compression
        compact = json.dumps(json.loads(raw.decode("utf-8")), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        gz_path = json_path.with_name(json_path.name + ".gz")
        gz_path.write_bytes(gzip.compress(compact, compresslevel=6, mtime=0))
        raw_total += len(raw)
        gz_total += gz_path.stat().st_size
        json_path.unlink()
        count += 1
    return count, raw_total, gz_total


def main() -> int:
    total_files = total_raw = total_gz = 0
    for sub in ("case_shards", "orgs"):
        d = SITE_DATA_DIR / sub
        if not d.exists():
            continue
        c, r, g = compress_tree(d)
        total_files += c
        total_raw += r
        total_gz += g
        pct = (1.0 - (g / r)) * 100.0 if r else 0.0
        print(f"{sub:14s}: {c:4d} files | {r/1024/1024:6.1f} MB -> {g/1024/1024:5.1f} MB (-{pct:.1f}%)")
    pct_all = (1.0 - (total_gz / total_raw)) * 100.0 if total_raw else 0.0
    print(f"TOTAL         : {total_files:4d} files | {total_raw/1024/1024:6.1f} MB -> {total_gz/1024/1024:5.1f} MB (-{pct_all:.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
