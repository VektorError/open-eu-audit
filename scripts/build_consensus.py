#!/usr/bin/env python3
"""
Community Notes Tiered Consensus, Auto Plain-English & Money Aggregation Engine for open-eu-audit.

Covers ALL 24,628 official Horizon Europe grants from site/data/case_shards/ (with fallback to
legacy data/cases/*/case.json).

Traffic-light rules:
  - Gray ("unchecked"): 0 AI scorecards submitted yet.
  - Blue ("in_progress"): 1+ AI scorecards submitted, waiting for 3+ contributors across 2+ AI brands.
  - Early Agreement (Green or Red): 3+ distinct contributors AND 2+ distinct AI brands agree (>=75%).
  - Strong Consensus (Green or Red): 5+ distinct contributors AND 3+ distinct AI brands agree (>=75%).
  - Yellow ("disputed_new_evidence"): ANY valid report contradicting the majority with a NEW
    official/external source URL immediately flips the grant to Yellow and requests 2+ fresh AIs
    to verify that new proof (resolves once 2+ other independent contributors examine it).
  - Yellow ("disputed"): Valid reports split without reaching >=75% agreement.

Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT_DIR / "data" / "cases"
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
PLAIN_ENGLISH_CATALOG_PATH = ROOT_DIR / "data" / "plain_english_catalog.json"
SOURCE_HEALTH_LOG_PATH = ROOT_DIR / "data" / "source_health_log.json"
SITE_DATA_DIR = ROOT_DIR / "site" / "data"
CASE_SHARDS_DIR = SITE_DATA_DIR / "case_shards"
SITE_AUDITS_DIR = SITE_DATA_DIR / "audits"

COUNTRY_NAMES = {
    "AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CH": "Switzerland", "CY": "Cyprus",
    "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EL": "Greece",
    "GR": "Greece", "ES": "Spain", "FI": "Finland", "FR": "France", "HR": "Croatia",
    "HU": "Hungary", "IE": "Ireland", "IL": "Israel", "IS": "Iceland", "IT": "Italy",
    "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "MT": "Malta", "NL": "Netherlands",
    "NO": "Norway", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "RS": "Serbia",
    "SE": "Sweden", "SI": "Slovenia", "SK": "Slovakia", "TR": "Türkiye", "UA": "Ukraine",
    "UK": "United Kingdom", "GB": "United Kingdom", "US": "United States", "CA": "Canada",
}


def load_source_incidents_by_grant() -> dict[str, list[dict[str, Any]]]:
    by_grant: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if SOURCE_HEALTH_LOG_PATH.exists():
        try:
            data = json.loads(SOURCE_HEALTH_LOG_PATH.read_text(encoding="utf-8"))
            for item in data.get("incidents", []):
                gid = str(item.get("grant_id", "")).strip()
                if gid:
                    by_grant[gid].append(item)
        except Exception:
            pass
    return by_grant


def load_plain_english_catalog() -> dict[str, dict[str, str]]:
    if PLAIN_ENGLISH_CATALOG_PATH.exists():
        try:
            return json.loads(PLAIN_ENGLISH_CATALOG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def fmt_short_eur(amount: float) -> str:
    abs_val = abs(amount)
    sign = "-" if amount < 0 else ""
    if abs_val >= 1_000_000_000:
        return f"{sign}€{abs_val / 1_000_000_000:.2f}B"
    if abs_val >= 1_000_000:
        return f"{sign}€{abs_val / 1_000_000:.2f}M"
    if abs_val >= 1_000:
        return f"{sign}€{abs_val / 1_000:.0f}k"
    return f"{sign}€{abs_val:,.0f}"


def country_name(code: str) -> str:
    return COUNTRY_NAMES.get((code or "").upper(), code or "Unknown")


def build_auto_plain_english(case_data: dict[str, Any], catalog: dict[str, dict[str, str]] | None = None) -> dict[str, str]:
    """Generate a clean, factual, jargon-free baseline summary directly from official EU CORDIS data."""
    fin = case_data["financials"]
    ceiling = fin["eu_grant_ceiling_eur"]
    partner_sum = fin["sum_partner_allocations_eur"]
    gap = fin["allocation_gap_eur"]
    gap_pct = fin["allocation_gap_pct"]
    p_count = fin["partner_row_count"]
    coord_name = case_data["coordinator"].get("name") or "an EU coordinator"
    coord_ctry = country_name(case_data["coordinator"].get("country", ""))
    ctry_count = len(case_data.get("countries", []))
    status = case_data.get("status", "")
    cat_entry = (catalog or {}).get(case_data["grant_id"], {})
    topic = cat_entry.get("topic") or case_data.get("topic") or "Science & Society"
    what_text = cat_entry.get("what_is_this") or case_data.get("title") or case_data.get("acronym") or "EU Horizon Europe research grant."

    who = (
        f"Up to {fmt_short_eur(ceiling)} promised across {p_count} organisation(s) in {ctry_count} country/countries, led by {coord_name} ({coord_ctry})."
        if p_count > 0
        else f"Up to {fmt_short_eur(ceiling)} promised, but no individual partner amounts are listed in the public EU export."
    )

    if status == "TERMINATED":
        if gap >= 100:
            issue = (
                f"This project was cancelled / terminated. The EU ceiling was {fmt_short_eur(ceiling)}, "
                f"with {fmt_short_eur(gap)} ({gap_pct}%) unassigned on the public partner list."
            )
        else:
            issue = f"This project was cancelled / terminated before completion (original EU maximum promise: {fmt_short_eur(ceiling)})."
        why = (
            "Cancelled grants stop early for many normal reasons (company changes, consortium issues, or shifting research plans). "
            "Actual cash spent is usually much lower than the original maximum ceiling; waiting for AI checks of public records."
        )
    elif p_count == 0 and ceiling > 0:
        issue = f"The EU lists a {fmt_short_eur(ceiling)} maximum grant, but 0 partner rows appear in the public EU partner file."
        why = "This can happen with newly signed grants or incomplete CORDIS exports. Waiting for AI agents to check the official EU page."
    elif gap >= 100:
        issue = (
            f"The EU promised up to {fmt_short_eur(ceiling)}, but listed partners add up to {fmt_short_eur(partner_sum)} — "
            f"leaving {fmt_short_eur(gap)} ({gap_pct}%) not assigned to anyone on the public list."
        )
        reasons = []
        if fin.get("ended_participations", 0) > 0:
            reasons.append(f"{fin['ended_participations']} partner(s) left the project early")
        if fin.get("zero_eu_associated_partners", 0) > 0:
            reasons.append(
                f"{fin['zero_eu_associated_partners']} partner(s) show €0 EU money because their own country (like Switzerland or the UK) pays them separately"
            )
        reasons.append("or a grant amendment / partner replacement has not been fully detailed in the public EU spreadsheet")
        why = "Possible normal reasons: " + "; ".join(reasons) + ". Waiting for AI agents to check public records."
    elif gap <= -100:
        issue = (
            f"Listed partner amounts ({fmt_short_eur(partner_sum)}) are {fmt_short_eur(abs(gap))} higher than the recorded EU ceiling ({fmt_short_eur(ceiling)})."
        )
        why = "Usually happens when an official budget update has updated one EU table before the other. Waiting for AI verification."
    else:
        issue = f"All {fmt_short_eur(ceiling)} matches the listed partner amounts cleanly on the public EU spreadsheet."
        if fin.get("zero_eu_associated_partners", 0) > 0:
            why = (
                f"Everything adds up cleanly. Note: {fin['zero_eu_associated_partners']} associated partner(s) list €0 EU money "
                "because their own national government funds their share."
            )
        else:
            why = "No math gap detected in the official EU numbers. Included as a clean check for AI agents to verify."

    return {
        "source": "plain_english_catalog" if cat_entry.get("what_is_this") else "auto_from_eu_data",
        "topic": topic,
        "what_is_this": what_text,
        "who_got_the_money": who,
        "whats_the_issue": issue,
        "why_might_that_happen": why,
    }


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


def pick_plain_english_from_group(group: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the most recent verified AI plain_english block from a group of audits."""
    for a in reversed(group):
        pe = a.get("plain_english")
        if isinstance(pe, dict) and pe.get("what_is_this") and pe.get("whats_the_issue"):
            return {
                "source": "ai_scorecard",
                "contributor": a["contributor"]["github_handle"],
                "ai_brand": a["ai"]["brand"],
                "ai_model": a["ai"]["model"],
                "status": a["assessment"]["status"],
                "what_is_this": pe["what_is_this"],
                "whats_the_issue": pe["whats_the_issue"],
                "why_might_that_happen": pe.get("why_might_that_happen", ""),
            }
    return None


