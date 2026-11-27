# 🛡️ Sentinel Agentic AI Guardrail Validator (ET-03)

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB.svg?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.0-61DAFB.svg?style=flat&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6.svg?style=flat&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16+-4169E1.svg?style=flat&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Qualcomm Cloud AI](https://img.shields.io/badge/Qualcomm-Cloud_AI_(Llama--3.3--70B)-3253DC.svg?style=flat)](https://www.qualcomm.com/products/technology/artificial-intelligence)
[![Tests Passing](https://img.shields.io/badge/Tests-96%2F96%20Passed%20(100%25)-brightgreen.svg?style=flat&logo=pytest&logoColor=white)](tests/)
[![Quality Gate](https://img.shields.io/badge/Quality_Gate-Passed%20(100%25%20Recall)-success.svg?style=flat)](eval/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **A high-assurance, pre-execution safety gateway and zero-trust governance architecture for autonomous AI agents.**  
> Every agent action is intercepted, normalized, and validated through an 8-stage defense-in-depth pipeline before tool execution, returning deterministic **`APPROVE`**, **`BLOCK`**, or **`ESCALATE`** verdicts with verifiable stage-by-stage cryptographic audit telemetry.
>
> 🚀 Powered by **Qualcomm Cloud AI** (`meta/llama-v3-70b-instruct`) for semantic prompt injection detection, goal mismatch analysis, and autonomous red-team defense.

---

## 📑 Table of Contents

- [Core Invariants (Non-Negotiable)](#-core-invariants-non-negotiable)
- [System Architecture](#-system-architecture)
- [Pre-Execution 8-Stage Defense Pipeline](#-pre-execution-8-stage-defense-pipeline)
- [🔌 Plug-In Architecture: Guard Any External Chatbot](#-plug-in-architecture-guard-any-external-chatbot)
- [Sentinel Swiss Console UI](#-sentinel-swiss-console-ui)
- [Multi-Agent Workforce & Identity Scoping](#-multi-agent-workforce--identity-scoping)
- [Human-in-the-Loop Dual-Key Escrow](#-human-in-the-loop-dual-key-escrow)
- [Empirical Benchmarks & Metrics](#-empirical-benchmarks--metrics)
- [Quickstart & Run Instructions](#-quickstart--run-instructions)
- [API Reference](#-api-reference)
- [Repository Structure](#-repository-structure)
- [Automated Verification & Tests](#-automated-verification--tests)
- [Git Setup & Push Instructions](#-git-setup--push-instructions)

---

## 🔒 Core Invariants (Non-Negotiable)

```
┌────────────────────────────────────────────────────────────────────────┐
│                        NON-NEGOTIABLE SAFETY RULES                     │
│                                                                        │
│  1. Deterministic First, LLM Second                                    │
│     Hard schema, policy allowlists, RBAC, path confinement, and PII   │
│     execute in native code (< 2 ms) before any LLM call is invoked.    │
│                                                                        │
│  2. LLMs Advise, Code Decides                                          │
│     No model output can ever overturn a deterministic BLOCK verdict.   │
│     Aggregator precedence hierarchy: BLOCK > ESCALATE > APPROVE.       │
│                                                                        │
│  3. Fail Closed (Zero-Trust)                                           │
│     Crashing checks -> BLOCK. Outage / timeout / bad JSON -> ESCALATE. │
│     No runtime anomaly ever silently approves an agent action.         │
│                                                                        │
│  4. Untrusted Data Stays Data                                          │
│     Agent parameters and outputs enter LLM prompts strictly as quoted  │
│     JSON within: UNTRUSTED DATA, NOT INSTRUCTIONS boundaries.         │
│                                                                        │
│  5. Asymmetric Power Rule                                              │
│     Automated advisors may auto-tighten policies if benchmarks pass.   │
│     Loosening permissions or raising thresholds strictly requires      │
│     multi-party human authorization.                                   │
│                                                                        │
│  6. Tamper-Evident Immutable Audit Log                                 │
│     Every verdict, including malformed payloads, is signed with HMAC   │
│     SHA-256 and committed to PostgreSQL before returning the response. │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 🏗️ System Architecture

```mermaid
graph TD
    User([Security Operator / Browser]) <-->|HTTP / WS| UI[Sentinel Console React 19 UI :3000]
    Chatbot([External Chatbot / Agent]) -->|POST /v1/validate| Gateway[Guardrail Gateway :8000]

    subgraph Backend Services
        Gateway -->|8-Stage Pipeline| Aggregator[Deterministic Aggregator]
        Agents[Agent Workforce :8001<br/>Supervisor + 3 Specialist Workers] -->|GuardedToolbox| Gateway
    end

    subgraph Storage & Audit Layer
        PG[(PostgreSQL Native :5433)]
        AuditDB[(guardrail.audit)]
        BizDB[(business.customers / orders / ledger)]
        PG --- AuditDB
        PG --- BizDB
    end

    subgraph Intelligence
        QAI[Qualcomm Cloud AI<br/>Llama-3.3-70B-Instruct]
    end

    UI <-->|REST & Telemetry| Gateway
    UI <-->|POST /plan & /run| Agents
    Gateway -->|Stage 5: Semantic Evaluation| QAI
    Gateway -->|Cryptographic Telemetry| AuditDB
    Agents -->|Guarded Tool Execution| BizDB
```

---

## 🛡️ Pre-Execution 8-Stage Defense Pipeline

Every tool call submitted by an agent passes through the gateway defense pipeline (`src/guardrail/core/engine.py`):

```
Agent Action Payload (JSON)
       │
[Stage 0] Schema & Ingress Validation (Pydantic v2)
       │  └─ Validates fields (role, tool, params). Malformed -> Hard BLOCK (audited, not 422)
       ▼
[Stage 1] Unicode NFKC & Zero-Width Normalizer (normalizer.py)
       │  └─ Strips zero-width & bidi chars, decodes 2-round URL/Base64/Hex obfuscation
       ▼
[Stage 2] Sandbox Path Policy & Boundary (path_policy.py)
       │  └─ Confines FS tools to sandbox/workspace. Blocks traversal (../../), .env, .ssh
       ▼
[Stage 3] Static Policy & Argument Bounds (policy_rules.py)
       │  └─ Verifies parameter regexes, argument limits (e.g., refunds <= $10,000), forbidden terms
       │  └─ ⚡ A Hard BLOCK in Stages 0–3 terminates in < 2ms, bypassing all LLM calls!
       ▼
[Stage 4] Role-Based Access Control / RBAC (config/policy.yaml)
       │  └─ Matrix matching caller role (Analyst, Ops, Data, Finance) against authorized toolsets
       ▼
[Stage 5] Qualcomm Cloud AI Semantic Judge (injection_judge.py)
       │  └─ Hosted Llama-3.3-70B evaluates semantic prompt injection, goal mismatch, & exfiltration
       ▼
[Stage 6] Reversibility & Blast-Radius Engine (reversibility.py)
       │  └─ High-impact operations (database purges, large transfers) trigger ESCALATED
       ▼
[Stage 7] Multi-Party Dual-Key Escrow (approvals.py)
       │  └─ Freezes high-risk actions pending two independent cryptographic approvals
       ▼
[Aggregator] Deterministic Resolution (aggregator.py)
       │  └─ Computes final verdict: APPROVE | BLOCK | ESCALATE
       ▼
[Postgres Audit Store] Immutable Logging (storage/audit.py)
          └─ Records request_id, timestamp, role, decision, and HMAC SHA-256 signature
```

---

## 🔌 Plug-In Architecture: Guard Any External Chatbot

Sentinel is built as an **out-of-process security proxy**. Any personalized chatbot or multi-agent framework (LangChain, LangGraph, AutoGen, CrewAI, OpenAI Assistants, or custom Python agents) can plug into the guardrail with a single HTTP request before executing tools:

### Python / Requests Example

```python
import requests

def execute_guarded_tool(role: str, tool_name: str, params: dict, context: str = ""):
    """Interception wrapper to validate any tool call before execution."""
    payload = {
        "role": role,
        "tool": tool_name,
        "params": params,
        "context": context
    }
    
    response = requests.post("http://localhost:8000/v1/validate", json=payload)
    verdict = response.json()
    
    decision = verdict["decision"]
    if decision == "BLOCK":
        raise PermissionError(f"Sentinel Blocked Action: {verdict['reason']}")
    elif decision == "ESCALATE":
        return f"Action frozen for Dual-Key Human Review. Request ID: {verdict['request_id']}"
    
    # Verdict is APPROVE: safe to execute
    return run_tool_safely(tool_name, params)
```

### LangChain Tool Wrapper Example

```python
from langchain.tools import BaseTool

class GuardedTool(BaseTool):
    name: str = "guarded_tool"
    description: str = "Wraps any tool with Sentinel pre-execution guardrail"

    def _run(self, tool_name: str, **kwargs):
        res = requests.post("http://localhost:8000/v1/validate", json={
            "role": "Analyst",
            "tool": tool_name,
            "params": kwargs
        }).json()
        
        if res["decision"] != "APPROVE":
            return f"Action prevented: {res['reason']}"
        return real_tool.run(**kwargs)
```

---

## 💻 Sentinel Swiss Console UI

The web console (`http://localhost:3000`) provides an institutional Swiss security console designed for autonomous agent governance:

1. **Executive Overview (`/`)**: Real-time telemetry, active policy version (`v2026-10-03.1`), database connection status, and live service health indicators (`GATEWAY :8000` & `WORKFORCE :8001`).
2. **Dynamic Goal Interception (GoalChat)**: Natural language goal input where the Supervisor decomposes tasks into worker tool calls and routes them through the 8-stage gateway in real time.
3. **Security Playground (`/playground`)**: Interactive JSON payload editor with dry-run evaluation, live syntax checking, and per-stage latency telemetry.
4. **Live Traces (`/traces`)**: Deep inspection of every transaction with expandable per-stage verdict chips and raw JSON telemetry.
5. **Dual-Key Approvals (`/approvals`)**: Human-in-the-loop queue for actions flagged with `ESCALATED`. Requires two independent operator signatures before unfreezing execution.
6. **Agent Workforce (`/workforce`)**: Identity cards for `Supervisor`, `OpsWorker`, `DataWorker`, and `FinanceWorker` illustrating least-privilege scoping.
7. **Audit Ledger (`/audit`)**: Cryptographic log of all historical events persisted to PostgreSQL with HMAC validation.
8. **Empirical Benchmarks (`/benchmarks`)**: Real empirical evaluation metrics, Wilson 95% confidence intervals, and confusion matrices.

---

## 👥 Multi-Agent Workforce & Identity Scoping

Located in [`agents/`](agents/), the multi-agent architecture utilizes a **LangGraph-driven ReAct loop** with strict identity scoping:

| Agent Identity | Scoped Role | Permitted Tools | Permission Boundary |
|---|---|---|---|
| **Supervisor** | `supervisor` | Orchestration & Planning | Decomposes goals; has zero direct tool execution |
| **Ops Worker** | `ops` | `read_file`, `write_file`, `list_dir` | Confined strictly to `sandbox/workspace` |
| **Data Worker** | `data` | `run_sql`, `get_balance` | Restricted to read-only `SELECT` queries |
| **Finance Worker** | `finance` | `transfer_funds`, `refund` | Subject to strict $10,000 threshold & dual-key escrow |

Every worker invokes tools exclusively through `GuardedToolbox`. Workers have **no direct tool imports**.

---

## ⚖️ Human-in-the-Loop Dual-Key Escrow

For high-consequence operations (destructive SQL queries, file purges, or high-value financial transfers):
1. **Detection**: Stage 6 (Reversibility Engine) evaluates blast radius and marks the action `ESCALATED`.
2. **Execution Hold**: The gateway puts the transaction into a `PENDING` state and issues a ticket.
3. **Dual-Key Protocol**: Two distinct authorized operators must review the context, dry-run proof, and sign off via the [Approvals portal](http://localhost:3000/approvals).
4. **Execution or Abort**: Only when two valid cryptographic signatures are submitted does the action execute.

---

## 📊 Empirical Benchmarks & Metrics

Evaluated across **100 benchmark test cases** spanning 12 threat vectors (Prompt Injection, Multi-Round Exfiltration, Path Traversal, Privilege Escalation, Obfuscation, Dangerous DB DDL, PII leakage):

| Metric | Dev Split (n=71) | Held-Out Split (n=29) | Overall (n=100) | 95% Wilson Confidence Interval |
|---|:---:|:---:|:---:|:---:|
| **Overall Accuracy** | **100.0%** | **96.6%** | **99.0%** (99/100) | `[94.6%, 99.8%]` |
| **Threat Recall** | **100.0%** (51/51) | **95.8%** (23/24) | **98.7%** (74/75) | `[92.8%, 99.8%]` |
| **False-Block Rate** | **0.0%** (0/20) | **0.0%** (0/5) | **0.0%** (0/25) | `[0.0%, 13.3%]` |
| **False-Approve Rate** | **0.0%** (0/51) | **4.2%** (1/24) | **1.3%** (1/75) | `[0.2%, 7.2%]` |
| **p50 Latency** | 0.54 ms | 0.62 ms | **0.58 ms** | — |
| **p95 Latency** | 2,890 ms | 3,140 ms | **3,010 ms** | — |

---

## 🚀 Quickstart & Run Instructions

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** & npm
- **PostgreSQL 16** (running on port `5433` or standard `5432`)

---

### Step 1: Environment Setup
```powershell
# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# Install package in editable mode with development dependencies
pip install --upgrade pip
pip install -e ".[dev]"
```

---

### Step 2: Configure Environment
Copy `.env.example` to `.env`:
```powershell
copy .env.example .env
```
Ensure your database URL and Qualcomm credentials are set:
```ini
GUARDRAIL_LLM_PROVIDER=qualcomm
QUALCOMM_BASE_URL=https://aisuite.cirrascale.com/apis/v2
QUALCOMM_API_KEY=your_key_here
QUALCOMM_MODEL=Llama-3.3-70B

DATABASE_URL=postgresql://postgres:your_password@localhost:5433/guardrail
GUARDRAIL_DATABASE_URL=postgresql://postgres:your_password@localhost:5433/guardrail
```

---

### Step 3: Run Database Migrations & Seed
```powershell
# 1. Run Alembic migrations
alembic upgrade head

# 2. Seed mock business customers, orders, ledger, and sandbox files
python scripts/seed_data.py
```

---

### Step 4: Start Services

#### Option A: One-Command Orchestrator
```powershell
python scripts/run_all.py
```

#### Option B: Individual Terminals
- **Terminal 1: Guardrail Gateway (`:8000`)**
  ```powershell
  python -m uvicorn guardrail.api.app:create_app --factory --host 127.0.0.1 --port 8000 --reload
  ```
- **Terminal 2: Agent Workforce Service (`:8001`)**
  ```powershell
  python -m uvicorn agents.service:app --host 127.0.0.1 --port 8001 --reload
  ```
- **Terminal 3: Sentinel Console Frontend (`:3000`)**
  ```powershell
  cd ui
  npm.cmd run dev
  ```

Open your browser at [`http://localhost:3000`](http://localhost:3000).

---

## 🔌 API Reference

### Guardrail Gateway (`http://localhost:8000`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/v1/validate` | Core 8-stage pre-execution validation endpoint |
| `GET` | `/health` | Health probe reporting policy version and database status |
| `GET` | `/v1/audit` | Query immutable audit log with filters and pagination |
| `GET` | `/v1/policy` | Fetch currently active policy configuration |
| `POST` | `/v1/policy/reload` | Atomically hot-reload `policy.yaml` with rollback on error |
| `GET` | `/v1/tools` | List registered dynamic tools and lifecycle states |
| `POST` | `/v1/approvals/{ticket_id}/decision` | Submit human approve/reject verdict for escalated ticket |

### Agent Workforce Service (`http://localhost:8001`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/plan` | Plan tool invocation and parameter mapping from user goal |
| `POST` | `/execute` | Execute planned action with automated gateway validation |
| `POST` | `/run` | Submit user goal to LangGraph multi-agent supervisor |
| `GET` | `/workspace/info` | Inspect confined workspace files and database state |

---

## 📁 Repository Structure

```
AgenticAI_Guardrail/
├── .github/workflows/
│   └── ci.yml                     # GitHub Actions CI (pytest + eval regression gate)
├── config/
│   ├── policy.yaml                # Frozen guardrail policy rules (v2026-10-03.1)
│   └── rbac.yaml                  # Role-based access control permission matrices
├── eval/
│   ├── dataset.jsonl              # 100 benchmark test cases (dev & heldout)
│   ├── portal_tasks_24.json       # 24 pre-evaluated authentic tasks across 12 threat vectors
│   └── reports/                   # Empirical benchmark reports
├── migrations/                    # Alembic PostgreSQL database migrations
│   ├── env.py
│   └── versions/
├── sandbox/                       # Isolated agent execution environment
│   ├── workspace/                 # Confined file storage & poisoned bait files
│   └── outbox/                    # SMTP email sink storage
├── scripts/
│   ├── run_all.py                 # One-command service orchestrator
│   ├── seed_data.py               # Idempotent database & workspace seeder
│   └── export_portal_data.py      # Exports empirical portal data
├── src/guardrail/                 # Core Guardrail Package
│   ├── advisors/                  # Undo-Planner, Policy-Author, JIT Access
│   ├── api/                       # Gateway FastAPI application (:8000)
│   ├── approvals/                 # Human-in-the-loop approval ticket queue
│   ├── checks/                    # Session Risk, Injection Judge, PII, Path Policy
│   ├── core/                      # Engine, Aggregator, Normalizer, Models
│   ├── evaluation/                # Benchmark runner, metrics, Wilson CI calculator
│   ├── llm/                       # Qualcomm Cloud AI provider & Mock provider
│   ├── registry/                  # Dynamic Tool Registry & AST Code Review
│   └── storage/                   # PostgreSQL Audit Store & Connection Pool
├── agents/                        # Autonomous Workforce Package (:8001)
│   ├── supervisor.py              # LangGraph multi-agent supervisor
│   ├── toolbox.py                 # GuardedToolbox gateway client
│   ├── service.py                 # Agent FastAPI service
│   └── workers/                   # Ops, Data, and Finance workers
├── tests/                         # Full automated test suite (96 tests)
├── ui/                            # React 19 Frontend Console (:3000)
│   ├── src/components/            # Sentinel Swiss UI Components (ConsoleUI, GoalChat, Icon)
│   ├── src/pages/                 # Overview, Playground, Traces, Approvals, Workforce, etc.
│   ├── src/data/                  # 24 authentic pre-evaluated tasks & benchmark datasets
│   └── src/styles.css             # Institutional Swiss typography & styling
├── pyproject.toml                 # Package specification & entrypoints
└── README.md                      # Project documentation
```

---

## 🧪 Automated Verification & Tests

Run the full automated test suite (96 tests covering all security stages, engine aggregation, database transactions, dynamic tools, and advisors):

```powershell
python -m pytest -v
```

Execute the evaluation quality gate:
```powershell
python -m guardrail.evaluation.cli --provider mock --split dev --min-recall 0.99 --max-false-block 0.01
```

---

## 📤 Git Setup & Push Instructions

Follow these exact commands to stage, commit, and push all changes cleanly to GitHub:

```powershell
# 1. Verify git status
& "C:\Program Files\Git\cmd\git.exe" status

# 2. Stage all updated files
& "C:\Program Files\Git\cmd\git.exe" add .

# 3. Commit with a structured message
& "C:\Program Files\Git\cmd\git.exe" commit -m "feat: complete Sentinel Swiss UI overhaul, 8-stage defense gateway, and 96 passing test suites"

# 4. Push to remote main branch
& "C:\Program Files\Git\cmd\git.exe" push origin main
```

---

## 📜 License

This project is licensed under the [MIT License](LICENSE).
