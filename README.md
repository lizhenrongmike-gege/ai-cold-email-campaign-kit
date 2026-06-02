# 🚀 AI Cold Email Campaign Kit — Apollo + Saleshandy + Claude

**By Manthan Patel (@LeadGenMan)**

🔗 [LinkedIn](https://www.linkedin.com/in/leadgenmanthan/) • 📸 [Instagram](https://www.instagram.com/leadgenman/) • 🎥 [YouTube](https://www.youtube.com/@LeadGenMan) • 🎵 [TikTok](https://www.tiktok.com/@leadgenmanthan) • 🎬 [TiltIt](https://tiltit.video)

---

### 🛠️ Tools You'll Need

🎯 **[Apollo](https://get.apollo.io/manthan)** (lead list) • 📨 **[Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan)** (send) • 🚀 **[Smartlead](https://smartlead.ai/?via=manthan)** (inboxes) • 📥 **[Maildoso](https://maildoso.com/?ref=manthan)** (infra) • ⚙️ **[n8n](https://n8n.partnerlinks.io/manthan)** (automation)

---

This is the exact system I use to build an entire cold outbound campaign by just talking to Claude. It finds companies, scores them against your ICP, finds the decision-makers with verified emails, writes personalized sequences, and loads them into your sending tool. No spreadsheets, no copy-paste, no guesswork.

> 💡 **What you're getting:** the folder, the brain file (`CLAUDE.md`), the scoring rubric, the copy frameworks, the Apollo + Saleshandy API docs, and working Python clients. Drop in your two API keys and run it.

### How it works
Claude reads `CLAUDE.md`, which routes it to the right strategy doc before every step, then runs the Python client. You stay in control. Nothing sends until you say so.

```
[1] SCORE    → Apollo company search → scoring rubric → outputs/companies-scored.csv
[2] CONTACTS → Apollo people search + verified emails → outputs/contacts.csv
[3] COPY     → copy frameworks → outputs/email-sequences.md
[4] DEPLOY   → load into Saleshandy (no auto-send)
```

---

## 🔧 Tools You'll Need

These are the exact tools I run for AI-powered outbound. Sign up through the links below to get started.

| Tool | What It Does |
|------|-------------|
| [Apollo](https://get.apollo.io/manthan) | Lead database + enrichment. Find companies and decision-makers, reveal verified emails. **This builds your list.** |
| [Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan) | Cold email platform. Sequences, sending, analytics. **This sends your campaign.** |
| [Smartlead](https://smartlead.ai/?via=manthan) | Alternative cold email platform. Unlimited inboxes, strong deliverability and warmup. |
| [Maildoso](https://maildoso.com/?ref=manthan) | Email infrastructure. Spin up sending domains and inboxes with proper deliverability. |
| [n8n](https://n8n.partnerlinks.io/manthan) | Workflow automation. Connect the pipeline to run campaigns on autopilot, schedule runs, sync to your CRM. |

---

## 📁 The Folder Structure

```
ai-cold-email-campaign/
├── CLAUDE.md                ← The Brain (tells Claude what to do)
├── 1-scoring-criteria.md    ← ICP Scoring Rubric
├── 2-apollo-api-docs.md     ← Apollo API reference (lead list)
├── 3-copy-frameworks.md     ← Email Copy Rules
├── 4-saleshandy-api-docs.md ← Saleshandy API reference (deploy)
├── .env                     ← Your API keys (gitignored, never committed)
├── lib/
│   ├── apollo_client.py     ← Apollo: companies + decision-makers + emails
│   └── saleshandy_client.py ← Saleshandy: import prospects + activate
├── outputs/                 ← CSVs + sequences land here
└── requirements.txt         ← Python dependencies
```

---

## ⚡ Quick Start

```bash
# 1. install deps
pip install -r requirements.txt

# 2. add your keys
cp .env.example .env        # then paste your APOLLO_API_KEY and SALESHANDY_API_KEY

# 3. open the folder in Claude and run the pipeline
```

---

## 🧠 The Pipeline

The full flow, from an empty folder to a loaded campaign:

```
Your ICP (plain English: "US video agencies, 50+ employees")
         |
         ▼
[1] SCORE          → Apollo company search → 1-scoring-criteria.md → companies-scored.csv
         |
         ▼
[2] FIND CONTACTS  → Apollo people search at Tier 1 companies → reveal verified emails → contacts.csv
         |
         ▼
[3] WRITE COPY     → reads 3-copy-frameworks.md → personalized sequences → email-sequences.md
         |
         ▼
[4] DEPLOY         → imports prospects into Saleshandy sequence → loaded (no auto-send) 🚀
```

### [1] SCORE — Build & tier the company list
Apollo company search filtered to your ICP. Claude enriches each company and scores it 0-100 with `1-scoring-criteria.md`.

```bash
python lib/apollo_client.py --companies --limit 5 --locations "United States" --min-employees 50
```

### [2] CONTACTS — Decision-makers + verified emails
For each Tier 1 company, Apollo finds the decision-maker and reveals the verified email.

```bash
python lib/apollo_client.py --contacts --from companies-scored.csv --tier 1 --limit 5
```

### [3] COPY — Personalized sequences
Claude reads `3-copy-frameworks.md` and writes a 4-step sequence per contact. Tier picks the framework: Tier 1 → Direct Value Prop, Tier 2 → Problem-Agitate-Solve, Tier 3 → Social Proof.

### [4] DEPLOY — Load into Saleshandy
Import prospects into a pre-created sequence. Use `--no-activate` to load without sending.

```bash
python lib/saleshandy_client.py --list
python lib/saleshandy_client.py --deploy --sequence <SEQ_ID> --step <STEP_ID> --no-activate
```

> ⚠️ Create your sequence in the Saleshandy UI first (the API imports into it, it can't create it). Drop `--no-activate` and connect a sending inbox to go live.

---

## 🔑 Getting Your API Keys

- **Apollo:** [Apollo](https://get.apollo.io/manthan) → Settings → Integrations → API → create key. Header used: `X-Api-Key`.
- **Saleshandy:** [Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan) → Settings → API. Header used: `x-api-key`.

Put both in `.env`:
```
APOLLO_API_KEY=your_apollo_key
SALESHANDY_API_KEY=your_saleshandy_key
```

---

## 🛠️ The Full Stack I Use

Everything I run for AI-powered outbound:

- 🎯 **[Apollo](https://get.apollo.io/manthan)** — lead database, enrichment, verified emails
- 📨 **[Saleshandy](https://www.saleshandy.com/?p=v3&via=manthan)** — cold email sequences + sending
- 🚀 **[Smartlead](https://smartlead.ai/?via=manthan)** — unlimited inboxes + deliverability
- 📥 **[Maildoso](https://maildoso.com/?ref=manthan)** — sending infrastructure + domains
- ⚙️ **[n8n](https://n8n.partnerlinks.io/manthan)** — workflow automation + autopilot
- 🎬 **[TiltIt](https://tiltit.video)** — turn screen recordings into cinematic 3D animated videos

---

## 🔗 Connect With Me

Built by **Manthan Patel** (@LeadGenMan)

- 🔗 [LinkedIn](https://www.linkedin.com/in/leadgenmanthan/)
- 📸 [Instagram](https://www.instagram.com/leadgenman/)
- 🎥 [YouTube](https://www.youtube.com/@LeadGenMan)
- 🎵 [TikTok](https://www.tiktok.com/@leadgenmanthan)
- 🎬 [TiltIt](https://tiltit.video)

---

> 🚀 Stop watching tutorials. Open Claude, paste the brain file, drop in your keys, and run your first campaign today.
