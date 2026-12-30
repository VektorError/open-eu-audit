#!/usr/bin/env python3
"""Helper to look up any grant across all official EU programmes in site/data/case_shards/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CASE_SHARDS_DIR = ROOT_DIR / "site" / "data" / "case_shards"
EXTRA_PROGRAMME_DIRS = ("H2020", "FP7", "FTS", "KOHESIO")
_SHARD_CACHE: dict[Path, dict] = {}


def shard_hex(grant_id: str, num_shards: int = 64) -> str:
    s = str(grant_id).strip()
    idx = int(s) % num_shards if s.isdigit() else sum(ord(ch) for ch in s) % num_shards
    return f"{idx:02x}"


def load_case(grant_id: str) -> dict | None:
    gid = str(grant_id).strip()
    skey = shard_hex(gid)
    # Fast path by prefix for FTS / KOHESIO
    if gid.startswith("FTS"):
        search_dirs = [CASE_SHARDS_DIR / "FTS", CASE_SHARDS_DIR]
    elif gid.startswith("KOH-"):
        search_dirs = [CASE_SHARDS_DIR / "KOHESIO", CASE_SHARDS_DIR]
    else:
        search_dirs = [CASE_SHARDS_DIR, *(CASE_SHARDS_DIR / p for p in EXTRA_PROGRAMME_DIRS)]

    for base in search_dirs:
        shard_path = base / f"{skey}.json"
        if shard_path.exists():
            bucket = _SHARD_CACHE.get(shard_path)
            if bucket is None:
                bucket = json.loads(shard_path.read_text(encoding="utf-8"))
                _SHARD_CACHE[shard_path] = bucket
            if gid in bucket:
                return bucket[gid]

    legacy = ROOT_DIR / "data" / "cases" / gid / "case.json"
    if legacy.exists():
        return json.loads(legacy.read_text(encoding="utf-8"))
    return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/get_case.py <grant_id>")
        sys.exit(1)
    c = load_case(sys.argv[1].strip())
    if not c:
        print(f"Grant {sys.argv[1]} not found.", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(c, indent=2, ensure_ascii=False))
