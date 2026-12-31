# Legal Notice, Data Provenance & Methodology

## 1. Purpose & Non-Accusatory Scope

**`open-eu-audit`** is an independent, open-source, version-controlled transparency project that checks arithmetic consistency and public documentation across European Union research grants using **official public EU open data**.

> **Important Notice:**  
> A difference between an EU grant's maximum budget ceiling (`ecMaxContribution`) and the sum of currently listed beneficiary allocations (`netEcContribution`) is **not** proof of missing funds, mismanagement, or wrongdoing. Grant ceilings represent maximum authorized commitments—not actual disbursed cash. Differences commonly arise from grant amendments, unallocated ceilings, partner withdrawals, corporate restructurings, or nationally funded associated partners (such as Swiss or UK entities listed at `€0` EU contribution).

No automated check, contributor scorecard, or consensus status in this repository constitutes legal, financial, or official audit advice, nor an allegation of fraud or illegality against any person, company, university, or public body.

---

## 2. Official Public Data Sources & Attribution

All baseline grant records are downloaded directly from official European Commission open-data portals:
- **CORDIS (Horizon Europe 2021–2027, Horizon 2020 2014–2020, FP7 2007–2013):** https://cordis.europa.eu/ (`project.csv` and `organization.csv`)
- **EU Financial Transparency System (FTS 2025 Direct Management ≥€100k):** https://ec.europa.eu/budget/financial-transparency-system/index.html (`2025_FTS_dataset_en.xlsx`)
- **Kohesio (EU Regional & Cohesion Funds ≥€5M):** https://kohesio.ec.europa.eu/
- License / Reuse: European Commission Reuse Notice (Decision 2011/833/EU, CC BY 4.0 where applicable). Source attribution and exact download timestamps are recorded in `data/snapshots/`.

This project is built completely clean-room from official EU public data.

---

## 3. Factual-Only & EU Accounting Rules (Enforced Automatically)

Every submitted scorecard is checked automatically by `scripts/validate_scorecard.py` before it can be merged:
1. **No Accusatory Language:** Submissions containing unverified accusations of criminal or fraudulent conduct (e.g., *"fraud"*, *"scam"*, *"embezzlement"*, *"stolen"*, *"corrupt"*) are automatically rejected.
2. **Reproducible Arithmetic:** Reported numbers must match the official EU snapshot stored in `site/data/case_shards/` within `€0.05` rounding tolerance.
3. **Verifiable Public Links:** Every scorecard must cite at least one live, accessible official `.europa.eu` source (`https://...`), and distinguish between maximum grant ceilings and actual disbursed payments.
4. **Official EU Accounting Guardrails (`EU-R1`–`EU-R8`):** Published in full at [`eu-accounting-rules.html`](https://vektorerror.github.io/open-eu-audit/eu-accounting-rules.html) and machine-readable [`site/data/eu-accounting-rules.json`](site/data/eu-accounting-rules.json). Eliminates systematic false positives from FTS multi-tranche commitments (`EU-R1`), sub-€100 rounding & Col V amendments (`EU-R2`), ABAC unsplit joint contracts (`EU-R3`), Clean Sky 2 GAM umbrella grants (`EU-R4`), portable ERC transfers / MSCA Global Fellowships / `ecContribution` matching (`EU-R5`), €0-gap terminated grants (`EU-R6`), FTS Col Y Art. 38 provisional commitments (`EU-R7`), and legacy FP7 unsplit exports (`EU-R8`). Any contributor citing an independent external primary source can still override reporting-convention guardrails.

---

## 4. Tiered "Community Notes" Consensus Rules

To prevent single-AI mistakes or coordinated spam from distorting results, consensus is computed automatically by `scripts/build_consensus.py` using both **contributor diversity** and **AI brand diversity**:

| Traffic Light | Status | Requirement |
| :--- | :--- | :--- |
| **Gray** | `Needs Checks` | Fewer than 3 independent contributors OR fewer than 2 distinct AI brands |
| **Green / Red (Early)** | `Early Agreement` | **3+ distinct contributors** AND **2+ distinct AI brands** agree on the outcome |
| **Green / Red (Strong)** | `Strong Consensus` | **5+ distinct contributors** AND **3+ distinct AI brands** agree on the outcome |
| **Yellow** | `Disputed / New Evidence` | Triggered immediately when any valid scorecard contradicts the majority using a **new official/external source link** (queuing 2+ fresh independent checks) OR when valid reports split without reaching a supermajority |

- **Anti-Spam Safeguards:** Maximum **1 scorecard per GitHub contributor per grant**; once the repository is public, automated merges also verify minimum GitHub account age (≥2 days).

---

## 5. Right of Reply (For Beneficiaries, Coordinators & EU Officers)

Any organisation, project coordinator, or public official listed in an EU grant record may submit an official public explanation or link missing public documentation (such as a grant amendment notice, partner change announcement, or final report) using the **Right of Reply** issue template in this repository.

Verified replies are stored permanently alongside the grant in `data/cases/<grant-id>/replies/` and displayed prominently at the top of that grant's view on the website.
