#!/usr/bin/env python3
"""
Community Notes Tiered Consensus & Disputed/New-Evidence Engine for open-eu-audit.

Rules implemented:
  - Gray ("needs_checks"): fewer than 3 independent contributors OR fewer than 2 AI brands.
  - Early Agreement (Green or Red): 3+ distinct contributors AND 2+ distinct AI brands agree (>=75%).
  - Strong Consensus (Green or Red): 5+ distinct contributors AND 3+ distinct AI brands agree (>=75%).
  - Yellow ("disputed_new_evidence"): ANY valid report contradicting the majority with a NEW
    official/external source URL immediately flips the grant to Yellow and requests 2+ fresh AIs
    to verify that new proof (resolves once 2+ subsequent independent reports evaluate it).
  - Yellow ("disputed"): Valid reports split without reaching >=75% agreement.

Also generates self-contained static data files inside site/data/ for GitHub Pages and local preview.
Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT_DIR / "data" / "cases"
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
SITE_DATA_DIR = ROOT_DIR / "site" / "data"
SITE_CASES_DIR = SITE_DATA_DIR / "cases"


def normalize_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"https://{host}{path}{query}"


def extract_authoritative_urls(audit: dict[str, Any], default_cordis_url: str) -> set[str]:
    """Return normalized official_eu / official_external_record URLs beyond the default CORDIS page."""
    default_norm = normalize_url(default_cordis_url)
    urls: set[str] = set()
    for src in audit.get("sources", []):
        if src.get("source_type") in ("official_eu", "official_external_record"):
            norm = normalize_url(src.get("url", ""))
            if norm and norm != default_norm:
                urls.add(norm)
    return urls


def compute_case_consensus(
    case_data: dict[str, Any],
    audits: list[dict[str, Any]],
    replies: list[dict[str, Any]],
) -> dict[str, Any]:
    # Sort chronologically so "new evidence" and subsequent fresh checks are deterministic
    ordered_audits = sorted(audits, key=lambda a: (a.get("submitted_at", ""), a["contributor"]["github_handle"].lower()))

    default_cordis = case_data.get("cordis_url", "")
    total_audits = len(ordered_audits)
    unique_contributors = sorted({a["contributor"]["github_handle"].lower() for a in ordered_audits})
    unique_ai_brands = sorted({a["ai"]["brand"] for a in ordered_audits})

    by_status: dict[str, list[dict[str, Any]]] = defaultdict(list)
    categories_count: dict[str, int] = defaultdict(int)
    for a in ordered_audits:
        st = a["assessment"]["status"]
        by_status[st].append(a)
        categories_count[a["assessment"]["category"]] += 1

    status_breakdown = {}
    for st in ("explained", "unexplained_anomaly", "insufficient_evidence"):
        group = by_status.get(st, [])
        status_breakdown[st] = {
            "count": len(group),
            "unique_contributors": len({a["contributor"]["github_handle"].lower() for a in group}),
            "unique_ai_brands": len({a["ai"]["brand"] for a in group}),
        }

    # Determine leading decisive status (explained vs unexplained_anomaly)
    decisive_counts = [
        ("explained", status_breakdown["explained"]["unique_contributors"], status_breakdown["explained"]["unique_ai_brands"]),
        ("unexplained_anomaly", status_breakdown["unexplained_anomaly"]["unique_contributors"], status_breakdown["unexplained_anomaly"]["unique_ai_brands"]),
    ]
    decisive_counts.sort(key=lambda x: (-x[1], -x[2], x[0]))
    leading_status, lead_people, lead_brands = decisive_counts[0]
    runner_status, runner_people, runner_brands = decisive_counts[1]
    decisive_total = lead_people + runner_people

    # Check if any contradicting report brings NEW official/external evidence not cited by the majority.
    # Track each novel URL by the FIRST minority report that introduced it, and count how many other
    # independent contributors have since examined/cited that URL.
    new_evidence_triggers: list[dict[str, Any]] = []
    if lead_people >= 1 and runner_people >= 1:
        majority_group = by_status[leading_status]
        minority_group = by_status[runner_status]
        majority_urls: set[str] = set()
        for a in majority_group:
            majority_urls |= extract_authoritative_urls(a, default_cordis)

        first_introducer_by_url: dict[str, dict[str, Any]] = {}
        for m_audit in minority_group:
            for novel_url in sorted(extract_authoritative_urls(m_audit, default_cordis) - majority_urls):
                if novel_url not in first_introducer_by_url:
                    first_introducer_by_url[novel_url] = m_audit

        for novel_url, intro_audit in first_introducer_by_url.items():
            intro_handle = intro_audit["contributor"]["github_handle"].lower()
            other_verifiers = {
                a["contributor"]["github_handle"].lower()
                for a in ordered_audits
                if a["contributor"]["github_handle"].lower() != intro_handle
                and novel_url in extract_authoritative_urls(a, default_cordis)
            }
            if len(other_verifiers) < 2:
                new_evidence_triggers.append(
                    {
                        "contributor": intro_audit["contributor"]["github_handle"],
                        "ai_brand": intro_audit["ai"]["brand"],
                        "status": intro_audit["assessment"]["status"],
                        "category": intro_audit["assessment"]["category"],
                        "novel_urls": [novel_url],
                        "fresh_verifications_completed": len(other_verifiers),
                        "fresh_verifications_needed": max(0, 2 - len(other_verifiers)),
                    }
                )

    traffic_light = "gray"
    consensus_level = "needs_checks"
    label = "Needs Checks"
    reason = "Waiting for at least 3 independent contributors across 2+ AI brands."
    needs_fresh_verification = 0
    new_evidence_urls: list[str] = []

    if total_audits == 0:
        reason = "No AI scorecards submitted yet."
    elif new_evidence_triggers:
        traffic_light = "yellow"
        consensus_level = "disputed_new_evidence"
        label = "Disputed — New Evidence"
        new_evidence_urls = sorted({u for t in new_evidence_triggers for u in t["novel_urls"]})
        needs_fresh_verification = max(t["fresh_verifications_needed"] for t in new_evidence_triggers)
        reason = (
            f"A valid report ({new_evidence_triggers[0]['contributor']}) introduced new official/external evidence "
            f"contradicting the prior majority ({leading_status}). Requesting {needs_fresh_verification} fresh AI check(s) to verify."
        )
    elif decisive_total >= 2 and (lead_people / decisive_total) < 0.75:
        traffic_light = "yellow"
        consensus_level = "disputed"
        label = "Disputed — AIs Disagree"
        needs_fresh_verification = 2
        reason = (
            f"Contributors disagree: {lead_people} say '{leading_status}' vs {runner_people} say '{runner_status}' "
            "(below 75% agreement threshold)."
        )
    elif lead_people >= 5 and lead_brands >= 3 and decisive_total > 0 and (lead_people / decisive_total) >= 0.75:
        traffic_light = "green" if leading_status == "explained" else "red"
        consensus_level = "strong_consensus"
        label = "Strong Consensus: Explained" if traffic_light == "green" else "Strong Consensus: Agreed Anomaly"
        reason = f"{lead_people} independent contributors across {lead_brands} AI brands agree ({leading_status})."
    elif lead_people >= 3 and lead_brands >= 2 and decisive_total > 0 and (lead_people / decisive_total) >= 0.75:
        traffic_light = "green" if leading_status == "explained" else "red"
        consensus_level = "early_agreement"
        label = "Early Agreement: Explained" if traffic_light == "green" else "Early Agreement: Agreed Anomaly"
        reason = f"{lead_people} independent contributors across {lead_brands} AI brands agree ({leading_status}). Need 5+ people & 3+ AI brands for Strong Consensus."
    else:
        traffic_light = "gray"
        consensus_level = "needs_checks"
        label = "Needs Checks"
        reason = (
            f"{len(unique_contributors)} contributor(s) and {len(unique_ai_brands)} AI brand(s) so far. "
            "Need at least 3 contributors across 2+ AI brands for Early Agreement."
        )

    top_category = max(categories_count.items(), key=lambda kv: kv[1])[0] if categories_count else None

    return {
        "grant_id": case_data["grant_id"],
        "updated_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "traffic_light": traffic_light,
        "consensus_level": consensus_level,
        "label": label,
        "reason": reason,
        "leading_status": leading_status if total_audits > 0 else None,
        "top_category": top_category,
        "total_audits": total_audits,
        "unique_contributors": len(unique_contributors),
        "unique_ai_brands": len(unique_ai_brands),
        "ai_brands_used": unique_ai_brands,
        "status_breakdown": status_breakdown,
        "needs_fresh_verification": needs_fresh_verification,
        "new_evidence_urls": new_evidence_urls,
        "new_evidence_triggers": new_evidence_triggers,
        "has_official_reply": len(replies) > 0,
        "reply_count": len(replies),
    }


def rebuild_all() -> dict[str, Any]:
    SITE_CASES_DIR.mkdir(parents=True, exist_ok=True)
    case_dirs = sorted([p for p in CASES_DIR.iterdir() if p.is_dir() and (p / "case.json").exists()])

    index_items: list[dict[str, Any]] = []
    stats = defaultdict(int)
    all_countries: set[str] = set()
    all_ai_brands: set[str] = set()

    for case_dir in case_dirs:
        case_data = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))

        audits: list[dict[str, Any]] = []
        audits_dir = case_dir / "audits"
        if audits_dir.exists():
            for af in sorted(audits_dir.glob("*.json")):
                try:
                    audits.append(json.loads(af.read_text(encoding="utf-8")))
                except Exception as exc:
                    print(f"Warning: skipping unreadable audit {af}: {exc}")

        replies: list[dict[str, Any]] = []
        replies_dir = case_dir / "replies"
        if replies_dir.exists():
            for rf in sorted(replies_dir.glob("*.json")):
                try:
                    replies.append(json.loads(rf.read_text(encoding="utf-8")))
                except Exception as exc:
                    print(f"Warning: skipping unreadable reply {rf}: {exc}")

        consensus = compute_case_consensus(case_data, audits, replies)
        (case_dir / "consensus.json").write_text(
            json.dumps(consensus, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        # Write full self-contained bundle for the static GitHub Pages website
        site_case_bundle = {
            "case": case_data,
            "consensus": consensus,
            "audits": sorted(audits, key=lambda a: a.get("submitted_at", ""), reverse=True),
            "replies": replies,
        }
        (SITE_CASES_DIR / f"{case_data['grant_id']}.json").write_text(
            json.dumps(site_case_bundle, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        stats["total_cases"] += 1
        stats[f"light_{consensus['traffic_light']}"] += 1
        stats[f"level_{consensus['consensus_level']}"] += 1
        stats["total_audits"] += consensus["total_audits"]
        if case_data["auto_screening"]["flags"]:
            stats["auto_flagged_cases"] += 1
        if consensus["has_official_reply"]:
            stats["cases_with_replies"] += 1

        for ctry in case_data.get("countries", []):
            all_countries.add(ctry)
        for brand in consensus.get("ai_brands_used", []):
            all_ai_brands.add(brand)

        index_items.append(
            {
                "grant_id": case_data["grant_id"],
                "acronym": case_data["acronym"],
                "title": case_data["title"],
                "status": case_data["status"],
                "pilot_bucket": case_data.get("pilot_bucket", "all"),
                "coordinator_name": case_data["coordinator"]["name"],
                "coordinator_country": case_data["coordinator"]["country"],
                "countries": case_data.get("countries", []),
                "eu_grant_ceiling_eur": case_data["financials"]["eu_grant_ceiling_eur"],
                "sum_partner_allocations_eur": case_data["financials"]["sum_partner_allocations_eur"],
                "allocation_gap_eur": case_data["financials"]["allocation_gap_eur"],
                "allocation_gap_pct": case_data["financials"]["allocation_gap_pct"],
                "partner_row_count": case_data["financials"]["partner_row_count"],
                "auto_flags": case_data["auto_screening"]["flags"],
                "cordis_url": case_data["cordis_url"],
                "traffic_light": consensus["traffic_light"],
                "consensus_level": consensus["consensus_level"],
                "consensus_label": consensus["label"],
                "consensus_reason": consensus["reason"],
                "top_category": consensus["top_category"],
                "total_audits": consensus["total_audits"],
                "unique_contributors": consensus["unique_contributors"],
                "unique_ai_brands": consensus["unique_ai_brands"],
                "needs_fresh_verification": consensus["needs_fresh_verification"],
                "has_official_reply": consensus["has_official_reply"],
            }
        )

    # Sort website default view: Red -> Yellow -> Green -> Gray, then largest absolute math gap
    light_order = {"red": 0, "yellow": 1, "green": 2, "gray": 3}
    index_items.sort(
        key=lambda item: (
            light_order.get(item["traffic_light"], 9),
            -abs(item["allocation_gap_eur"]),
            -item["eu_grant_ceiling_eur"],
        )
    )

    snapshot_meta = {}
    snap_path = SNAPSHOTS_DIR / "cordis_horizon_snapshot.json"
    if snap_path.exists():
        snapshot_meta = json.loads(snap_path.read_text(encoding="utf-8"))

    site_index = {
        "generated_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "snapshot": snapshot_meta,
        "summary": {
            "total_cases": stats["total_cases"],
            "total_audits": stats["total_audits"],
            "auto_flagged_cases": stats["auto_flagged_cases"],
            "cases_with_replies": stats["cases_with_replies"],
            "red": stats["light_red"],
            "yellow": stats["light_yellow"],
            "green": stats["light_green"],
            "gray": stats["light_gray"],
            "strong_consensus": stats["level_strong_consensus"],
            "early_agreement": stats["level_early_agreement"],
            "disputed_new_evidence": stats["level_disputed_new_evidence"],
            "countries": sorted(all_countries),
            "ai_brands_active": sorted(all_ai_brands),
        },
        "cases": index_items,
    }

    (ROOT_DIR / "data" / "site-index.json").write_text(
        json.dumps(site_index, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (SITE_DATA_DIR / "site-index.json").write_text(
        json.dumps(site_index, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return site_index


def main() -> int:
    index = rebuild_all()
    s = index["summary"]
    print(
        f"Consensus rebuilt for {s['total_cases']} cases "
        f"(Red: {s['red']}, Yellow: {s['yellow']}, Green: {s['green']}, Gray: {s['gray']}, Total audits: {s['total_audits']})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