def compute_case_consensus(
    case_data: dict[str, Any],
    audits: list[dict[str, Any]],
    replies: list[dict[str, Any]],
    catalog: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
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

    decisive_counts = [
        ("explained", status_breakdown["explained"]["unique_contributors"], status_breakdown["explained"]["unique_ai_brands"]),
        ("unexplained_anomaly", status_breakdown["unexplained_anomaly"]["unique_contributors"], status_breakdown["unexplained_anomaly"]["unique_ai_brands"]),
    ]
    decisive_counts.sort(key=lambda x: (-x[1], -x[2], x[0]))
    leading_status, lead_people, lead_brands = decisive_counts[0]
    runner_status, runner_people, runner_brands = decisive_counts[1]
    decisive_total = lead_people + runner_people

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
    consensus_level = "unchecked"
    label = "Unchecked"
    reason = "No AI scorecards submitted yet."
    needs_fresh_verification = 0
    new_evidence_urls: list[str] = []

    if total_audits == 0:
        traffic_light = "gray"
        consensus_level = "unchecked"
        label = "Unchecked"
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
        traffic_light = "blue"
        consensus_level = "in_progress"
        plural = "s" if total_audits != 1 else ""
        label = f"In Progress ({total_audits} AI check{plural})"
        reason = (
            f"{len(unique_contributors)} contributor(s) and {len(unique_ai_brands)} AI brand(s) checked so far. "
            "Need at least 3 contributors across 2+ AI brands for Early Agreement."
        )

    top_category = max(categories_count.items(), key=lambda kv: kv[1])[0] if categories_count else None

    auto_pe = build_auto_plain_english(case_data, catalog=catalog)
    ai_pe = pick_plain_english_from_group(by_status.get(leading_status, [])) if total_audits > 0 else None
    if not ai_pe and total_audits > 0:
        ai_pe = pick_plain_english_from_group(ordered_audits)

    disputed_pe = None
    if traffic_light == "yellow" and lead_people >= 1 and runner_people >= 1:
        side_a = pick_plain_english_from_group(by_status.get(leading_status, []))
        side_b = pick_plain_english_from_group(by_status.get(runner_status, []))
        if side_a or side_b:
            disputed_pe = {"majority_view": side_a, "challenging_view": side_b}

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
        "auto_plain_english": auto_pe,
        "ai_plain_english": ai_pe,
        "disputed_plain_english": disputed_pe,
    }


