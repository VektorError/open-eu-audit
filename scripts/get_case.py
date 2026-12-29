#!/usr/bin/env python3
"""Helper to look up any of the 24,628 Horizon Europe grants from site/data/case_shards/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
CASE_SHARDS_DIR = ROOT_DIR / "site" / "data" / "case_shards"


def shard_hex(grant_id: str, num_shards: int = 64) -> str:
    s = str(grant_id).strip()
    idx = int(s) % num_shards if s.isdigit() else sum(ord(ch) for ch in s) % num_shards
    return f"{idx:02x}"


def load_case(grant_id: str) -> dict | None:
    skey = shard_hex(grant_id)
    shard_path = CASE_SHARDS_DIR / f"{skey}.json"
    if shard_path.exists():
        bucket = json.loads(shard_path.read_text(encoding="utf-8"))
        if grant_id in bucket:
            return bucket[grant_id]
    legacy = ROOT_DIR / "data" / "cases" / grant_id / "case.json"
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
