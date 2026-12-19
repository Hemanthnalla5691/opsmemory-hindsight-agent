# OpsMemory — Self-Learning Vendor & Invoice Dispute Intelligence

**OpsMemory** is an autonomous AI agent built for Accounts Payable & Finance Operations teams using **Hindsight** (persistent learning memory), **Groq** (ultra-fast LLM inference with `openai/gpt-oss-120b` + `qwen/qwen3-32b` fallback), **FastAPI**, and a clean, minimal **Streamlit** interface.

---

## Problem Statement & Business ROI

Mid-market and enterprise Finance/AP teams lose **1.5%–3.0% of annual vendor spend** to subtle invoice overbilling:
- Disguised or renamed line-item surcharges (e.g., *Legacy Multi-Region Egress Surcharge* reappearing next month as *Cross-AZ Legacy Data Egress Fee*).
- Silent auto-renewal price uplifts despite written opt-outs.
- Uncontracted fuel adjustments and unapproved rush fees.
- Forgotten negotiation waivers, account manager escalation emails, and internal CFO approval thresholds.

**Stateless LLMs fail here** because every API call starts with amnesia: they flag generic variances with low confidence and draft vague emails (`billing@vendor.com`) without citing contract riders or company CC policies.

**OpsMemory solves this with Hindsight:** every human dispute resolution, fee waiver, and CFO rule is retained permanently and recalled automatically across future invoices—even when vendors rename the fee.

---

## How Hindsight Memory Is Used

OpsMemory puts **Hindsight Cloud** (`hindsight-client`) at the center of the agent loop across all three core primitives plus bank isolation:

1. **Isolated Memory Banks (`create_bank` / `POST /api/bank/new-demo`)**
   - Generates clean isolated demo banks (`opsmemory-demo-<id>`) so teams and hackathon judges can benchmark **Cold Start (Day 1)** against **Learned State (Day 30)** with zero stale state.
2. **Retain (`client.aretain(..., retain_async=False)` & `retain_batch`)**
   - Captures human dispute resolutions, fee waivers, escalation contacts, carrier codes, and CFO thresholds synchronously (`retain_async=False`) with structured `context`, `metadata` (`vendor`, `category`, `amount_saved`, `source`), and `tags` so new lessons are immediately recallable on the very next invoice.
3. **Recall (`client.arecall`)**
   - Before Groq evaluates any invoice, OpsMemory queries Hindsight in parallel for both **vendor-specific precedents** and **company-wide CFO policies**.
   - Exact recalled memories (`WORLD`, `EXPERIENCE`, `OBSERVATION`) are surfaced live in the **With Hindsight** panel and injected into the structured reasoning prompt.
4. **Reflect (`client.areflect`)**
   - Powers **Vendor Playbooks** (`POST /api/vendors/{vendor_name}/reflect`), synthesizing all stored facts for a vendor into an executive summary covering recurring billing traps, escalation contacts, contract leverage, and AP hold rules.
5. **Memory Vault (`client.alist_memories`)**
   - Powers the searchable, filterable **Memory Vault** (`GET /api/memories`) for full auditability.

---

## Architecture

```mermaid
flowchart LR
    INV[Incoming B2B Invoice + PO] --> DUAL[FastAPI Dual-Engine Analyzer]
    DUAL --> PATHA[Path A: Stateless Groq Baseline]
    DUAL --> RECALL[Hindsight Recall: Vendor + CFO Policies]
    RECALL --> PATHB[Path B: Groq OpsMemory Agent]
    PATHA --> ARENA[Side-by-Side Dispute Review]
    PATHB --> ARENA
    ARENA --> HUMAN[AP Analyst Feedback / Waiver]
    HUMAN -->|aretain retain_async=False| BANK[(Hindsight Cloud Memory Bank)]
    BANK --> RECALL
    BANK -->|areflect| PLAYBOOK[Vendor Playbook]
```

---

## Tech Stack

- **Memory Layer:** Hindsight Cloud (`hindsight-client`) — Retain, Recall, Reflect, List Memories, and isolated demo banks
- **LLM Inference:** Groq (`groq`) — `openai/gpt-oss-120b` primary with automatic `qwen/qwen3-32b` fallback
- **Backend API:** FastAPI + Pydantic v2 + Uvicorn
- **Frontend UI:** Streamlit (Light Mode FinTech Workbench) + HTTPX

---

## 60-Second Demo Walkthrough (Cold Start -> Teach Exception -> Day 30 Proof)

