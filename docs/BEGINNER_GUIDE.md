# ATLAS Beginner Guide

**Tagline**: *Know the consequences before you change the cloud.*

---

## 1. What is ATLAS and Why Does It Exist?

When engineers update cloud infrastructure (servers, firewalls, load balancers, or databases), one small change can accidentally:
- Knock another service offline (**Blast Radius** / **Single Point of Failure**)
- Expose private data to the public internet (**Security Posture**)
- Delete database storage or lose failover protection (**Data Durability**)
- Double your monthly cloud bill (**Cloud Cost Intelligence**)

**ATLAS checks Terraform plans *before* deployment** so your team catches these consequences early, generates a cryptographic **Cloud Consequence Passport**, and enforces human approvals before changes go live.

---

## 2. What Each of the 12 ATLAS Modules Does

| Module | Simple Explanation | Where to Open |
|---|---|---|
| **01 · Infrastructure Discovery** | Reads `terraform show -json` plan files, masks secrets (`(sensitive)`), and lists created/updated/deleted resources. | `/changes` |
| **02 · Dependency Graph** | Draws a map showing which resources depend on which, flags Single Points of Failure, and traces Blast Radius. | `/changes/:id`, `/infrastructure` |
| **03 · Consequence Engine** | Scores risk across Availability, Durability, Security, Cost, Dependencies, and Resilience with plain-English explanations. | `/changes/:id` |
| **04 · Counterfactual Simulator** | Compares "what-if" alternatives (e.g., Single-AZ vs Multi-AZ or larger EC2 counts) using transparent math. | `/simulator` |
| **05 · Chaos Laboratory** | Tests failure scenarios in **Mode A (Deterministic Simulation)** or **Mode B (Disposable Local Docker Sandbox)**—never live AWS. | `/chaos` |
| **06 · Recovery Proof Engine** | Measures **MTTD** (detection speed), **MTTR** (recovery speed), availability %, and checks **RTO/RPO** pass/fail goals. | `/chaos` |
| **07 · Resilience Debt Ledger** | Tracks architectural weaknesses across `Open -> In Progress -> Resolved / Accepted Risk` with audit history. | `/resilience` |
| **08 · Cloud Cost Intelligence** | Estimates before/after monthly and hourly costs per resource/region using a static US-East-1 reference catalog (`2024-11-15`). | `/cost` |
| **09 · Security Intelligence** | Detects common misconfigurations (`0.0.0.0/0` SSH/DB ports, wildcard IAM `*`, unencrypted/public S3 or RDS). | `/security` |
| **10 · Infrastructure Memory** | Stores historical plans, snapshots, change-to-change comparisons, and user audit trails in the database. | `/infrastructure` |
| **11 · Consequence Passport** | Bundles assessment proof into canonical JSON sealed with **SHA-256** + server-side **HMAC-SHA256**, exportable as JSON or PDF. | `/passports` |
| **12 · Deployment Governance** | Enforces human role-based sign-off (`1` approval for low/medium risk, `2` distinct reviewers for High/Critical). Never executes `terraform apply`. | `/governance` |

---

## 3. Starting and Stopping ATLAS on Windows

### First-Time Setup
1. Install **Python 3.11+**, **Node.js 18+**, and **pnpm**.
2. Open PowerShell in `d:\ATLAS` and run:
   ```powershell
   .\scripts\setup_windows.ps1
   ```
   This sets up `.venv`, installs packages, creates `.env` from `.env.example` (if missing), runs Alembic database migrations, and seeds beginner demo data.

### Starting the Application
Double-click **`start_atlas.bat`** in `d:\ATLAS`, or run in PowerShell:
```powershell
.\start_atlas.ps1
```
- **Frontend UI**: Open **http://localhost:3000/welcome**
- **Backend API & Docs**: `http://127.0.0.1:8080/api/docs`

### Stopping the Application
Run in PowerShell:
```powershell
.\stop_atlas.ps1
```

