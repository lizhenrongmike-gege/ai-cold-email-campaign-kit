<div align="center">

# 🚀 AI Cold Email Campaign Kit

### Build an entire cold outbound campaign by *talking to Claude*

**Apollo (lead list) → ICP scoring → personalized copy → Saleshandy (deploy)**

![Claude](https://img.shields.io/badge/Built_for-Claude-D97757?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Apollo](https://img.shields.io/badge/Apollo-Lead_Data-0A2540?style=for-the-badge)
![Saleshandy](https://img.shields.io/badge/Saleshandy-Sending-635BFF?style=for-the-badge)
![No Code Required](https://img.shields.io/badge/No_Code-Required-22C55E?style=for-the-badge)

**By Manthan Patel — [@LeadGenMan](https://www.youtube.com/@LeadGenMan)**

🔗 [LinkedIn](https://www.linkedin.com/in/leadgenmanthan/) • 📸 [Instagram](https://www.instagram.com/leadgenman/) • 🎥 [YouTube](https://www.youtube.com/@LeadGenMan) • 🎵 [TikTok](https://www.tiktok.com/@leadgenmanthan) • 🎬 [TiltIt](https://tiltit.video)

</div>

---

### 🎥 Watch the Full Guide

> **[▶️ Watch the full step-by-step setup on YouTube](https://youtu.be/_wfW3msqpYM)** — I walk through this entire kit end to end, from empty folder to loaded campaign.

[![Watch the full guide](https://img.youtube.com/vi/_wfW3msqpYM/maxresdefault.jpg)](https://youtu.be/_wfW3msqpYM)

---

### 🎓 Join the Community

Get help setting this up, share what's working, and learn AI-powered outbound with me and 1000s of others inside the **AI Inner Circle**.

> **[👉 Join the AI Inner Circle on Skool (free)](https://www.skool.com/ai-inner-circle/about)**

---

### 🛠️ Tools You'll Need

🎯 **[Apollo](https://get.apollo.io/manthan)** (lead list) • 📨 **[Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan)** (send) • 🚀 **[Smartlead](https://smartlead.ai/?via=manthan)** (inboxes) • 📥 **[Maildoso](https://maildoso.com/?ref=manthan)** (infra) • ⚙️ **[n8n](https://n8n.partnerlinks.io/manthan)** (automation)

---

## 📖 Table of Contents

- [What This Is](#-what-this-is)
- [Why It Works](#-why-it-works-the-brain-file-idea)
- [Tools You'll Need](#-tools-youll-need-1)
- [The Folder Structure](#-the-folder-structure)
- [Quick Start](#-quick-start)
- [The Pipeline](#-the-pipeline)
- [Worked Example (Real Run)](#-worked-example-real-run)
- [The ICP Scoring Rubric](#-the-icp-scoring-rubric)
- [The Copy Frameworks](#-the-copy-frameworks)
- [Prompts You Can Steal](#-prompts-you-can-steal)
- [Getting Your API Keys](#-getting-your-api-keys)
- [Command Reference](#-command-reference)
- [Safety & Control](#-safety--control)
- [FAQ](#-faq)
- [Troubleshooting](#-troubleshooting)

---

## 🎯 What This Is

This is the exact system I use to build an entire cold outbound campaign by just talking to Claude. You describe your ideal customer in plain English, and the system:

1. **Finds the companies** that match your ICP (via Apollo)
2. **Scores and tiers them** against a rubric so you only chase the best fits
3. **Finds the decision-maker** at each one, with a *verified* email
4. **Writes a personalized 4-email sequence** for each person
5. **Loads them into your sending tool** (Saleshandy), ready to launch

No spreadsheets. No copy-pasting between ten tabs. No "spray and pray" templates. You stay in control at every step, and **nothing sends until you say so**.

> 💡 **What you're getting:** the folder, the brain file (`CLAUDE.md`), the scoring rubric, the copy frameworks, the Apollo + Saleshandy API docs, and working Python clients. Drop in your two API keys and run it.

---

## 🧠 Why It Works (The Brain File Idea)

Most people use AI for cold email like a vending machine: paste a prompt, get a generic email, send it. It reads like a robot wrote it, because one did.

This kit is different. The `CLAUDE.md` file is a **brain** that gives the AI a *process*, not just a prompt. Before every step it reads the matching strategy doc, the scoring rubric before it scores, the copy frameworks before it writes, so it never guesses and never drifts off-brand.

```
            ┌─────────────────────────────┐
            │        CLAUDE.md            │   ← the brain: routes every step
            │   "read the doc, then act"  │
            └──────────────┬──────────────┘
                           │
   ┌───────────────┬───────┴───────┬────────────────┐
   ▼               ▼               ▼                ▼
scoring         apollo          copy            saleshandy
rubric          API docs        frameworks       API docs
(how to         (how to         (how to          (how to
 score)          find leads)     write)           deploy)
```

**The result:** scored lists instead of random ones, decision-makers instead of info@ inboxes, and copy that sounds like a human who actually researched the company.

---

## 🔧 Tools You'll Need

These are the exact tools I run for AI-powered outbound. Sign up through the links below to get started.

| Tool | What It Does | Role in the Kit |
|------|--------------|-----------------|
| 🎯 [**Apollo**](https://get.apollo.io/manthan) | Lead database + enrichment. Find companies and decision-makers, reveal verified emails. | **Builds your list** (steps 1 & 2) |
| 📨 [**Saleshandy**](https://www.saleshandy.com/?p=v3&via=manthan) | Cold email platform. Sequences, sending, analytics. | **Sends your campaign** (step 4) |
| 🚀 [**Smartlead**](https://smartlead.ai/?via=manthan) | Alternative cold email platform. Unlimited inboxes, strong deliverability + warmup. | Sending alternative |
| 📥 [**Maildoso**](https://maildoso.com/?ref=manthan) | Email infrastructure. Spin up sending domains and inboxes with proper deliverability. | Inbox infrastructure |
| ⚙️ [**n8n**](https://n8n.partnerlinks.io/manthan) | Workflow automation. Run the pipeline on autopilot, schedule runs, sync to your CRM. | Automation layer |

> You only strictly need **Apollo + Saleshandy** to run the core kit. The rest scale it up.

---

## 📁 The Folder Structure

```
ai-cold-email-campaign/
├── CLAUDE.md                ← 🧠 The Brain (tells Claude what to do, in order)
├── 1-scoring-criteria.md    ← 🎯 ICP Scoring Rubric (0-100, tiers)
├── 2-apollo-api-docs.md     ← 🔍 Apollo API reference (build the lead list)
├── 3-copy-frameworks.md     ← ✍️  Email Copy Rules (3 frameworks)
├── 4-saleshandy-api-docs.md ← 📨 Saleshandy API reference (deploy)
├── .env                     ← 🔑 Your API keys (gitignored, NEVER committed)
├── .env.example             ←    Template to copy
├── lib/
│   ├── apollo_client.py     ←    Apollo: companies + decision-makers + emails
│   └── saleshandy_client.py ←    Saleshandy: import prospects + activate
├── outputs/                 ← 📂 CSVs + sequences land here
└── requirements.txt         ←    Python dependencies
```

Every file is numbered so it reads top-to-bottom in pipeline order.

---

## ⚡ Quick Start

```bash
# 1. clone + enter
git clone https://github.com/manthanpatelll/ai-cold-email-campaign-kit.git
cd ai-cold-email-campaign-kit

# 2. install dependencies
pip install -r requirements.txt

# 3. add your two API keys
cp .env.example .env
#   open .env and paste APOLLO_API_KEY and SALESHANDY_API_KEY

# 4. open the folder in Claude (Claude Code, or paste CLAUDE.md into chat)
#    then just talk to it:  "Build a lead list of US video agencies, 50+ employees."
```

That's it. From here you drive it in plain English, and Claude runs the Python clients for you.

---

## 🧠 The Pipeline

The full flow, from an empty folder to a loaded campaign:

```
Your ICP (plain English: "US video agencies, 50+ employees")
         │
         ▼
[1] SCORE          → Apollo company search → 1-scoring-criteria.md → companies-scored.csv
         │
         ▼
[2] FIND CONTACTS  → Apollo people search at Tier 1 companies → reveal verified emails → contacts.csv
         │
         ▼
[3] WRITE COPY     → reads 3-copy-frameworks.md → personalized sequences → email-sequences.md
         │
         ▼
[4] DEPLOY         → imports prospects into Saleshandy sequence → loaded (no auto-send) 🚀
```

### [1] SCORE — Build & tier the company list
Apollo company search filtered to your ICP. Claude enriches each company and scores it 0-100 with `1-scoring-criteria.md`.

```bash
python lib/apollo_client.py --companies --limit 5 --locations "United States" --min-employees 50
```

### [2] FIND CONTACTS — Decision-makers + verified emails
For each Tier 1 company, Apollo finds the decision-maker and reveals the verified email.

```bash
python lib/apollo_client.py --contacts --from companies-scored.csv --tier 1 --limit 5
```

### [3] WRITE COPY — Personalized sequences
Claude reads `3-copy-frameworks.md` and writes a 4-step sequence per contact. Tier picks the framework: Tier 1 → Direct Value Prop, Tier 2 → Problem-Agitate-Solve, Tier 3 → Social Proof.

### [4] DEPLOY — Load into Saleshandy
Import prospects into a pre-created sequence. Use `--no-activate` to load without sending.

```bash
python lib/saleshandy_client.py --list
python lib/saleshandy_client.py --deploy --sequence <SEQ_ID> --step <STEP_ID> --no-activate
```

> ⚠️ Create your sequence in the [Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan) UI first (the API imports into it, it can't create it). Drop `--no-activate` and connect a sending inbox to go live.

---

## 🎬 Worked Example (Real Run)

Here's an actual run selling **[TiltIt](https://tiltit.video)** (a tool that turns flat screen recordings into cinematic 3D videos) to US video editing agencies.

**The ask:** *"Build a lead list of US video editing agencies with more than 50 employees."*

**[1] SCORE** pulled 5 real companies and scored them:

| Company | Employees | Score | Tier |
|---------|-----------|-------|------|
| CARTEL Editing & Post-Production | 57 | **85** | 🥇 Tier 1 |
| Caravan | 91 | **83** | 🥇 Tier 1 |
| Promo Video Lab | 280 | 69 | 🥈 Tier 2 |
| Nebo Agency | 140 | 62 | 🥈 Tier 2 |
| Vyond | 280 | 60 | ⚠️ Tier 2 (competitor, DQ'd manually) |

> 🧠 The rubric scores, but **you make the final call.** Vyond scored Tier 2 on paper, but it's a video-creation platform (a competitor), so it gets dropped. That judgment is the difference between a list and a *good* list.

**[2] FIND CONTACTS** found the decision-maker at each Tier 1 company, with verified emails:

| Company | Decision-Maker | Title | Email |
|---------|----------------|-------|-------|
| CARTEL | Lauren B. | Partner / Managing Director | `lauren@cartel.tv` ✅ verified |
| Caravan | Bernardo M. | Head of Creative & Partner | `bernardo@wearecaravan.tv` ✅ verified |

**[3] WRITE COPY** wrote a personalized 4-step Direct Value Prop sequence for each, tailored to a post-production house vs. a creative studio.

**[4] DEPLOY** loaded both into Saleshandy, tagged `tiltit-tier1`, **not activated** (nothing sent).

**Empty folder → loaded campaign in minutes.**

---

## 🎯 The ICP Scoring Rubric

Every company is scored 0-100 across 6 weighted factors (full detail in [`1-scoring-criteria.md`](1-scoring-criteria.md)):

| Factor | Max | What scores high |
|--------|-----|------------------|
| Industry Fit | 25 | Exact-match industry to what you sell |
| Company Size | 20 | Your sweet-spot employee range |
| Service Offering | 20 | They do the thing your product helps with |
| Tech Stack | 15 | Tools that signal they'd adopt yours |
| Revenue | 10 | Budget to buy, not too big to be slow |
| Growth Signals | 10 | Hiring, new clients, expanding |

**Tiers drive everything downstream:**

| Tier | Score | Outreach strategy |
|------|-------|-------------------|
| 🥇 Tier 1 | 75-100 | Highly personalized → Direct Value Prop framework |
| 🥈 Tier 2 | 50-74 | Semi-personalized → Problem-Agitate-Solve framework |
| 🥉 Tier 3 | 25-49 | Light touch → Social Proof framework |
| ❌ DQ | < 25 | Do not contact |

Edit the rubric to match *your* product, and the whole pipeline adapts.

---

## ✍️ The Copy Frameworks

Three battle-tested frameworks in [`3-copy-frameworks.md`](3-copy-frameworks.md), each a full 4-email sequence (Day 1 / 3 / 7 / 12):

| Framework | Best for | Angle |
|-----------|----------|-------|
| **Direct Value Prop** | Tier 1 | Lead with the outcome and the time saved |
| **Problem-Agitate-Solve** | Tier 2 | Name the pain, twist it, then resolve it |
| **Social Proof** | Tier 2-3 | "Agencies like yours are already doing this" |

**Copy rules baked in (so it never reads like AI):**
- Short. Conversational. One clear CTA per email.
- Personalized to the company, not just `{{First Name}}`.
- Saleshandy merge tags for everything dynamic.

---

## 💬 Prompts You Can Steal

Talk to Claude in plain English. Examples:

```
"Build a lead list of US SaaS companies, 50-200 employees, in fintech."

"Score these companies against my ICP and only keep Tier 1."

"Find the decision-maker at each Tier 1 company and get their verified email."

"Write a personalized 4-email sequence for each contact using the Direct Value Prop framework."

"Load these prospects into my Saleshandy sequence but do not activate it."
```

You can also chain it: *"Run the whole pipeline for US video agencies 50+ employees, Tier 1 only, and load them into Saleshandy without sending."*

---

## 🔑 Getting Your API Keys

| Tool | Where | Header used |
|------|-------|-------------|
| [Apollo](https://get.apollo.io/manthan) | Settings → Integrations → API → create key | `X-Api-Key` |
| [Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan) | Settings → API | `x-api-key` |

Put both in `.env` (this file is gitignored and never committed):
```
APOLLO_API_KEY=your_apollo_key
SALESHANDY_API_KEY=your_saleshandy_key
```

---

## 📟 Command Reference

| Command | What it does |
|---------|--------------|
| `--companies --limit 5` | Step 1: search companies (test cap = 5) |
| `--locations "United States"` | filter companies by HQ location |
| `--min-employees 50` | size floor (50 / 100 / 200) |
| `--contacts --from companies-scored.csv --tier 1` | Step 2: find decision-makers for a tier |
| `saleshandy --list` | show your sequences + step IDs |
| `saleshandy --deploy --sequence <id> --step <id> --dry-run` | preview the payload, send nothing |
| `saleshandy --deploy --sequence <id> --step <id> --no-activate` | load prospects, never send |
| `saleshandy --deploy --sequence <id> --step <id>` | load **and** activate (live) |
| `saleshandy --remove --sequence <id>` | undo a load |

---

## 🛡️ Safety & Control

This kit is built so you never fire a campaign by accident:

- **`--no-activate`** loads prospects without ever sending.
- **`--dry-run`** prints the exact payload and makes zero API calls.
- Saleshandy **won't activate a sequence** with no connected sending inbox, a second safety net.
- Your **API keys live only in `.env`**, which is gitignored. They are never printed in logs, output, or chat.
- **Test mode caps every run at 5 leads** until you raise the limit.

---

## ❓ FAQ

<details>
<summary><b>Do I need to know how to code?</b></summary>
No. You talk to Claude in plain English. It runs the Python for you. The most "technical" thing you do is paste two API keys into a file.
</details>

<details>
<summary><b>Will this send emails automatically?</b></summary>
No, not unless you explicitly tell it to. The default loads prospects with <code>--no-activate</code>. You connect an inbox and activate when YOU are ready.
</details>

<details>
<summary><b>Can I use this for any product, not just video tools?</b></summary>
Yes. Edit <code>1-scoring-criteria.md</code> (your ICP) and <code>3-copy-frameworks.md</code> (your copy), and the whole pipeline retargets to your product.
</details>

<details>
<summary><b>Why Apollo for the list and Saleshandy for sending?</b></summary>
Apollo has the best price-to-coverage for company + people data with verified emails. Saleshandy handles sequences, inbox rotation, and analytics. They split the job cleanly: <a href="https://get.apollo.io/manthan">Apollo</a> builds, <a href="https://www.saleshandy.com/?p=v3&via=manthan">Saleshandy</a> sends.
</details>

<details>
<summary><b>What about deliverability?</b></summary>
Use real sending infrastructure. <a href="https://maildoso.com/?ref=manthan">Maildoso</a> for inboxes/domains, and <a href="https://smartlead.ai/?via=manthan">Smartlead</a> or <a href="https://www.saleshandy.com/?p=v3&via=manthan">Saleshandy</a> for warmup + rotation. Never blast from your main domain.
</details>

---

## 🧯 Troubleshooting

| Problem | Fix |
|---------|-----|
| `APOLLO_API_KEY missing` | You didn't fill `.env`. Copy `.env.example` → `.env` and paste your key. |
| People search returns 0 | Apollo over-filters strict titles, the kit gates on *seniority* instead. Make sure you're on the latest `apollo_client.py`. |
| Search returns no emails | Apollo masks emails in search, they're revealed on enrichment. The kit handles this automatically. |
| Saleshandy "no active email attached" | Connect a sending inbox to the sequence in the Saleshandy UI before activating. |
| Sequence won't import | Create the sequence (with at least one step) in the Saleshandy UI first, the API can't create it. |

---

## 🛠️ The Full Stack I Use

Everything I run for AI-powered outbound:

- 🎯 [**Apollo**](https://get.apollo.io/manthan) — lead database, enrichment, verified emails
- 📨 [**Saleshandy**](https://www.saleshandy.com/?p=v3&via=manthan) — cold email sequences + sending
- 🚀 [**Smartlead**](https://smartlead.ai/?via=manthan) — unlimited inboxes + deliverability
- 📥 [**Maildoso**](https://maildoso.com/?ref=manthan) — sending infrastructure + domains
- ⚙️ [**n8n**](https://n8n.partnerlinks.io/manthan) — workflow automation + autopilot
- 🎬 [**TiltIt**](https://tiltit.video) — turn screen recordings into cinematic 3D animated videos

---

## 🔗 Connect With Me

Built by **Manthan Patel** (@LeadGenMan)

- ▶️ [**Full setup guide (YouTube)**](https://youtu.be/_wfW3msqpYM)
- 🎓 [**AI Inner Circle community (Skool)**](https://www.skool.com/ai-inner-circle/about)
- 🔗 [LinkedIn](https://www.linkedin.com/in/leadgenmanthan/)
- 📸 [Instagram](https://www.instagram.com/leadgenman/)
- 🎥 [YouTube](https://www.youtube.com/@LeadGenMan)
- 🎵 [TikTok](https://www.tiktok.com/@leadgenmanthan)
- 🎬 [TiltIt](https://tiltit.video)

---

<div align="center">

### 🚀 Stop watching tutorials.

Open Claude, paste the brain file, drop in your keys, and run your first campaign today.

⭐ **If this saved you time, star the repo and [join the community](https://www.skool.com/ai-inner-circle/about).**

</div>
