#!/usr/bin/env python3
"""
Community Notes Tiered Consensus, Auto Plain-English & Money Aggregation Engine for open-eu-audit.

Rules implemented:
  - Gray ("needs_checks"): fewer than 3 independent contributors OR fewer than 2 AI brands.
  - Early Agreement (Green or Red): 3+ distinct contributors AND 2+ distinct AI brands agree (>=75%).
  - Strong Consensus (Green or Red): 5+ distinct contributors AND 3+ distinct AI brands agree (>=75%).
  - Yellow ("disputed_new_evidence"): ANY valid report contradicting the majority with a NEW
    official/external source URL immediately flips the grant to Yellow and requests 2+ fresh AIs
    to verify that new proof (resolves once 2+ other independent contributors examine it).
  - Yellow ("disputed"): Valid reports split without reaching >=75% agreement.

Also generates:
  - Instant factual Plain-English summaries for every grant (upgraded automatically when AI scorecards arrive)
  - Country-level euro totals & money breakdowns for the live visual dashboard in site/data/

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
PLAIN_ENGLISH_CATALOG_PATH = ROOT_DIR / "data" / "plain_english_catalog.json"
SOURCE_HEALTH_LOG_PATH = ROOT_DIR / "data" / "source_health_log.json"
ORG_PROFILES_PATH = ROOT_DIR / "data" / "org_profiles.json"
SITE_DATA_DIR = ROOT_DIR / "site" / "data"
SITE_CASES_DIR = SITE_DATA_DIR / "cases"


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
    topic = cat_entry.get("topic") or "EU Research"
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


def write_json_if_changed(path: Path, payload: dict[str, Any], ignore_keys: tuple[str, ...] = ("updated_utc", "generated_utc")) -> bool:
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
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def rebuild_all() -> dict[str, Any]:
    SITE_CASES_DIR.mkdir(parents=True, exist_ok=True)
    catalog = load_plain_english_catalog()
    incidents_by_grant = load_source_incidents_by_grant()
    case_dirs = sorted([p for p in CASES_DIR.iterdir() if p.is_dir() and (p / "case.json").exists()])

    index_items: list[dict[str, Any]] = []
    stats = defaultdict(int)
    all_countries: set[str] = set()
    all_topics: set[str] = set()
    all_ai_brands: set[str] = set()

    total_ceiling_eur = 0.0
    total_partner_sum_eur = 0.0
    total_unassigned_gap_eur = 0.0
    total_terminated_ceiling_eur = 0.0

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

        consensus = compute_case_consensus(case_data, audits, replies, catalog=catalog)
        write_json_if_changed(case_dir / "consensus.json", consensus)

        site_case_bundle = {
            "case": case_data,
            "consensus": consensus,
            "audits": sorted(audits, key=lambda a: a.get("submitted_at", ""), reverse=True),
            "replies": replies,
            "source_incidents": incidents_by_grant.get(case_data["grant_id"], [])[-10:],
        }
        write_json_if_changed(SITE_CASES_DIR / f"{case_data['grant_id']}.json", site_case_bundle)

        fin = case_data["financials"]
        ceiling = fin["eu_grant_ceiling_eur"]
        partner_sum = fin["sum_partner_allocations_eur"]
        gap = fin["allocation_gap_eur"]
        total_ceiling_eur += ceiling
        total_partner_sum_eur += partner_sum
        if gap >= 100:
            total_unassigned_gap_eur += gap
        if case_data["status"] == "TERMINATED":
            total_terminated_ceiling_eur += ceiling

        partner_country_totals: dict[str, float] = defaultdict(float)
        partner_org_totals: dict[str, float] = defaultdict(float)
        partner_org_ids: dict[str, str] = {}
        for p in case_data.get("partners", []):
            amt = float(p.get("net_ec_contribution_eur", 0.0))
            ctry = (p.get("country") or "").strip().upper()
            if ctry:
                partner_country_totals[ctry] = round(partner_country_totals[ctry] + amt, 2)
            org_name = (p.get("name") or "").strip()
            org_id = (p.get("organisation_id") or "").strip()
            if org_name and amt > 0:
                partner_org_totals[org_name] = round(partner_org_totals[org_name] + amt, 2)
            if org_name and org_id and org_name not in partner_org_ids:
                partner_org_ids[org_name] = org_id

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

        active_pe = consensus["ai_plain_english"] or consensus["auto_plain_english"]
        topic = consensus["auto_plain_english"].get("topic", "EU Research")
        all_topics.add(topic)
        index_items.append(
            {
                "grant_id": case_data["grant_id"],
                "acronym": case_data["acronym"],
                "title": case_data["title"],
                "topic": topic,
                "status": case_data["status"],
                "pilot_bucket": case_data.get("pilot_bucket", "all"),
                "coordinator_name": case_data["coordinator"]["name"],
                "coordinator_id": case_data["coordinator"].get("organisation_id", ""),
                "coordinator_country": case_data["coordinator"]["country"],
                "countries": case_data.get("countries", []),
                "partner_country_totals": dict(partner_country_totals),
                "partner_org_totals": dict(partner_org_totals),
                "partner_org_ids": partner_org_ids,
                "eu_grant_ceiling_eur": ceiling,
                "sum_partner_allocations_eur": partner_sum,
                "allocation_gap_eur": gap,
                "allocation_gap_pct": fin["allocation_gap_pct"],
                "partner_row_count": fin["partner_row_count"],
                "zero_eu_associated_partners": fin.get("zero_eu_associated_partners", 0),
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
                "plain_english_summary": active_pe["whats_the_issue"],
                "plain_english_what": active_pe["what_is_this"],
                "has_ai_plain_english": consensus["ai_plain_english"] is not None,
            }
        )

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
            "total_ceiling_eur": round(total_ceiling_eur, 2),
            "total_partner_sum_eur": round(total_partner_sum_eur, 2),
            "total_unassigned_gap_eur": round(total_unassigned_gap_eur, 2),
            "total_terminated_ceiling_eur": round(total_terminated_ceiling_eur, 2),
            "countries": sorted(all_countries),
            "topics": sorted(all_topics),
            "ai_brands_active": sorted(all_ai_brands),
            "cases_with_audits": sum(1 for item in index_items if item["total_audits"] > 0),
            "source_health_incidents_total": sum(len(v) for v in incidents_by_grant.values()),
        },
        "cases": index_items,
    }

    write_json_if_changed(ROOT_DIR / "data" / "site-index.json", site_index)
    write_json_if_changed(SITE_DATA_DIR / "site-index.json", site_index)

    # Publish 16 tiny sharded org-profile buckets (site/data/orgs/0..f.json, ~180 KB each instead of one 3.1 MB file!)
    if ORG_PROFILES_PATH.exists():
        org_data = json.loads(ORG_PROFILES_PATH.read_text(encoding="utf-8"))
        orgs_dir = SITE_DATA_DIR / "orgs"
        orgs_dir.mkdir(parents=True, exist_ok=True)
        shards: dict[str, dict[str, Any]] = {f"{i:x}": {} for i in range(16)}
        for pic, prof in org_data.get("organisations", {}).items():
            # Deterministic shard key from last digit/char of PIC mod 16
            shard_key = f"{sum(ord(ch) for ch in str(pic)) % 16:x}"
            shards[shard_key][pic] = prof
        for skey, bucket in shards.items():
            payload = {
                "snapshot_date": org_data.get("snapshot_date", ""),
                "total_horizon_grants_analyzed": org_data.get("total_horizon_grants_analyzed", 24628),
                "organisations": bucket,
            }
            compact_text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            sp = orgs_dir / f"{skey}.json"
            if not sp.exists() or sp.read_text(encoding="utf-8") != compact_text:
                sp.write_text(compact_text, encoding="utf-8")
        # Remove monolithic site copy if present so site stays ultra-light
        mono = SITE_DATA_DIR / "org_profiles.json"
        if mono.exists():
            mono.unlink()

    # Auto-generate SEO sitemap.xml for GitHub Pages
    site_base = "https://vektorerror.github.io/open-eu-audit/"
    lastmod = snapshot_meta.get("snapshot_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sitemap_urls = [
        (site_base, "1.0"),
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

    return site_index


def main() -> int:
    index = rebuild_all()
    s = index["summary"]
    print(
        f"Consensus rebuilt for {s['total_cases']} cases "
        f"(Total EU promised: {fmt_short_eur(s['total_ceiling_eur'])}, "
        f"Unassigned gap: {fmt_short_eur(s['total_unassigned_gap_eur'])}, "
        f"Terminated ceilings: {fmt_short_eur(s['total_terminated_ceiling_eur'])})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