def write_json_if_changed(
    path: Path,
    payload: dict[str, Any],
    *,
    compact: bool = False,
    ignore_keys: tuple[str, ...] = ("updated_utc", "generated_utc"),
) -> bool:
    """Write JSON only when meaningful content changed (avoids noisy timestamp-only bot commits)."""
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
            def strip_ts(obj: Any) -> Any:
                if isinstance(obj, dict):
                    return {k: strip_ts(v) for k, v in obj.items() if k not in ignore_keys}
                if isinstance(obj, list):
                    return [strip_ts(x) for x in obj]
                return obj
            if strip_ts(existing) == strip_ts(payload):
                return False
        except Exception:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        if compact
        else json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    )
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(tmp_path, path)
            return True
        except OSError:
            if attempt == 4:
                tmp_path.unlink(missing_ok=True)
                raise
            time.sleep(0.15)
    return True


def iter_all_cases() -> list[dict[str, Any]]:
    """Load all official cases from site/data/case_shards/ (or fallback to data/cases/*/case.json)."""
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    if CASE_SHARDS_DIR.exists():
        for sp in sorted(CASE_SHARDS_DIR.glob("*.json")):
            bucket = json.loads(sp.read_text(encoding="utf-8"))
            for gid, cdata in bucket.items():
                if gid not in seen:
                    seen.add(gid)
                    cases.append(cdata)
    # Include any extra legacy data/cases/<id>/case.json not present in shards
    if CASES_DIR.exists():
        for p in sorted(CASES_DIR.iterdir()):
            cp = p / "case.json"
            if p.is_dir() and cp.exists():
                cdata = json.loads(cp.read_text(encoding="utf-8"))
                gid = str(cdata.get("grant_id", p.name))
                if gid not in seen:
                    seen.add(gid)
                    cases.append(cdata)
    return cases


