#!/usr/bin/env python3
"""
Download official Horizon Europe open data from the European Commission's
CORDIS portal and generate clean, deterministic case.json files.

Source: https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip
Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

CORDIS_HORIZON_ZIP_URL = "https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip"
ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_CACHE_DIR = ROOT_DIR / "data" / "raw_cache"
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
CASES_DIR = ROOT_DIR / "data" / "cases"

# Ensure our flagship verification case is always included in the pilot if present
PINNED_PILOT_IDS = ["101083409"]


def parse_euro(value: str | None) -> Decimal:
    if not value:
        return Decimal("0.00")
    cleaned = value.strip().replace("\u00a0", "").replace(" ", "")
    if not cleaned:
        return Decimal("0.00")
    # Handle European decimal commas (e.g. "1546605,50") vs standard dots
    if "," in cleaned and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif "," in cleaned and "." in cleaned:
        # e.g. "1.234,56" -> "1234.56"
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return Decimal("0.00")


def download_cordis_zip(dest_path: Path, force: bool = False) -> tuple[Path, str]:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if not dest_path.exists() or force:
        print(f"Downloading official EU CORDIS Horizon Europe dataset:\n  {CORDIS_HORIZON_ZIP_URL}")
        req = urllib.request.Request(
            CORDIS_HORIZON_ZIP_URL,
            headers={"User-Agent": "open-eu-audit/1.0 (public EU open-data transparency tool)"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
        dest_path.write_bytes(data)
        print(f"Saved {len(data) / (1024 * 1024):.2f} MB to {dest_path}")
    else:
        print(f"Using cached official EU CORDIS archive: {dest_path}")

    sha256 = hashlib.sha256(dest_path.read_bytes()).hexdigest()
    return dest_path, sha256


def open_csv_from_zip(zf: zipfile.ZipFile, filename: str) -> csv.DictReader:
    raw = zf.read(filename)
    text = raw.decode("utf-8-sig", errors="replace")
    # CORDIS CSVs are semicolon-delimited
    first_line = text.splitlines()[0] if text else ""
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    return csv.DictReader(io.StringIO(text), delimiter=delimiter)


def build_cases_from_zip(zip_path: Path, snapshot_date: str) -> list[dict[str, Any]]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = {Path(n).name.lower(): n for n in zf.namelist()}
        project_file = names.get("project.csv")
        org_file = names.get("organization.csv")
        if not project_file or not org_file:
            raise RuntimeError(f"Expected project.csv and organization.csv in {zip_path}, found: {zf.namelist()}")

        orgs_by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in open_csv_from_zip(zf, org_file):
            pid = (row.get("projectID") or "").strip()
            if not pid:
                continue
            net_ec = parse_euro(row.get("netEcContribution"))
            ec_contrib = parse_euro(row.get("ecContribution"))
            total_cost = parse_euro(row.get("totalCost"))
            end_part = (row.get("endOfParticipation") or "false").strip().lower() == "true"
            is_sme = (row.get("SME") or "false").strip().lower() == "true"
            orgs_by_project[pid].append(
                {
                    "organisation_id": (row.get("organisationID") or "").strip(),
                    "name": (row.get("name") or "").strip(),
                    "short_name": (row.get("shortName") or "").strip(),
                    "vat_number": (row.get("vatNumber") or "").strip(),
                    "sme": is_sme,
                    "activity_type": (row.get("activityType") or "").strip().upper(),
                    "street": (row.get("street") or "").strip(),
                    "post_code": (row.get("postCode") or "").strip(),
                    "city": (row.get("city") or "").strip(),
                    "country": (row.get("country") or "").strip(),
                    "geolocation": (row.get("geolocation") or "").strip(),
                    "role": (row.get("role") or "").strip(),
                    "end_of_participation": end_part,
                    "net_ec_contribution_eur": float(net_ec),
                    "ec_contribution_eur": float(ec_contrib),
                    "total_cost_eur": float(total_cost),
                    "organization_url": (row.get("organizationURL") or "").strip(),
                    "contact_form": (row.get("contactForm") or "").strip(),
                }
            )

        cases: list[dict[str, Any]] = []
        for row in open_csv_from_zip(zf, project_file):
            pid = (row.get("id") or "").strip()
            if not pid:
                continue

            ceiling = parse_euro(row.get("ecMaxContribution"))
            total_cost = parse_euro(row.get("totalCost"))
            status = (row.get("status") or "").strip().upper()
            partners = orgs_by_project.get(pid, [])

            sum_partners = sum(
                (Decimal(str(p["net_ec_contribution_eur"])) for p in partners),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            gap = (ceiling - sum_partners).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            gap_pct = float((gap / ceiling * Decimal("100")).quantize(Decimal("0.01"))) if ceiling > 0 else 0.0

            ended_count = sum(1 for p in partners if p["end_of_participation"])
            zero_assoc_count = sum(
                1
                for p in partners
                if p["role"].lower() == "associatedpartner" and p["net_ec_contribution_eur"] == 0.0
            )
            coordinator = next((p for p in partners if p["role"].lower() == "coordinator"), None)
            countries = sorted({p["country"] for p in partners if p["country"]})

            auto_flags: list[str] = []
            if ceiling > 0 and len(partners) == 0:
                auto_flags.append("missing_partner_data")
            elif ceiling > 0 and abs(gap) >= Decimal("100.00"):
                auto_flags.append("allocation_gap")
            if status == "TERMINATED":
                auto_flags.append("terminated")

            info_notes: list[str] = []
            if zero_assoc_count > 0:
                info_notes.append(f"{zero_assoc_count} associated partner(s) listed at €0 EU contribution (typically nationally funded)")
            if ended_count > 0:
                info_notes.append(f"{ended_count} organisation entry marked endOfParticipation=true")

            cases.append(
                {
                    "grant_id": pid,
                    "programme": "HORIZON",
                    "acronym": (row.get("acronym") or pid).strip(),
                    "title": (row.get("title") or "").strip(),
                    "objective": (row.get("objective") or "").strip(),
                    "keywords": (row.get("keywords") or "").strip(),
                    "status": status,
                    "start_date": (row.get("startDate") or "").strip(),
                    "end_date": (row.get("endDate") or "").strip(),
                    "ec_signature_date": (row.get("ecSignatureDate") or "").strip(),
                    "framework_programme": (row.get("frameworkProgramme") or "HORIZON").strip(),
                    "funding_scheme": (row.get("fundingScheme") or "").strip(),
                    "topics": (row.get("topics") or "").strip(),
                    "cordis_url": f"https://cordis.europa.eu/project/id/{pid}/en",
                    "snapshot_date": snapshot_date,
                    "coordinator": {
                        "name": coordinator["name"] if coordinator else "",
                        "country": coordinator["country"] if coordinator else "",
                        "organisation_id": coordinator["organisation_id"] if coordinator else "",
                    },
                    "countries": countries,
                    "financials": {
                        "eu_grant_ceiling_eur": float(ceiling),
                        "total_cost_eur": float(total_cost),
                        "sum_partner_allocations_eur": float(sum_partners),
                        "allocation_gap_eur": float(gap),
                        "allocation_gap_pct": gap_pct,
                        "partner_row_count": len(partners),
                        "ended_participations": ended_count,
                        "zero_eu_associated_partners": zero_assoc_count,
                    },
                    "auto_screening": {
                        "flags": auto_flags,
                        "notes": info_notes,
                    },
                    "partners": partners,
                }
            )
        return cases


def select_smart_pilot(all_cases: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    if limit <= 0 or limit >= len(all_cases):
        return sorted(all_cases, key=lambda c: -c["financials"]["eu_grant_ceiling_eur"])

    by_id = {c["grant_id"]: c for c in all_cases}
    selected: dict[str, tuple[str, dict[str, Any]]] = {}

    def add_case(case: dict[str, Any], bucket: str) -> bool:
        gid = case["grant_id"]
        if gid in selected or len(selected) >= limit:
            return False
        case["pilot_bucket"] = bucket
        selected[gid] = (bucket, case)
        return True

    # 1. Pinned flagship cases (e.g., Micro-Bio-CHP 101083409)
    for pid in PINNED_PILOT_IDS:
        if pid in by_id:
            add_case(by_id[pid], "math_gap")

    # 2. Math-gap cases (largest absolute gaps with meaningful ceilings, up to 35% of pilot)
    gap_target = max(1, int(limit * 0.35))
    gap_candidates = [
        c
        for c in all_cases
        if "allocation_gap" in c["auto_screening"]["flags"]
        and c["financials"]["partner_row_count"] > 0
        and c["financials"]["eu_grant_ceiling_eur"] >= 500_000
    ]
    gap_candidates.sort(key=lambda c: -abs(c["financials"]["allocation_gap_eur"]))
    added = sum(1 for b, _ in selected.values() if b == "math_gap")
    for c in gap_candidates:
        if added >= gap_target:
            break
        if add_case(c, "math_gap"):
            added += 1

    # 3. Terminated grants (largest ceilings first, up to 25% of pilot)
    term_target = max(1, int(limit * 0.25))
    term_candidates = [c for c in all_cases if "terminated" in c["auto_screening"]["flags"]]
    term_candidates.sort(key=lambda c: -c["financials"]["eu_grant_ceiling_eur"])
    added = 0
    for c in term_candidates:
        if added >= term_target:
            break
        if add_case(c, "terminated"):
            added += 1

    # 4. Largest EU grants by budget ceiling (up to 20% of pilot)
    top_target = max(1, int(limit * 0.20))
    top_candidates = sorted(all_cases, key=lambda c: -c["financials"]["eu_grant_ceiling_eur"])
    added = 0
    for c in top_candidates:
        if added >= top_target:
            break
        if add_case(c, "top_budget"):
            added += 1

    # 5. Clean control grants (exact arithmetic match, non-terminated, reproducible deterministic sample)
    clean_candidates = [
        c
        for c in all_cases
        if not c["auto_screening"]["flags"]
        and c["financials"]["eu_grant_ceiling_eur"] >= 1_000_000
        and c["financials"]["partner_row_count"] >= 3
        and abs(c["financials"]["allocation_gap_eur"]) <= 1.0
    ]
    clean_candidates.sort(key=lambda c: hashlib.sha256(c["grant_id"].encode("utf-8")).hexdigest())
    for c in clean_candidates:
        if len(selected) >= limit:
            break
        add_case(c, "clean_control")

    # Fill any remaining slots if needed
    for c in top_candidates:
        if len(selected) >= limit:
            break
        add_case(c, "top_budget")

    return [pair[1] for pair in selected.values()]


def normalize_address_key(street: str, post_code: str, city: str, country: str) -> str:
    s = " ".join((street or "").upper().split())
    pc = " ".join((post_code or "").upper().split())
    c = " ".join((city or "").upper().split())
    ct = (country or "").strip().upper()
    if not s or not c:
        return ""
    return f"{ct}|{pc}|{c}|{s}"


def build_org_profiles(
    all_cases: list[dict[str, Any]],
    pilot_cases: list[dict[str, Any]],
    snapshot_date: str,
) -> dict[str, Any]:
    """
    Build rich, factual Horizon Europe track-record profiles across ALL 24,628 grants
    for every organisation (PIC) appearing in the selected pilot grants.
    """
    pilot_ids = {c["grant_id"] for c in pilot_cases}
    target_pics: set[str] = set()
    pilot_grants_by_pic: dict[str, list[str]] = defaultdict(list)
    for c in pilot_cases:
        for p in c.get("partners", []):
            pic = p.get("organisation_id", "")
            if pic:
                target_pics.add(pic)
                if c["grant_id"] not in pilot_grants_by_pic[pic]:
                    pilot_grants_by_pic[pic].append(c["grant_id"])

    # Index all distinct organisations by normalized address across ALL 24,628 Horizon Europe grants
    orgs_by_addr: dict[str, dict[str, str]] = defaultdict(dict)
    org_meta: dict[str, dict[str, Any]] = {}
    org_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "grant_ids": set(),
            "coord_ids": set(),
            "term_ids": set(),
            "ended_count": 0,
            "eu_sum": 0.0,
            "cost_sum": 0.0,
            "yearly": defaultdict(float),
            "co_partners": defaultdict(int),
            "partner_info": {},
            "grants_list": [],
        }
    )

    for c in all_cases:
        gid = c["grant_id"]
        year = (c.get("start_date") or c.get("ec_signature_date") or "")[:4]
        is_term = c.get("status") == "TERMINATED"
        partners = c.get("partners", [])

        # Collect distinct PICs in this grant for co-partner network counting
        grant_pics = []
        for p in partners:
            pic = p.get("organisation_id", "")
            if not pic:
                continue
            grant_pics.append((pic, p.get("name", ""), p.get("country", "")))
            akey = normalize_address_key(p.get("street", ""), p.get("post_code", ""), p.get("city", ""), p.get("country", ""))
            if akey and pic not in orgs_by_addr[akey]:
                orgs_by_addr[akey][pic] = p.get("name", "")

        for p in partners:
            pic = p.get("organisation_id", "")
            if pic not in target_pics:
                continue

            # Keep richest metadata seen for this PIC
            if pic not in org_meta:
                org_meta[pic] = {
                    "organisation_id": pic,
                    "name": p.get("name", ""),
                    "short_name": p.get("short_name", ""),
                    "vat_number": p.get("vat_number", ""),
                    "sme": bool(p.get("sme", False)),
                    "activity_type": p.get("activity_type", ""),
                    "street": p.get("street", ""),
                    "post_code": p.get("post_code", ""),
                    "city": p.get("city", ""),
                    "country": p.get("country", ""),
                    "geolocation": p.get("geolocation", ""),
                    "organization_url": p.get("organization_url", ""),
                    "contact_form": p.get("contact_form", ""),
                }
            else:
                meta = org_meta[pic]
                for field in ("short_name", "vat_number", "activity_type", "street", "post_code", "city", "geolocation", "organization_url", "contact_form"):
                    if not meta.get(field) and p.get(field):
                        meta[field] = p[field]
                if p.get("sme"):
                    meta["sme"] = True

            st = org_stats[pic]
            eu_amt = float(p.get("net_ec_contribution_eur", 0.0))
            cost_amt = float(p.get("total_cost_eur", 0.0))
            st["grant_ids"].add(gid)
            if (p.get("role") or "").lower() == "coordinator":
                st["coord_ids"].add(gid)
            if is_term:
                st["term_ids"].add(gid)
            if p.get("end_of_participation"):
                st["ended_count"] += 1
            st["eu_sum"] += eu_amt
            st["cost_sum"] += cost_amt
            if year.isdigit() and len(year) == 4:
                st["yearly"][year] = round(st["yearly"][year] + eu_amt, 2)

            st["grants_list"].append(
                {
                    "grant_id": gid,
                    "acronym": c.get("acronym", gid),
                    "year": year,
                    "role": p.get("role", ""),
                    "status": c.get("status", ""),
                    "eu_eur": round(eu_amt, 2),
                    "in_pilot": gid in pilot_ids,
                }
            )

            seen_other = set()
            for other_pic, other_name, other_ctry in grant_pics:
                if other_pic != pic and other_pic not in seen_other:
                    seen_other.add(other_pic)
                    st["co_partners"][other_pic] += 1
                    if other_pic not in st["partner_info"] and other_name:
                        st["partner_info"][other_pic] = (other_name, other_ctry)

    profiles: dict[str, Any] = {}
    for pic in sorted(target_pics):
        meta = org_meta.get(pic)
        if not meta:
            continue
        st = org_stats[pic]
        eu_total = round(st["eu_sum"], 2)
        cost_total = round(st["cost_sum"], 2)
        eu_share_pct = round((eu_total / cost_total) * 100, 1) if cost_total > 0 else (100.0 if eu_total > 0 else 0.0)
        eu_share_pct = min(100.0, max(0.0, eu_share_pct))

        akey = normalize_address_key(meta["street"], meta["post_code"], meta["city"], meta["country"])
        same_addr_peers = [
            {"organisation_id": opic, "name": oname}
            for opic, oname in (orgs_by_addr.get(akey, {}) if akey else {}).items()
            if opic != pic
        ]
        same_addr_peers.sort(key=lambda x: x["name"])

        top_partners = sorted(st["co_partners"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        freq_partners = [
            {
                "organisation_id": opic,
                "name": st["partner_info"].get(opic, (opic, ""))[0],
                "country": st["partner_info"].get(opic, ("", ""))[1],
                "shared_grants": cnt,
                "has_profile": opic in target_pics,
            }
            for opic, cnt in top_partners
        ]

        # Deduplicate grants_list by grant_id (keep highest eu_eur row if org appears twice)
        best_grant_rows: dict[str, dict[str, Any]] = {}
        for g in st["grants_list"]:
            prev = best_grant_rows.get(g["grant_id"])
            if not prev or g["eu_eur"] > prev["eu_eur"]:
                best_grant_rows[g["grant_id"]] = g
        top_grants = sorted(best_grant_rows.values(), key=lambda g: (-g["eu_eur"], g["grant_id"]))[:10]

        profiles[pic] = {
            **meta,
            "horizon_totals": {
                "total_grants": len(st["grant_ids"]),
                "coordinator_grants": len(st["coord_ids"]),
                "terminated_grants": len(st["term_ids"]),
                "ended_participations": st["ended_count"],
                "total_eu_promised_eur": eu_total,
                "total_project_cost_eur": cost_total,
                "eu_funding_share_pct": eu_share_pct,
            },
            "yearly_eu_promised_eur": {yr: st["yearly"][yr] for yr in sorted(st["yearly"].keys())},
            "frequent_partners": freq_partners,
            "same_address_org_count": len(same_addr_peers),
            "same_address_examples": [p["name"] for p in same_addr_peers[:5]],
            "pilot_grant_ids": sorted(pilot_grants_by_pic.get(pic, [])),
            "top_horizon_grants": top_grants,
        }

    return {
        "schema_version": "1.0",
        "snapshot_date": snapshot_date,
        "total_horizon_grants_analyzed": len(all_cases),
        "profile_count": len(profiles),
        "organisations": profiles,
    }


def write_cases(cases: list[dict[str, Any]], snapshot_meta: dict[str, Any], org_profiles: dict[str, Any]) -> None:
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    CASES_DIR.mkdir(parents=True, exist_ok=True)

    (SNAPSHOTS_DIR / "cordis_horizon_snapshot.json").write_text(
        json.dumps(snapshot_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (ROOT_DIR / "data" / "org_profiles.json").write_text(
        json.dumps(org_profiles, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    for case in cases:
        case_dir = CASES_DIR / case["grant_id"]
        (case_dir / "audits").mkdir(parents=True, exist_ok=True)
        (case_dir / "replies").mkdir(parents=True, exist_ok=True)
        (case_dir / "case.json").write_text(
            json.dumps(case, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch official EU CORDIS Horizon Europe pilot data.")
    parser.add_argument("--limit", type=int, default=100, help="Number of pilot grants (0 = all grants). Default: 100")
    parser.add_argument("--force-download", action="store_true", help="Re-download official CORDIS ZIP even if cached.")
    args = parser.parse_args()

    zip_path, sha256 = download_cordis_zip(RAW_CACHE_DIR / "cordis-HORIZONprojects-csv.zip", force=args.force_download)
    snapshot_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    print("Parsing official CORDIS project.csv and organization.csv...")
    all_cases = build_cases_from_zip(zip_path, snapshot_date)
    print(f"Parsed {len(all_cases):,} official Horizon Europe grants.")

    pilot = select_smart_pilot(all_cases, args.limit)
    buckets = defaultdict(int)
    for c in pilot:
        buckets[c.get("pilot_bucket", "all")] += 1

    snapshot_meta = {
        "source_name": "European Commission CORDIS — Horizon Europe Open Data",
        "source_url": CORDIS_HORIZON_ZIP_URL,
        "license": "European Commission Reuse Notice (Decision 2011/833/EU / CC BY 4.0)",
        "downloaded_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "snapshot_date": snapshot_date,
        "archive_sha256": sha256,
        "total_horizon_grants_in_archive": len(all_cases),
        "selected_grants_count": len(pilot),
        "pilot_buckets": dict(buckets),
    }

    print("Building full Horizon Europe track-record profiles for pilot organisations...")
    org_profiles = build_org_profiles(all_cases, pilot, snapshot_date)
    write_cases(pilot, snapshot_meta, org_profiles)
    print(f"Wrote {len(pilot)} grant folders to {CASES_DIR} and {org_profiles['profile_count']} organisation profiles to data/org_profiles.json")
    print("Pilot breakdown:", dict(buckets))
    return 0


if __name__ == "__main__":
    sys.exit(main())
