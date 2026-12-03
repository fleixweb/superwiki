<div align="center">

<h1>SuperWiki</h1>

<p><strong>The Dedicated Product Knowledge Base & Multimodal RAG Foundation for Foreign Trade</strong></p>

<p>
  <a href="https://github.com/fleixweb/superwiki/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/fleixweb/superwiki/ci.yml?branch=master&label=Core%20CI&style=flat-square" alt="Core CI" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-PolyForm%20Noncommercial%201.0.0-blue?style=flat-square" alt="License" />
  </a>
  <img src="https://img.shields.io/badge/Desktop-Windows%20%7C%20macOS-0f172a?style=flat-square" alt="Desktop Platforms" />
  <img src="https://img.shields.io/badge/AI%20Protocol-MCP%20Ready-16a34a?style=flat-square" alt="MCP Ready" />
</p>

<p>
  <a href="README.md">简体中文</a> · <strong>English</strong>
</p>

<p>
  <a href="#why-superwiki">Why SuperWiki</a> ·
  <a href="#how-it-works">How It Works</a> ·
  <a href="#what-ai-gets-directly">What AI Gets</a> ·
  <a href="#editions--commercial-licensing">Licensing</a> ·
  <a href="#author--contact">Contact</a>
</p>

</div>

---

> [!NOTE]
> Whether you are a manufacturer, an integrated factory-and-trading business, a trading company, or an independent export SOHO, you already have years of PDF catalogs, Excel spec sheets, product photos, and product web pages. **SuperWiki turns human-oriented files into a structured, human-verified multimodal product knowledge base that AI can reliably understand and call.**

---

## Why SuperWiki?

You already know your products inside out — the bottleneck appears when you ask AI to help with outreach, buyer replies, or website support:

| Daily Export Scenario | Generic AI / Literal Document Search | Powered by SuperWiki |
| --- | --- | --- |
| **Cold Emails & Buyer Replies** | Repeats *"high quality, competitive price, fast delivery"* templates; guesses specs or leaves blanks you have to fix manually | AI reads your verified models, specs, certifications, lead times, and use cases to draft **specific, credible outreach & replies** |
| **AI Model Lookup & Understanding** | Literal keyword search misses real intent (e.g. buyer asks *"outdoor coastal use"* while your sheet says "316 stainless / IP68"); raw PDFs mix up models | **Structured spec filters + AI semantic understanding + product knowledge graph** connect buyer scenarios to exact models across languages |
| **Accessories & Full Solutions** | Raw text chunks lose track of which accessory fits which machine or certification | Models `Product -> Accessory -> Compatible Device -> Certification -> Scenario` as a unified **product knowledge graph** |
| **Accuracy & Governance** | Drafts and outdated catalogs collide; risk of unauthorized edits or price promises | **Human review required before publishing**; AI edit proposals generate diff previews; drafts only — never auto-sends sales emails |

---

## How It Works

```mermaid
flowchart LR
    A["Existing Product Files<br/>PDF Manuals · Excel/CSV · Photos · Web"] --> B["Multimodal Parsing<br/>Text · Spec Tables · Images · Relations"]
    B --> C["Human Review & Publish<br/>7 Export Groups · 53 Fields + Custom"]
    C --> D["Multimodal Product Knowledge Base<br/>Snapshots · Hybrid Search · Graph"]
    D --> E["AI Terminals (MCP / API)<br/>Codex · Claude · Gemini · dsh"]
    D --> F["Export Website AI Assistant<br/>24/7 Q&A · Handoff · Inquiry Alerts"]
```

---

## What AI Gets Directly

Once connected to SuperWiki, your AI tools retrieve verified product facts on demand:

| Dimension | Verified Data Available to AI |
| --- | --- |
| **Product Identity** | Multilingual names, aliases, model numbers, SKUs, categories, brands, series, and variant groups |
| **Specs & Performance** | Materials, colors, dimensions, weights, multi-model spec tables, test conditions, and normalized units (`g/kg`, `mm/inch`, `W/kW`) |
| **Compliance & Commercial** | Certifications (CE, UL, RoHS, etc.), standards, HS codes, target markets, MOQ, lead time, and OEM/ODM capabilities |
| **Packaging & Logistics** | Packaging methods, pcs per carton, inner/outer carton dimensions, net/gross weight, pallets, and container loading |
| **Sales Knowledge & Relations** | Key selling points, application scenarios, target industries, FAQs, compatible accessories, and alternatives |

---

## Key Capabilities

- **Foreign-Trade Field System + Unlimited Custom Fields**: Built-in 7 export groups and 53 common fields, with effortless custom field creation, multilingual storage, and automatic unit conversion.
- **Multimodal Parsing & Product Knowledge Graph**: Unifies text, complex parameter tables, product images, and relational graphs so AI handles both single-item lookups and accessory recommendations.
- **Composable RAG Retrieval & AI Workflows**: Combines structured filtering, full-text tokenization, model substring lookup, vector search, and graph relations with ready-to-use export workflows.
- **Local-First Desktop Experience**: Runs locally on Windows and macOS — manage your product catalog and images on your own machine with zero server setup.

---

## Editions & Commercial Licensing

> [!IMPORTANT]
> SuperWiki is released under the **[PolyForm Noncommercial License 1.0.0](LICENSE)**: **source-available, free for noncommercial use; commercial use requires a separate commercial license**.

| Edition | Intended Use | Availability |
| --- | --- | --- |
| **Desktop Personal Edition (Windows / macOS)** | Personal learning, research, noncommercial export use, and personal AI/MCP terminal workflows | Source code available in this repository; free for noncommercial use |
| **Enterprise Team & Export Website AI Assistant Edition** | Business/team commercial use, 24/7 export website AI chat widget (rate limiting, budget circuit breaker, refusal/human handoff, inquiry capture & email notifications), and official deployment services | Contact the author for commercial team edition licensing and deployment support |

---

## Author & Contact

| Item | Details |
| --- | --- |
| **Author / Copyright Holder** | Fleix |
| **Commercial Team Edition & Deployment** | `45186482@qq.com` |
| **Official Repository** | https://github.com/fleixweb/superwiki |

---

<details>
<summary><strong>Developer Quick Start (Local Setup & MCP Configuration)</strong></summary>

### Backend Core (Python 3.12 + PostgreSQL 16 + pgvector)

```bash
# Install dependencies
uv sync --project services/core

# Run unit tests & linter
uv run --project services/core pytest -c services/core/pyproject.toml services/core/tests
uv run --project services/core ruff check services/core

# Start local API server
uv run --project services/core uvicorn superwiki_core.main:app --host 127.0.0.1 --port 8000 --reload
```

### Web Workbench (React + TypeScript + Vite)

```bash
pnpm install
pnpm --filter @superwiki/web dev
```

### MCP Integration (Codex / Claude / Gemini / dsh)

```json
{
  "mcpServers": {
    "superwiki": {
      "command": "uv",
      "args": ["run", "--project", "services/core", "python", "-m", "superwiki_core.api.mcp_server"]
    }
  }
}
```

</details>

---

## Legal & Compliance

[LICENSE](LICENSE) · [NOTICE (Bilingual)](NOTICE) · [Terms of Use / 使用条款](docs/TERMS.md) · [Privacy Policy / 隐私政策](docs/PRIVACY.md) · [Third-Party Licenses / 第三方许可证清单](docs/THIRD-PARTY-LICENSES.md)
