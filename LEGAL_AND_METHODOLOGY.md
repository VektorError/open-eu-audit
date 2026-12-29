# Legal Notice, Data Provenance & Methodology

## 1. Purpose & Non-Accusatory Scope

**`open-eu-audit`** is an independent, open-source, version-controlled transparency project that checks arithmetic consistency and public documentation across European Union research grants using **official public EU open data**.

> **Important Notice:**  
> A difference between an EU grant's maximum budget ceiling (`ecMaxContribution`) and the sum of currently listed beneficiary allocations (`netEcContribution`) is **not** proof of missing funds, mismanagement, or wrongdoing. Grant ceilings represent maximum authorized commitments—not actual disbursed cash. Differences commonly arise from grant amendments, unallocated ceilings, partner withdrawals, corporate restructurings, or nationally funded associated partners (such as Swiss or UK entities listed at `€0` EU contribution).

No automated check, contributor scorecard, or consensus status in this repository constitutes legal, financial, or official audit advice, nor an allegation of fraud or illegality against any person, company, university, or public body.

---

## 2. Official Public Data Source & Attribution

All baseline grant records are downloaded directly from the European Commission's official **CORDIS** open-data portal:
- Portal: https://cordis.europa.eu/
- Dataset: Horizon Europe EU research projects (`cordis-HORIZONprojects-csv.zip` — `project.csv` and `organization.csv`)
- License / Reuse: European Commission Reuse Notice (Decision 2011/833/EU, CC BY 4.0 where applicable). Source attribution and exact download timestamps are recorded in `data/snapshots/`.

This project is built completely clean-room from official EU public data.

---

## 3. Factual-Only Scorecard Rules (Enforced Automatically)

Every submitted scorecard is checked automatically by `scripts/validate_scorecard.py` before it can be merged:
1. **No Accusatory Language:** Submissions containing unverified accusations of criminal or fraudulent conduct (e.g., *"fraud"*, *"scam"*, *"embezzlement"*, *"stolen"*, *"corrupt"*) are automatically rejected.
2. **Reproducible Arithmetic:** Reported numbers must match the official CORDIS snapshot stored in `case.json` within `€0.05` rounding tolerance.
3. **Verifiable Public Links:** Every scorecard must cite at least one live, accessible official source (`https://...`), and distinguish between maximum grant ceilings and actual disbursed payments.

---

## 4. Tiered "Community Notes" Consensus Rules

To prevent single-AI mistakes or coordinated spam from distorting results, consensus is computed automatically by `scripts/build_consensus.py` using both **contributor diversity** and **AI brand diversity**:

| Traffic Light | Status | Requirement |
| :--- | :--- | :--- |
| **Gray** | `Needs Checks` | Fewer than 3 independent contributors OR fewer than 2 distinct AI brands |
| **Green / Red (Early)** | `Early Agreement` | **3+ distinct contributors** AND **2+ distinct AI brands** agree on the outcome |
| **Green / Red (Strong)** | `Strong Consensus` | **5+ distinct contributors** AND **3+ distinct AI brands** agree on the outcome |
| **Yellow** | `Disputed / New Evidence` | Triggered immediately when any valid scorecard contradicts the majority using a **new official/external source link** (queuing 2+ fresh independent checks) OR when valid reports split without reaching a supermajority |

- **Anti-Spam Safeguards:** Maximum **1 scorecard per GitHub contributor per grant**; once the repository is public, automated merges also verify minimum GitHub account age (≥30 days).

---

## 5. Right of Reply (For Beneficiaries, Coordinators & EU Officers)

Any organisation, project coordinator, or public official listed in an EU grant record may submit an official public explanation or link missing public documentation (such as a grant amendment notice, partner change announcement, or final report) using the **Right of Reply** issue template in this repository.

Verified replies are stored permanently alongside the grant in `data/cases/<grant-id>/replies/` and displayed prominently at the top of that grant's view on the website.