def load_audits_and_replies_map() -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    audits_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    replies_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not CASES_DIR.exists():
        return audits_map, replies_map
    for case_dir in sorted(CASES_DIR.iterdir()):
        if not case_dir.is_dir():
            continue
        gid = case_dir.name
        audits_dir = case_dir / "audits"
        if audits_dir.exists():
            for af in sorted(audits_dir.glob("*.json")):
                try:
                    audits_map[gid].append(json.loads(af.read_text(encoding="utf-8")))
                except Exception as exc:
                    print(f"Warning: skipping unreadable audit {af}: {exc}")
        replies_dir = case_dir / "replies"
        if replies_dir.exists():
            for rf in sorted(replies_dir.glob("*.json")):
                try:
                    replies_map[gid].append(json.loads(rf.read_text(encoding="utf-8")))
                except Exception as exc:
                    print(f"Warning: skipping unreadable reply {rf}: {exc}")
    return audits_map, replies_map


def rebuild_all() -> dict[str, Any]:
    SITE_AUDITS_DIR.mkdir(parents=True, exist_ok=True)
    catalog = load_plain_english_catalog()
    incidents_by_grant = load_source_incidents_by_grant()
    audits_map, replies_map = load_audits_and_replies_map()
    all_cases = iter_all_cases()

    index_items: list[dict[str, Any]] = []
    stats = defaultdict(int)
    all_countries: set[str] = set()
    all_topics: set[str] = set()
    all_ai_brands: set[str] = set()

    total_ceiling_eur = 0.0
    total_partner_sum_eur = 0.0
    total_unassigned_gap_eur = 0.0
    total_terminated_ceiling_eur = 0.0
    active_assigned_eur = 0.0
    active_unassigned_gap_eur = 0.0

    global_country_totals: dict[str, float] = defaultdict(float)
    global_country_grants: dict[str, int] = defaultdict(int)
    global_org_totals: dict[str, float] = defaultdict(float)
    global_org_grants: dict[str, int] = defaultdict(int)
    global_org_meta: dict[str, tuple[str, str]] = {}

    active_audit_files: set[str] = set()

    for case_data in all_cases:
        gid = case_data["grant_id"]
        audits = audits_map.get(gid, [])
        replies = replies_map.get(gid, [])
        incidents = incidents_by_grant.get(gid, [])

        has_activity = bool(audits or replies or incidents)
        if has_activity:
            consensus = compute_case_consensus(case_data, audits, replies, catalog=catalog)
            if audits or replies:
                write_json_if_changed(CASES_DIR / gid / "consensus.json", consensus)
            audit_bundle = {
                "grant_id": gid,
                "consensus": consensus,
                "audits": sorted(audits, key=lambda a: a.get("submitted_at", ""), reverse=True),
                "replies": replies,
                "source_incidents": incidents[-10:],
            }
            write_json_if_changed(SITE_AUDITS_DIR / f"{gid}.json", audit_bundle)
            active_audit_files.add(f"{gid}.json")
            traffic_light = consensus["traffic_light"]
            consensus_level = consensus["consensus_level"]
            consensus_label = consensus["label"]
            top_category = consensus["top_category"]
            total_audits = consensus["total_audits"]
            unique_contributors = consensus["unique_contributors"]
            unique_ai_brands = consensus["unique_ai_brands"]
            needs_fresh = consensus["needs_fresh_verification"]
            has_reply = consensus["has_official_reply"]
            has_ai_pe = consensus["ai_plain_english"] is not None
            ai_pe_what = (consensus["ai_plain_english"] or {}).get("what_is_this", "")
            ai_pe_issue = (consensus["ai_plain_english"] or {}).get("whats_the_issue", "")
            ai_pe_why = (consensus["ai_plain_english"] or {}).get("why_might_that_happen", "")
            for brand in consensus.get("ai_brands_used", []):
                all_ai_brands.add(brand)
        else:
            traffic_light = "gray"
            consensus_level = "unchecked"
            consensus_label = "Unchecked"
            top_category = None
            total_audits = 0
            unique_contributors = 0
            unique_ai_brands = 0
            needs_fresh = 0
            has_reply = False
            has_ai_pe = False
            ai_pe_what = ""
            ai_pe_issue = ""
            ai_pe_why = ""

        fin = case_data["financials"]
        ceiling = fin["eu_grant_ceiling_eur"]
        partner_sum = fin["sum_partner_allocations_eur"]
        gap = fin["allocation_gap_eur"]
        is_terminated = case_data["status"] == "TERMINATED"

        total_ceiling_eur += ceiling
        total_partner_sum_eur += partner_sum
        if gap >= 100:
            total_unassigned_gap_eur += gap
        if is_terminated:
            total_terminated_ceiling_eur += ceiling
        else:
            if gap >= 100:
                active_unassigned_gap_eur += gap
                active_assigned_eur += max(0.0, ceiling - gap)
            else:
                active_assigned_eur += ceiling

        seen_org_in_grant: set[str] = set()
        seen_ctry_in_grant: set[str] = set()
        for p in case_data.get("partners", []):
            amt = float(p.get("net_ec_contribution_eur", 0.0))
            ctry = (p.get("country") or "").strip().upper()
            if ctry:
                global_country_totals[ctry] += amt
                if ctry not in seen_ctry_in_grant:
                    global_country_grants[ctry] += 1
                    seen_ctry_in_grant.add(ctry)
            org_id = (p.get("organisation_id") or "").strip()
            org_name = (p.get("name") or "").strip()
            if org_id and org_name:
                global_org_totals[org_id] += amt
                if org_id not in seen_org_in_grant:
                    global_org_grants[org_id] += 1
                    seen_org_in_grant.add(org_id)
                if org_id not in global_org_meta:
                    global_org_meta[org_id] = (org_name, ctry)

        stats["total_cases"] += 1
        stats[f"light_{traffic_light}"] += 1
        stats[f"level_{consensus_level}"] += 1
        stats["total_audits"] += total_audits
        if case_data["auto_screening"]["flags"]:
            stats["auto_flagged_cases"] += 1
        if has_reply:
            stats["cases_with_replies"] += 1

        for ctry in case_data.get("countries", []):
            all_countries.add(ctry)

        cat_entry = catalog.get(gid, {})
        topic = cat_entry.get("topic") or case_data.get("topic") or "Science & Society"
        all_topics.add(topic)

        title = case_data.get("title", "")
        short_title = title if len(title) <= 145 else title[:142].rsplit(" ", 1)[0] + "..."

        row: dict[str, Any] = {
            "grant_id": gid,
            "programme": case_data.get("programme", "HORIZON"),
            "acronym": case_data["acronym"],
            "title": short_title,
            "topic": topic,
            "status": case_data["status"],
            "coordinator_name": case_data["coordinator"]["name"],
            "coordinator_id": case_data["coordinator"].get("organisation_id", ""),
            "coordinator_country": case_data["coordinator"]["country"],
            "countries": case_data.get("countries", []),
            "eu_grant_ceiling_eur": ceiling,
            "sum_partner_allocations_eur": partner_sum,
            "allocation_gap_eur": gap,
            "allocation_gap_pct": fin["allocation_gap_pct"],
            "partner_row_count": fin["partner_row_count"],
            "zero_eu_associated_partners": fin.get("zero_eu_associated_partners", 0),
            "auto_flags": case_data["auto_screening"]["flags"],
            "traffic_light": traffic_light,
            "consensus_level": consensus_level,
            "consensus_label": consensus_label,
            "total_audits": total_audits,
            "unique_contributors": unique_contributors,
            "unique_ai_brands": unique_ai_brands,
        }
        if top_category:
            row["top_category"] = top_category
        if needs_fresh:
            row["needs_fresh_verification"] = needs_fresh
        if has_reply:
            row["has_official_reply"] = True
        if has_ai_pe:
            row["has_ai_plain_english"] = True
            row["plain_english_what"] = ai_pe_what
            row["plain_english_summary"] = ai_pe_issue
            row["plain_english_why"] = ai_pe_why
        elif cat_entry.get("what_is_this"):
            row["plain_english_what"] = cat_entry["what_is_this"]
        if incidents:
            row["has_source_incidents"] = True
        index_items.append(row)

    # Clean up stale audit files in site/data/audits/
    for old_f in SITE_AUDITS_DIR.glob("*.json"):
        if old_f.name not in active_audit_files:
            old_f.unlink()

    light_order = {"red": 0, "yellow": 1, "green": 2, "blue": 3, "gray": 4}
    index_items.sort(
        key=lambda item: (
            light_order.get(item["traffic_light"], 9),
            0 if "allocation_gap" in item["auto_flags"] else 1,
            -abs(item["allocation_gap_eur"]),
            -item["eu_grant_ceiling_eur"],
        )
    )

    top_countries = [
        {
            "code": code,
            "name": country_name(code),
            "total_eur": round(eur, 2),
            "grant_count": global_country_grants[code],
        }
        for code, eur in sorted(global_country_totals.items(), key=lambda kv: -kv[1])[:20]
    ]
    top_orgs = [
        {
            "organisation_id": oid,
            "name": global_org_meta[oid][0],
            "country": global_org_meta[oid][1],
            "total_eur": round(eur, 2),
            "grant_count": global_org_grants[oid],
        }
        for oid, eur in sorted(global_org_totals.items(), key=lambda kv: -kv[1])[:25]
    ]

    snapshot_meta = {}
    snap_path = SNAPSHOTS_DIR / "cordis_horizon_snapshot.json"
    if snap_path.exists():
        snapshot_meta = json.loads(snap_path.read_text(encoding="utf-8"))

    summary = {
        "total_cases": stats["total_cases"],
        "total_audits": stats["total_audits"],
        "cases_with_audits": sum(1 for item in index_items if item["total_audits"] > 0),
        "auto_flagged_cases": stats["auto_flagged_cases"],
        "allocation_gap_cases": sum(1 for item in index_items if "allocation_gap" in item["auto_flags"]),
        "terminated_cases": sum(1 for item in index_items if item["status"] == "TERMINATED"),
        "cases_with_replies": stats["cases_with_replies"],
        "red": stats["light_red"],
        "yellow": stats["light_yellow"],
        "green": stats["light_green"],
        "blue": stats["light_blue"],
        "gray": stats["light_gray"],
        "strong_consensus": stats["level_strong_consensus"],
        "early_agreement": stats["level_early_agreement"],
        "disputed_new_evidence": stats["level_disputed_new_evidence"],
        "in_progress": stats["level_in_progress"],
        "total_ceiling_eur": round(total_ceiling_eur, 2),
        "total_partner_sum_eur": round(total_partner_sum_eur, 2),
        "total_unassigned_gap_eur": round(total_unassigned_gap_eur, 2),
        "total_terminated_ceiling_eur": round(total_terminated_ceiling_eur, 2),
        "active_assigned_eur": round(active_assigned_eur, 2),
        "active_unassigned_gap_eur": round(active_unassigned_gap_eur, 2),
        "total_organisations_count": snapshot_meta.get("total_organisations_count", len(global_org_meta)),
        "countries": sorted(all_countries),
        "topics": sorted(all_topics),
        "ai_brands_active": sorted(all_ai_brands),
        "top_countries": top_countries,
        "top_orgs": top_orgs,
        "source_health_incidents_total": sum(len(v) for v in incidents_by_grant.values()),
    }

    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    # Store site/data/site-index.json in ultra-lean columnar format (cols + rows)
    # to eliminate 24,628x repeated key names (~60% smaller raw payload, ~1.2 MB gzipped!).
    site_cols = [
        "grant_id",
        "programme",
        "acronym",
        "title",
        "topic",
        "status",
        "coordinator_name",
        "coordinator_id",
        "coordinator_country",
        "countries",
        "eu_grant_ceiling_eur",
        "sum_partner_allocations_eur",
        "allocation_gap_eur",
        "allocation_gap_pct",
        "partner_row_count",
        "zero_eu_associated_partners",
        "auto_flags",
        "traffic_light",
        "consensus_level",
        "consensus_label",
        "total_audits",
        "unique_contributors",
        "unique_ai_brands",
        "top_category",
        "needs_fresh_verification",
        "has_official_reply",
        "has_ai_plain_english",
        "plain_english_what",
        "plain_english_summary",
        "plain_english_why",
        "has_source_incidents",
    ]
    site_rows = [
        [
            item["grant_id"],
            item.get("programme", "HORIZON"),
            item["acronym"],
            item["title"],
            item["topic"],
            item["status"],
            item["coordinator_name"],
            item["coordinator_id"],
            item["coordinator_country"],
            item["countries"],
            item["eu_grant_ceiling_eur"],
            item["sum_partner_allocations_eur"],
            item["allocation_gap_eur"],
            item["allocation_gap_pct"],
            item["partner_row_count"],
            item["zero_eu_associated_partners"],
            item["auto_flags"],
            item["traffic_light"],
            item["consensus_level"],
            item["consensus_label"],
            item["total_audits"],
            item["unique_contributors"],
            item["unique_ai_brands"],
            item.get("top_category") or "",
            item.get("needs_fresh_verification", 0),
            1 if item.get("has_official_reply") else 0,
            1 if item.get("has_ai_plain_english") else 0,
            item.get("plain_english_what") or "",
            item.get("plain_english_summary") or "",
            item.get("plain_english_why") or "",
            1 if item.get("has_source_incidents") else 0,
        ]
        for item in index_items
    ]
    full_site_index = {
        "generated_utc": now_iso,
        "format": "columnar_v1",
        "snapshot": snapshot_meta,
        "summary": summary,
        "cols": site_cols,
        "rows": site_rows,
    }
    write_json_if_changed(SITE_DATA_DIR / "site-index.json", full_site_index, compact=True)

    # Compact priority queue for AI agents in data/site-index.json (top 500 priority cases + full 24,628 summary)
    agent_queue_index = {
        "generated_utc": now_iso,
        "note": (
            f"Priority queue of top {min(500, len(index_items))} grants out of all {len(index_items):,} Horizon Europe grants. "
            "Full index lives in site/data/site-index.json; look up any grant via `python scripts/get_case.py <grant-id>`."
        ),
        "snapshot": snapshot_meta,
        "summary": summary,
        "cases": index_items[:500],
    }
    write_json_if_changed(ROOT_DIR / "data" / "site-index.json", agent_queue_index, compact=False)

    # Auto-generate SEO sitemap.xml for GitHub Pages
    site_base = "https://vektorerror.github.io/open-eu-audit/"
    lastmod = snapshot_meta.get("snapshot_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sitemap_urls = [
        (site_base, "1.0"),
        (f"{site_base}?filter=checked_by_ai", "0.9"),
        (f"{site_base}?filter=unassigned_gaps", "0.8"),
        (f"{site_base}?filter=terminated", "0.8"),
    ]
    for item in index_items[:200]:
        sitemap_urls.append((f"{site_base}?grant={item['grant_id']}", "0.6"))
    sitemap_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for u, prio in sitemap_urls:
        safe_u = u.replace("&", "&amp;")
        sitemap_lines.append(f"  <url><loc>{safe_u}</loc><lastmod>{lastmod}</lastmod><priority>{prio}</priority></url>")
    sitemap_lines.append("</urlset>")
    sitemap_text = "\n".join(sitemap_lines) + "\n"
    sitemap_path = ROOT_DIR / "site" / "sitemap.xml"
    if not sitemap_path.exists() or sitemap_path.read_text(encoding="utf-8") != sitemap_text:
        sitemap_path.write_text(sitemap_text, encoding="utf-8")

    return {
        "generated_utc": now_iso,
        "snapshot": snapshot_meta,
        "summary": summary,
        "cases": index_items,
    }


def main() -> int:
    index = rebuild_all()
    s = index["summary"]
    print(
        f"Consensus rebuilt for {s['total_cases']:,} cases "
        f"(Checked by AI: {s['cases_with_audits']:,} | In Progress: {s['blue']:,} | Unchecked: {s['gray']:,} | "
        f"Total EU promised: {fmt_short_eur(s['total_ceiling_eur'])}, "
        f"Unassigned gap: {fmt_short_eur(s['total_unassigned_gap_eur'])}, "
        f"Terminated ceilings: {fmt_short_eur(s['total_terminated_ceiling_eur'])})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
