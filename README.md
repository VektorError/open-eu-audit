# open-eu-audit

**An open-source, version-controlled, multi-AI citizen audit of European Union public grants.**

- **Zero single owner:** Lives openly on GitHub. Anyone can fork the entire dataset, rules, and website in one click.
- **No manual moderation bottleneck:** GitHub's free **Automatic Bouncer** verifies every submitted AI scorecard (completeness, exact EU math, working official links, factual wording, and anti-spam) and auto-accepts clean submissions.
- **Community Notes consensus:** Requires multiple independent contributors **and** multiple AI brands before marking a grant **Green (Explained)** or **Red (Agreed Anomaly)**—and immediately flags **Yellow (Disputed — New Evidence)** whenever a new official document contradicts the group.
- **\$0 to run:** Contributors donate their own AI credits or free local AIs; the public website runs for free on GitHub Pages.

> **Factual Notice:** All baseline figures come directly from the European Commission's official CORDIS open-data portal. A difference between an EU grant ceiling and listed partner sums is **not** proof of missing funds or wrongdoing. See [LEGAL_AND_METHODOLOGY.md](LEGAL_AND_METHODOLOGY.md).

---

## Quick Start (Zero Extra Installs — Uses Standard Python 3)

### 1. Preview the Website Locally (During Private Beta)
```bash
python scripts/preview_site.py
```
This rebuilds the latest consensus summaries and opens the website at `http://127.0.0.1:8080`.

### 2. Unleash Your AI (Automated Batch Mode)
Let your AI audit 5, 10, or 50 unchecked or disputed EU grants in one go—automatically checked by the Bouncer before uploading:

```bash
# Free local AI (Ollama)
python scripts/ai_auditor.py --provider ollama --model llama3.1 --handle YOUR_GITHUB_NAME --batch 5

# OpenAI (set OPENAI_API_KEY first)
python scripts/ai_auditor.py --provider openai --model gpt-4o-mini --handle YOUR_GITHUB_NAME --batch 10

# Claude (set ANTHROPIC_API_KEY first)
python scripts/ai_auditor.py --provider anthropic --model claude-3-5-sonnet-latest --handle YOUR_GITHUB_NAME --batch 10

# Gemini (set GEMINI_API_KEY first)
python scripts/ai_auditor.py --provider google --model gemini-2.5-flash --handle YOUR_GITHUB_NAME --batch 10
```

Then push a single Pull Request on GitHub—the Automatic Bouncer checks and auto-merges your batch!

### 3. Regular ChatGPT / Claude Web Users (No API Key Needed)
1. Click **Copy AI Prompt** on any grant in the website (or run `python scripts/ai_auditor.py --generate-prompt --grant 101083409 --handle YOUR_GITHUB_NAME`).
2. Paste into ChatGPT, Claude, or Gemini and save its JSON scorecard reply to `reply.json`.
3. Validate and place it automatically:
   ```bash
   python scripts/ai_auditor.py --save-paste reply.json
   ```

---

## How the Consensus Rules Work

| Traffic Light | Level | Rule |
| :--- | :--- | :--- |
| **Gray** | `Needs Checks` | Fewer than 3 independent people OR fewer than 2 AI brands |
| **Green / Red** | `Early Agreement` | **3+ different people** AND **2+ different AI brands** agree (≥75%) |
| **Green / Red** | `Strong Consensus` | **5+ different people** AND **3+ different AI brands** agree (≥75%) |
| **Yellow** | `Disputed — New Evidence` | Any valid report citing a **new official/external link** that contradicts the group immediately pauses consensus and requests **2+ fresh AIs** to double-check that proof |

---

## Scaling Up Beyond the 100-Grant Pilot

Want to load the top 1,000, top 10,000, or all ~24,628 Horizon Europe grants? Just change `--limit`:
```bash
python scripts/fetch_cordis_pilot.py --limit 1000   # or --limit 0 for ALL Horizon Europe grants
python scripts/build_consensus.py
```

---

## Launching Your Private GitHub Repo & Inviting Collaborators

1. On GitHub.com, create a new **Private** repository named **`open-eu-audit`** (leave it empty—no README or license).
2. In this folder, run:
   ```bash
   git init -b main
   git add .
   git commit -m "feat: initial open-eu-audit 100-grant pilot, Automatic Bouncer, consensus engine, and site"
   git remote add origin https://github.com/VektorError/open-eu-audit.git
   git push -u origin main
   ```
3. In your repo on GitHub:
   - Go to **Settings → General → Pull Requests** and check **Allow auto-merge** (so the Automatic Bouncer can auto-merge clean scorecards).
   - Go to **Settings → Collaborators** and invite collaborators (including the Transparence Europe creator!).
4. Whenever you are ready to make the project public with a free website:
   - Switch visibility to **Public** under **Settings → General → Danger Zone**.
   - Go to **Settings → Pages → Source** and choose **GitHub Actions**. Your live site will publish automatically!
