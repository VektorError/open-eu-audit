#!/usr/bin/env python3
"""
Build the complete multi-programme sharded open-eu-audit catalog from official
European Commission open datasets:
  - HORIZON : Horizon Europe (2021-2027)   [existing site/data/case_shards/00..3f.json]
  - H2020   : Horizon 2020 (2014-2020)     [site/data/case_shards/H2020/00..3f.json]
  - FP7     : FP7 (2007-2013)              [site/data/case_shards/FP7/00..3f.json]
  - FTS     : EU Direct Funds (FTS 2025)   [site/data/case_shards/FTS/00..3f.json]
  - KOHESIO : Regional Funds (>= EUR 5M)   [site/data/case_shards/KOHESIO/00..3f.json]

Zero external dependencies (Python 3 standard library only).
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_CACHE_DIR = ROOT_DIR / "data" / "raw_cache"
SNAPSHOTS_DIR = ROOT_DIR / "data" / "snapshots"
CASE_SHARDS_DIR = ROOT_DIR / "site" / "data" / "case_shards"

sys.path.insert(0, str(ROOT_DIR / "scripts"))
from fetch_cordis_pilot import NUM_SHARDS, classify_topic, parse_euro, shard_hex  # noqa: E402

COUNTRY_NAME_TO_CODE = {
    "austria": "AT", "belgium": "BE", "bulgaria": "BG", "croatia": "HR", "cyprus": "CY",
    "czechia": "CZ", "czech republic": "CZ", "denmark": "DK", "estonia": "EE", "finland": "FI",
    "france": "FR", "germany": "DE", "greece": "EL", "hungary": "HU", "ireland": "IE",
    "italy": "IT", "latvia": "LV", "lithuania": "LT", "luxembourg": "LU", "malta": "MT",
    "netherlands": "NL", "the netherlands": "NL", "poland": "PL", "portugal": "PT",
    "romania": "RO", "slovakia": "SK", "slovenia": "SI", "spain": "ES", "sweden": "SE",
    "united kingdom": "UK", "switzerland": "CH", "norway": "NO", "iceland": "IS",
    "israel": "IL", "turkey": "TR", "türkiye": "TR", "turkiye": "TR", "ukraine": "UA",
    "serbia": "RS", "united states": "US", "canada": "CA", "australia": "AU", "japan": "JP",
    "china": "CN", "india": "IN", "brazil": "BR", "south africa": "ZA", "mexico": "MX",
    "morocco": "MA", "tunisia": "TN", "egypt": "EG", "kenya": "KE", "nigeria": "NG",
    "ethiopia": "ET", "albania": "AL", "bosnia and herzegovina": "BA", "montenegro": "ME",
    "north macedonia": "MK", "moldova": "MD", "georgia": "GE", "armenia": "AM",
    "lebanon": "LB", "jordan": "JO", "colombia": "CO", "peru": "PE", "argentina": "AR",
    "south korea": "KR", "korea, republic of": "KR", "republic of korea": "KR",
    "new zealand": "NZ", "singapore": "SG", "indonesia": "ID", "vietnam": "VN", "viet nam": "VN",
    "pakistan": "PK", "bangladesh": "BD", "afghanistan": "AF", "syria": "SY", "yemen": "YE",
    "democratic republic of the congo": "CD", "senegal": "SN", "ghana": "GH", "uganda": "UG",
    "tanzania": "TZ", "cameroon": "CM", "mali": "ML", "niger": "NE", "chad": "TD",
    "sudan": "SD", "south sudan": "SS", "somalia": "SO", "iraq": "IQ", "palestine": "PS",
    "kosovo": "XK", "belarus": "BY", "russian federation": "RU", "russia": "RU",
    "interreg": "EU", "european union": "EU",
}


def to_country_code(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if len(s) == 2 and s.isalpha():
        return s.upper()
    low = s.lower()
    if low in COUNTRY_NAME_TO_CODE:
        return COUNTRY_NAME_TO_CODE[low]
    # Handle "Belgium*" or "France (FR)" style strings
    cleaned = re.sub(r"[^a-z\s]", "", low).strip()
    if cleaned in COUNTRY_NAME_TO_CODE:
        return COUNTRY_NAME_TO_CODE[cleaned]
    return s[:2].upper() if len(s) >= 2 else ""


def excel_serial_to_iso(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    try:
        n = int(float(s))
        if 20000 <= n <= 70000:
            return (date(1899, 12, 30) + timedelta(days=n)).isoformat()
    except Exception:
        pass
    return ""


def open_csv_from_zip(zf: zipfile.ZipFile, filename: str) -> csv.DictReader:
    raw = zf.read(filename)
    text = raw.decode("utf-8-sig", errors="replace")
    first_line = text.splitlines()[0] if text else ""
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    return csv.DictReader(io.StringIO(text), delimiter=delimiter)


def build_cordis_programme(zip_path: Path, programme: str, snapshot_date: str) -> list[dict[str, Any]]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = {Path(n).name.lower(): n for n in zf.namelist()}
        project_file = names["project.csv"]
        org_file = names["organization.csv"]

        orgs_by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in open_csv_from_zip(zf, org_file):
            pid = (row.get("projectID") or "").strip()
            if not pid:
                continue
            pic = (row.get("organisationID") or "").strip()
            # H2020 & FP7 may use netEcContribution or ecContribution (FP7 sometimes leaves netEcContribution blank)
            net_raw = (row.get("netEcContribution") or "").strip()
            ec_raw = (row.get("ecContribution") or "").strip()
            net_ec = parse_euro(net_raw if net_raw else ec_raw)
            ec_contrib = parse_euro(ec_raw if ec_raw else net_raw)
            total_cost = parse_euro(row.get("totalCost"))
            end_part = (row.get("endOfParticipation") or "false").strip().lower() == "true"
            is_sme = (row.get("SME") or "false").strip().lower() == "true"
            act_type = (row.get("activityType") or "").strip().upper()
            name = (row.get("name") or "").strip()
            country = (row.get("country") or "").strip().upper()
            city = (row.get("city") or "").strip()

            p_entry: dict[str, Any] = {
                "organisation_id": pic,
                "name": name,
                "country": country,
                "role": (row.get("role") or "").strip(),
                "net_ec_contribution_eur": float(net_ec),
                "total_cost_eur": float(total_cost),
            }
            if city:
                p_entry["city"] = city
            if is_sme:
                p_entry["sme"] = True
            if act_type:
                p_entry["activity_type"] = act_type
            if end_part:
                p_entry["end_of_participation"] = True
            if ec_contrib != net_ec:
                p_entry["ec_contribution_eur"] = float(ec_contrib)
            orgs_by_project[pid].append(p_entry)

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

            ended_count = sum(1 for p in partners if p.get("end_of_participation"))
            zero_assoc_count = sum(
                1
                for p in partners
                if p["role"].lower() == "associatedpartner" and p["net_ec_contribution_eur"] == 0.0
            )
            coordinator = next((p for p in partners if p["role"].lower() == "coordinator"), None)
            if not coordinator and partners:
                coordinator = partners[0]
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
                info_notes.append(f"{zero_assoc_count} associated partner(s) listed at €0 EU contribution")
            if ended_count > 0:
                info_notes.append(f"{ended_count} organisation entry marked endOfParticipation=true")

            title = (row.get("title") or "").strip()
            keywords = (row.get("keywords") or "").strip()
            topics_code = (row.get("topics") or "").strip()
            objective = (row.get("objective") or "").strip()
            if len(objective) > 420:
                objective = objective[:417].rsplit(" ", 1)[0] + "..."

            topic_label = classify_topic(title, keywords, topics_code)
            cases.append(
                {
                    "grant_id": pid,
                    "programme": programme,
                    "acronym": (row.get("acronym") or pid).strip(),
                    "title": title,
                    "objective": objective,
                    "topic": topic_label,
                    "status": status,
                    "start_date": (row.get("startDate") or "").strip(),
                    "end_date": (row.get("endDate") or "").strip(),
                    "ec_signature_date": (row.get("ecSignatureDate") or "").strip(),
                    "framework_programme": (row.get("frameworkProgramme") or programme).strip(),
                    "funding_scheme": (row.get("fundingScheme") or "").strip(),
                    "topics": topics_code,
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
                    "auto_screening": {"flags": auto_flags, "notes": info_notes},
                    "partners": partners,
                }
            )
    return cases


def build_fts_programme(xlsx_path: Path, snapshot_date: str) -> list[dict[str, Any]]:
    """Parse official EU Financial Transparency System (FTS 2025) XLSX grouped by Legal Commitment (LC)."""
    groups: dict[str, dict[str, Any]] = {}
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        ss: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            for _, elem in ET.iterparse(zf.open("xl/sharedStrings.xml"), events=("end",)):
                if elem.tag.endswith("}si"):
                    ss.append("".join(t.text or "" for t in elem.iter() if t.tag.endswith("}t")))
                    elem.clear()

        hdr_by_col: dict[str, str] | None = None
        for _, elem in ET.iterparse(zf.open("xl/worksheets/sheet1.xml"), events=("end",)):
            if not elem.tag.endswith("}row"):
                continue
            row_dict: dict[str, str] = {}
            for c in elem:
                ref = c.attrib.get("r", "")
                col = "".join(ch for ch in ref if ch.isalpha())
                t = c.attrib.get("t")
                v = c.find("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v")
                if v is not None and v.text is not None:
                    val = ss[int(v.text)] if t == "s" else v.text
                else:
                    is_el = c.find("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}is")
                    val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t")) if is_el is not None else ""
                row_dict[col] = val
            elem.clear()

            if hdr_by_col is None:
                hdr_by_col = row_dict
                continue

            lc_raw = (row_dict.get("E") or "").strip()
            bref_raw = (row_dict.get("F") or "").strip()
            lc = lc_raw if lc_raw and lc_raw not in ("-", "N/A", "N/A - Not applicable") else bref_raw
            if not lc or lc in ("-", "N/A", "N/A - Not applicable"):
                continue

            name = (row_dict.get("G") or "").strip()
            vat = (row_dict.get("I") or "").strip()
            is_nfpo = (row_dict.get("J") or "").strip().lower() == "yes"
            is_ngo = (row_dict.get("K") or "").strip().lower() == "yes"
            is_coord = (row_dict.get("L") or "").strip().lower() == "yes"
            city = (row_dict.get("N") or "").strip()
            country = to_country_code(row_dict.get("P") or "")

            ben_contracted = parse_euro(row_dict.get("R"))
            ben_est = parse_euro(row_dict.get("S"))
            ben_amt = ben_contracted if ben_contracted > 0 else ben_est

            lc_total = parse_euro(row_dict.get("W"))
            if lc_total <= 0:
                lc_total = parse_euro(row_dict.get("U"))
            lc_consumed = parse_euro(row_dict.get("X"))

            if lc not in groups:
                subject = (row_dict.get("AD") or "").strip()
                dept = (row_dict.get("AE") or "").strip()
                prog_name = (row_dict.get("AH") or "").strip()
                budget_line = (row_dict.get("AG") or "").strip()
                contract_type = (row_dict.get("AL") or "").strip()
                acronym = (row_dict.get("AC") or "").strip()
                if not acronym or acronym in ("-", "N/A") or acronym.startswith("N/A"):
                    acronym = (subject[:36].rsplit(" ", 1)[0] if len(subject) > 36 else subject) or lc
                groups[lc] = {
                    "lc": lc,
                    "year": (row_dict.get("A") or "2025").strip(),
                    "acronym": acronym[:45],
                    "subject": subject or budget_line or lc,
                    "dept": dept,
                    "prog_name": prog_name,
                    "budget_line": budget_line,
                    "contract_type": contract_type,
                    "start_date": excel_serial_to_iso(row_dict.get("AJ") or ""),
                    "end_date": excel_serial_to_iso(row_dict.get("AK") or ""),
                    "ceiling": lc_total,
                    "consumed": lc_consumed,
                    "partners": [],
                }
            else:
                g = groups[lc]
                if lc_total > g["ceiling"]:
                    g["ceiling"] = lc_total
                if lc_consumed > g["consumed"]:
                    g["consumed"] = lc_consumed

            role = "coordinator" if is_coord else ("NGO" if is_ngo else ("NFPO" if is_nfpo else "beneficiary"))
            p_entry: dict[str, Any] = {
                "organisation_id": vat or "",
                "name": name or "Unnamed beneficiary",
                "country": country,
                "role": role,
                "net_ec_contribution_eur": float(ben_amt),
                "total_cost_eur": float(ben_amt),
            }
            if city:
                p_entry["city"] = city
            if is_ngo:
                p_entry["activity_type"] = "NGO"
            groups[lc]["partners"].append(p_entry)

    cases: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    for lc, g in groups.items():
        if g["ceiling"] < Decimal("100000.00"):
            continue
        safe_lc = re.sub(r"[^A-Za-z0-9_-]", "_", lc).strip("_")[:28] or "LC"
        gid = f"FTS{g['year']}-{safe_lc}"
        if gid in used_ids:
            suffix = 2
            while f"{gid}_{suffix}" in used_ids:
                suffix += 1
            gid = f"{gid}_{suffix}"
        used_ids.add(gid)

        partners = g["partners"]
        ceiling: Decimal = g["ceiling"]
        sum_partners = sum(
            (Decimal(str(p["net_ec_contribution_eur"])) for p in partners),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # In FTS, single-beneficiary commitments sometimes leave per-beneficiary contracted blank when total is on LC
        if len(partners) == 1 and sum_partners == Decimal("0.00") and ceiling > 0:
            partners[0]["net_ec_contribution_eur"] = float(ceiling)
            partners[0]["total_cost_eur"] = float(ceiling)
            sum_partners = ceiling

        gap = (ceiling - sum_partners).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        gap_pct = float((gap / ceiling * Decimal("100")).quantize(Decimal("0.01"))) if ceiling > 0 else 0.0

        coord = next((p for p in partners if p["role"] == "coordinator"), partners[0] if partners else None)
        countries = sorted({p["country"] for p in partners if p["country"]})

        auto_flags: list[str] = []
        if abs(gap) >= Decimal("100.00"):
            auto_flags.append("allocation_gap")

        # Keep partners list bounded to top 30 by euro amount on massive multi-hundred-row FTS commitments for lean shards
        partners_sorted = sorted(partners, key=lambda x: -x["net_ec_contribution_eur"])
        objective = (
            f"EU Direct Management ({g['contract_type'] or 'Grant/Contract'}) — {g['prog_name']}. "
            f"Responsible EU department: {g['dept'] or 'European Commission'}. "
            f"Budget line: {g['budget_line'] or '—'}. "
            f"Consumed amount recorded: €{float(g['consumed']):,.2f}."
        )
        if len(objective) > 420:
            objective = objective[:417].rsplit(" ", 1)[0] + "..."

        topic_label = classify_topic(f"{g['subject']} {g['prog_name']}", g["budget_line"], "")
        if topic_label == "Science & Society" and g["prog_name"]:
            pl = g["prog_name"].lower()
            if any(k in pl for k in ("erasmus", "education", "youth", "culture", "creative")):
                topic_label = "Education & Culture"
            elif any(k in pl for k in ("humanitarian", "external", "neighbourhood", "global", "migration", "border", "asylum")):
                topic_label = "External Aid & Borders"
            elif any(k in pl for k in ("defence", "security", "military")):
                topic_label = "Defence & Security"
            else:
                topic_label = "EU Direct Grants & Contracts"

        cases.append(
            {
                "grant_id": gid,
                "programme": "FTS",
                "acronym": g["acronym"],
                "title": g["subject"][:220],
                "objective": objective,
                "topic": topic_label,
                "status": "SIGNED",
                "start_date": g["start_date"] or f"{g['year']}-01-01",
                "end_date": g["end_date"],
                "ec_signature_date": f"{g['year']}-01-01",
                "framework_programme": g["prog_name"] or "EU Financial Transparency System (FTS)",
                "funding_scheme": g["contract_type"] or "Direct Management",
                "topics": g["budget_line"][:120],
                "cordis_url": "https://ec.europa.eu/budget/financial-transparency-system/index.html",
                "snapshot_date": snapshot_date,
                "coordinator": {
                    "name": coord["name"] if coord else "",
                    "country": coord["country"] if coord else "",
                    "organisation_id": coord["organisation_id"] if coord else "",
                },
                "countries": countries,
                "financials": {
                    "eu_grant_ceiling_eur": float(ceiling),
                    "total_cost_eur": float(ceiling),
                    "sum_partner_allocations_eur": float(sum_partners),
                    "allocation_gap_eur": float(gap),
                    "allocation_gap_pct": gap_pct,
                    "partner_row_count": len(partners),
                    "ended_participations": 0,
                    "zero_eu_associated_partners": 0,
                },
                "auto_screening": {"flags": auto_flags, "notes": [f"Official EU FTS {g['year']} direct budget commitment ({lc})"]},
                "partners": partners_sorted[:40],
            }
        )
    return cases


def build_kohesio_programme(json_path: Path, snapshot_date: str) -> list[dict[str, Any]]:
    """Parse official European Commission Kohesio major regional projects (>= EUR 5M)."""
    raw_rows = json.loads(json_path.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for r in raw_rows:
        uid_obj = r.get("operation_unique_identifier")
        uid_url = uid_obj.get("url", "") if isinstance(uid_obj, dict) else str(uid_obj or "")
        qid = uid_url.rstrip("/").split("/")[-1]
        if not qid or not re.match(r"^Q\d+$", qid):
            continue
        gid = f"KOH-{qid}"
        if gid in seen_ids:
            continue
        seen_ids.add(gid)

        eu_budget = parse_euro(str(r.get("project_eu_budget") or "0"))
        total_elig = parse_euro(str(r.get("total_eligible_expenditure_amount") or str(eu_budget)))
        if eu_budget <= 0:
            continue

        title = (r.get("operation_name_english") or r.get("operation_name_programme_language") or gid).strip()
        summary = (r.get("operation_summary_english") or r.get("operation_summary_programme_language") or "").strip()
        country = to_country_code(r.get("country") or "")
        ma = (r.get("managingauthority") or r.get("programme_name") or f"Regional Authority ({r.get('country') or 'EU'})").strip()
        fund = (r.get("fund_code") or "ERDF").strip()
        fund_name = (r.get("fund_name") or fund).strip()
        policy_obj = (r.get("policy_objective_label") or r.get("thematic_objective_label") or "").strip()
        cat_label = (r.get("category_label") or "").strip()
        start_dt = (r.get("operation_start_date") or "")[:10]
        end_dt = (r.get("operation_end_date") or "")[:10]
        cofin = (r.get("cofinancing_rate") or "").strip()

        objective = summary or f"{fund_name} regional infrastructure/cohesion project ({policy_obj or cat_label})."
        if cofin:
            objective = f"{objective} [EU co-financing rate: {cofin}%, Fund: {fund_name}]"
        if len(objective) > 420:
            objective = objective[:417].rsplit(" ", 1)[0] + "..."

        topic_label = classify_topic(f"{title} {policy_obj} {cat_label}", "", "")
        if topic_label == "Science & Society":
            topic_label = "Regional Infrastructure"

        short_acronym = title[:36].rsplit(" ", 1)[0] if len(title) > 36 else title
        partners = [
            {
                "organisation_id": "",
                "name": ma,
                "country": country,
                "role": "coordinator",
                "net_ec_contribution_eur": float(eu_budget),
                "total_cost_eur": float(total_elig if total_elig > 0 else eu_budget),
            }
        ]
        status = "CLOSED" if (end_dt and end_dt < "2025-01-01") else "SIGNED"

        cases.append(
            {
                "grant_id": gid,
                "programme": "KOHESIO",
                "acronym": short_acronym or gid,
                "title": title[:220],
                "objective": objective,
                "topic": topic_label,
                "status": status,
                "start_date": start_dt,
                "end_date": end_dt,
                "ec_signature_date": start_dt,
                "framework_programme": f"EU Cohesion Policy ({r.get('programming_period') or '2014-2020'}) — {fund_name}",
                "funding_scheme": fund,
                "topics": (cat_label or policy_obj)[:120],
                "cordis_url": f"https://kohesio.ec.europa.eu/en/projects/{qid}",
                "snapshot_date": snapshot_date,
                "coordinator": {"name": ma, "country": country, "organisation_id": ""},
                "countries": [country] if country else [],
                "financials": {
                    "eu_grant_ceiling_eur": float(eu_budget),
                    "total_cost_eur": float(total_elig if total_elig > 0 else eu_budget),
                    "sum_partner_allocations_eur": float(eu_budget),
                    "allocation_gap_eur": 0.0,
                    "allocation_gap_pct": 0.0,
                    "partner_row_count": 1,
                    "ended_participations": 0,
                    "zero_eu_associated_partners": 0,
                },
                "auto_screening": {"flags": [], "notes": [f"Major EU Cohesion project (>= €5M EU budget, {fund_name})"]},
                "partners": partners,
            }
        )
    return cases


def write_programme_shards(programme: str, cases: list[dict[str, Any]]) -> float:
    out_dir = CASE_SHARDS_DIR / programme
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.json"):
        old.unlink()
    buckets: dict[str, dict[str, Any]] = {f"{i:02x}": {} for i in range(NUM_SHARDS)}
    for c in cases:
        buckets[shard_hex(c["grant_id"])][c["grant_id"]] = c
    total_bytes = 0
    for skey, bucket in buckets.items():
        text = json.dumps(bucket, separators=(",", ":"), ensure_ascii=False)
        (out_dir / f"{skey}.json").write_text(text, encoding="utf-8")
        total_bytes += len(text.encode("utf-8"))
    mb = round(total_bytes / (1024 * 1024), 2)
    print(f"Wrote {programme}: {len(cases):,} grants across {NUM_SHARDS} shards ({mb} MB)")
    return mb


def main() -> int:
    snapshot_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    meta_programmes: dict[str, Any] = {}

    jobs = [
        ("H2020", RAW_CACHE_DIR / "cordis-h2020projects-csv.zip", "cordis"),
        ("FP7", RAW_CACHE_DIR / "cordis-fp7projects-csv.zip", "cordis"),
        ("FTS", RAW_CACHE_DIR / "2025_FTS_dataset_en.xlsx", "fts"),
        ("KOHESIO", RAW_CACHE_DIR / "kohesio_5m.json", "kohesio"),
    ]

    parser_only = set(sys.argv[1:])
    for prog, path, kind in jobs:
        if parser_only and prog not in parser_only:
            continue
        if not path.exists():
            print(f"Skipping {prog}: missing {path}")
            continue
        print(f"Building {prog} from {path.name}...")
        if kind == "cordis":
            cases = build_cordis_programme(path, prog, snapshot_date)
        elif kind == "fts":
            cases = build_fts_programme(path, snapshot_date)
        else:
            cases = build_kohesio_programme(path, snapshot_date)
        mb = write_programme_shards(prog, cases)
        total_eur = round(sum(c["financials"]["eu_grant_ceiling_eur"] for c in cases), 2)
        gap_cnt = sum(1 for c in cases if "allocation_gap" in c["auto_screening"]["flags"])
        term_cnt = sum(1 for c in cases if c["status"] == "TERMINATED")
        meta_programmes[prog] = {
            "count": len(cases),
            "total_eur": total_eur,
            "allocation_gap_cases": gap_cnt,
            "terminated_cases": term_cnt,
            "shards_mb": mb,
            "snapshot_date": snapshot_date,
        }
        print(f"  -> {prog}: €{total_eur/1e9:.2f}B | {gap_cnt} math-gap | {term_cnt} terminated")

    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    snap_path = SNAPSHOTS_DIR / "eu_programmes_snapshot.json"
    snap_path.write_text(
        json.dumps({"updated_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "programmes": meta_programmes}, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