### Logging In Safely
- Default local demo administrator account: **`admin@atlas.local`** / **`Admin12345!`**
- Always change `SECRET_KEY`, `JWT_SECRET_KEY`, `PASSPORT_SIGNING_KEY`, and default passwords before running outside a local workstation.

---

## 4. Walkthrough: Completing the 9-Step Guided Demo

No AWS account or Terraform CLI is required. Every module page also includes a top **Quick Guide (What it does · Why it matters · How to use it)** card and a data-basis label (`LIVE DATABASE RECORDS`, `STATIC CATALOG ESTIMATE`, `SIMULATED MODEL ESTIMATE`, etc.).

1. Open **http://localhost:3000/welcome** and click **Start Guided Demo**.
2. **Step 1 (Understand ATLAS)** — Read what happens when a cloud change breaks dependencies.
3. **Step 2 (Try Sample Plan)** — Pick **Scenario B (Dangerous Primary Database Replacement)** or any scenario A–E and click **Analyze Selected Scenario & Continue**.
4. **Step 3 (Analyse Infrastructure)** — Inspect parsed resources, change actions (`create`, `delete`, `replace`, `no-op`), and masked secrets.
5. **Step 4 (Explore Dependency Graph)** — Click nodes to inspect upstream/downstream dependencies and distinguish explicit Terraform refs from labeled inferred edges.
6. **Step 5 (Understand Risk & Security)** — Expand findings to read **Evidence**, **Why it matters**, and **Cost Impact** assumptions.
7. **Step 6 (Compare Scenarios)** — Run a counterfactual Multi-AZ comparison (`Baseline vs Alternative`) to inspect cost/resilience trade-offs.
8. **Step 7 (Run a Safe Resilience Test)** — Run a clearly labeled **Mode A Simulated** chaos failover test and check MTTD / MTTR / RTO status.
9. **Step 8 (Generate Passport)** — Generate the **Cloud Consequence Passport**, open **Passports**, click **Download PDF**, and click **Test Tamper Detection** to see how altering a signed report makes verification fail.
10. **Step 9 (Review Governance)** — Open **Deployment Governance** to review approval rules (`1` approval for Low/Medium risk, `2` distinct reviewers for High/Critical).

---

## 5. Interpreting Key Metrics

- **Risk Score (`0–100+`)**: `CRITICAL` (`>= 60`), `HIGH` (`30–59`), `MEDIUM` (`15–29`), `LOW` (`5–14`), `INFO` (`< 5`).
- **SPOF (Single Point of Failure)**: Resource whose failure disconnects dependent resources without redundancy.
- **Blast Radius**: Number of directly and transitively dependent resources affected if a resource fails or is replaced.
- **Cost Estimates**: Calculated as `hourly_rate × 730` hours/month using on-demand assumptions and a regional multiplier (`US-East-1 = 1.00x`). Resources without configured pricing rates are explicitly labeled `"Rate not configured"` rather than priced at `$0`.

---

## 6. Common Troubleshooting

| Symptom | Fix |
|---|---|
| Frontend shows `"Network Error"` or `"Backend unreachable"` | Ensure `uvicorn` is running on port `8080` (`.\start_atlas.ps1`). Check `frontend/vite.config.ts` proxies `/api` to `http://127.0.0.1:8080`. |
| `"Invalid credentials"` on login | Re-run seeded demo initialization (`$env:PYTHONPATH="backend"; .venv\Scripts\python.exe scripts\seed_demo_data.py`). |
| `"No infrastructure snapshots"` | Ensure migrations ran cleanly: `cd backend; ..\.venv\Scripts\python.exe -m alembic upgrade head`. |
| **Mode B Docker Sandbox** says `"Docker daemon unavailable"` | Docker Desktop is stopped or inaccessible. Use **Mode A: Simulation** (full recovery modeling without Docker). |