1. **Step 01 — Cold Start (Day 1):**
   Click **`Run Step 01 · Cold Start`** in the guided 3-step stepper. OpsMemory creates a fresh isolated Hindsight bank (`0` memories), selects **Apex Cloud Services `#INV-2026-0841`** (`+$420` *Legacy Multi-Region Egress Surcharge*), and runs a parallel Dual Audit. Both **Without Memory** and **With Hindsight** show low confidence (`~42%`) and generic drafts because neither has company context yet.
2. **Step 02 — Teach Exception:**
   Click **`Open Step 02 · Teach Exception`** to open the inline **Teach Exception** drawer pre-filled with Sarah Chen's waiver (`sarah.chen@apexcloud.io`, Enterprise Rider §4.2) and CFO Raj Patel's `>$300` rule (`CC: finance-approvals@acme.io`), then click **`Save to Hindsight`** to retain synchronously (`retain_async=False`).
3. **Step 03 — Day 30 Proof:**
   Click **`Run Step 03 · Day 30 Proof`**. OpsMemory audits next month's **Apex `#INV-2026-0912`**, where the fee was subtly renamed to **`Cross-AZ Legacy Data Egress Fee (+$385)`**.
   - **Without Memory** still has `0` memories, low confidence, and a generic `billing@apex.com` email.
   - **With Hindsight** recalls Sarah Chen's Rider §4.2 waiver + CFO rule, boosts confidence to **92–98%**, cites **Enterprise Rider §4.2**, addresses **`sarah.chen@apexcloud.io`**, and automatically CCs **`finance-approvals@acme.io`**.
4. **Bonus — Memory Vault & Vendor Playbooks:**
   Click **`Seed History`** in the top navigation bar (optional, loads all 6 B2B AP scenarios: Apex Cloud, SwiftFreight Logistics, NovaSec Cyber, PixelCraft Studio, and GlobalHost Infra), switch to the **`Memory Vault & Vendor Playbooks`** tab, filter memories by vendor/category, and run **`Generate Playbook (Reflect)`** for an executive vendor brief.

---

## Project Structure

```text
opsmemory/
├── .streamlit/
│   └── config.toml            # Light Mode FinTech theme configuration
├── backend/
│   ├── __init__.py
│   ├── main.py                # FastAPI endpoints (/api/analyze, /api/retain, /api/seed, /api/memories, /api/bank/*, /api/vendors/*/reflect)
│   ├── memory_service.py      # Hindsight Cloud SDK wrapper (Retain, Recall, Reflect, List, Bank Isolation)
│   ├── agent_service.py       # Parallel Dual-Engine Groq analyzer (openai/gpt-oss-120b + qwen/qwen3-32b fallback)
│   ├── seed_data.py           # 6 realistic B2B invoices & historical AP lessons
│   └── models.py              # Pydantic v2 schemas (5-pillar AP fields)
├── frontend/
│   ├── __init__.py
│   ├── app.py                 # Streamlit UI (Invoice Audit Workbench, Memory Vault & Vendor Playbooks, System Architecture)
│   ├── components.py          # Light Mode workbench HTML/CSS components
│   ├── api_client.py          # HTTPX FastAPI client
│   └── assets/
│       └── style.css          # FinTech Light Mode stylesheet
├── .env.example               # Environment template (placeholders only)
├── .gitignore
├── requirements.txt
├── start.ps1                  # Windows one-command launcher
├── start.sh                   # macOS/Linux one-command launcher
├── streamlit_app.py           # Streamlit Community Cloud standalone entrypoint
└── README.md
```

---

## Quick Setup & Run Instructions

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure Environment (`.env`)
```bash
cp .env.example .env
# Edit .env and set HINDSIGHT_API_KEY and GROQ_API_KEY
```

### 3. Launch Standalone (Streamlit Community Cloud / Single-Process)
```bash
streamlit run streamlit_app.py
```

### 4. Launch OpsMemory Dual-Process (One-Command)
- **Windows (PowerShell):**
  ```powershell
  .\start.ps1
  ```
- **macOS / Linux:**
  ```bash
  chmod +x start.sh
  ./start.sh
  ```

### 4. Manual Two-Terminal Launch (Optional)
- **Terminal 1 (FastAPI Backend on port 8000):**
  ```bash
  python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
  ```
- **Terminal 2 (Streamlit Frontend on port 8501):**
  ```bash
  python -m streamlit run frontend/app.py --server.port 8501
  ```
