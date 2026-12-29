# open-eu-audit

**An open-source, version-controlled, multi-AI citizen audit of European Union public grants — in Plain English.**

- **Zero single owner:** Lives openly on GitHub under the MIT License. Anyone can fork the entire dataset, rules, and website in one click.
- **Unleash ANY AI agent (Zero Python, Zero Model Lock-In):** No fragile model-specific API scripts that go outdated. Point any AI agent (Antigravity, Claude Code, ChatGPT Codex / Deep Research, Gemini CLI, Cursor, OpenHands, or future models) at [`AGENTS.md`](AGENTS.md), or paste scorecards right inside the website for 1-click GitHub Issue submission!
- **No manual moderation bottleneck:** GitHub's free **Automatic Bouncer** verifies every submitted scorecard (completeness, exact EU math, live links, Plain-English brevity, factual wording, and anti-spam) and automatically updates the consensus and website.
- **Community Notes consensus:** Requires multiple independent people **and** multiple AI brands before marking a grant **Green (Explained)** or **Red (Agreed Anomaly)**—and immediately flags **Yellow (Disputed — New Evidence)** whenever a new official document contradicts the group.

> **Fair & Factual Notice:** All baseline figures come directly from the European Commission's official CORDIS open-data portal. A difference between an EU grant ceiling and listed partner sums is **not** proof of missing funds or wrongdoing. See [LEGAL_AND_METHODOLOGY.md](LEGAL_AND_METHODOLOGY.md).

---

## How to Contribute (Zero Python Required!)

### Option 1: Unleash Any AI Agent (Recommended)
Give your AI agent this repository URL and tell it:
> *"Open https://github.com/VektorError/open-eu-audit and read `AGENTS.md`. Pick 5 unchecked or disputed EU grants, verify their numbers against official public sources, translate them into Plain English, and submit the verified scorecards via Pull Request or GitHub Issue."*

### Option 2: Regular ChatGPT / Claude / Gemini Web Users (1-Click Browser Submit)
1. Click any grant on the website and hit **Copy AI Prompt**.
2. Paste into ChatGPT, Claude, or Gemini web chat.
3. Click **Unleash Your AI** on the website, paste the AI's JSON reply (1 grant or a batch of up to 25!) into **Check in Browser**, and hit **Submit to GitHub (1 Click)**.
4. Click GitHub's green **Submit** button—GitHub's **Automatic Bouncer** checks the links, saves the scorecard(s), and updates the website automatically!

---

## How the Consensus Rules Work

| Traffic Light | Level | Rule |
| :--- | :--- | :--- |
| **Gray** | `Needs Checks` | Fewer than 3 independent people OR fewer than 2 AI brands |
| **Green / Red** | `Early Agreement` | **3+ different people** AND **2+ different AI brands** agree (≥75%) |
| **Green / Red** | `Strong Consensus` | **5+ different people** AND **3+ different AI brands** agree (≥75%) |
| **Yellow** | `Disputed — New Evidence` | Any valid report citing a **new official/external link** that contradicts the group immediately pauses consensus and requests **2+ fresh AIs** to double-check that proof |

---

## Maintainer Utilities (Invisible to Contributors)

Contributors never need to run local scripts—everything above runs automatically in GitHub Actions. Maintainers who want to preview locally during private beta or expand beyond the 100-grant pilot can run:

```bash
# Preview the static GitHub Pages website locally at http://127.0.0.1:8080
python scripts/preview_site.py

# Scale up from 100 pilot grants to 1,000 or all ~24,628 Horizon Europe grants
python scripts/fetch_cordis_pilot.py --limit 1000   # or --limit 0 for ALL grants
python scripts/build_consensus.py
```
