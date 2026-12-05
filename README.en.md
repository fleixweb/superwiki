<div align="center">

<h1>SuperWiki</h1>

<p><strong>An AI Product Knowledge Base / Wiki &amp; RAG Framework for Foreign Trade</strong></p>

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
  <a href="#editions--commercial-licensing">Licensing</a>
</p>

</div>

---

Across foreign trade — whether you are an integrated factory, a trading company, or an export SOHO — you already have years of PDF product manuals, Excel spec sheets, product photos, and web pages. Feeding raw PDF manuals and spreadsheets directly to an LLM — or relying on literal keyword search — breaks down as soon as buyers phrase requirements differently or ask in another language, often causing missed matches, mixed-up models, or outdated specs.

**SuperWiki turns these human-oriented materials into a structured, human-verified, multilingual Product Knowledge Base / Wiki & RAG Framework that AI can directly understand and call** — combining structured spec filtering with AI semantic understanding so AI reliably matches any language or scenario-based inquiry to the right verified models and specifications, while connecting directly to Claude, Codex, Gemini, dsh, and other AI tools via local MCP or API so the AI you use every day truly understands your products and business.

---

## Why SuperWiki?

You already know your products inside out — the bottleneck appears when you ask AI to help with outreach, buyer replies, or website support:

| Daily Export Scenario | Generic AI / Literal Document Search | Powered by SuperWiki |
| --- | --- | --- |
| **Cold Emails & Buyer Replies** | Repeats *"high quality, competitive price, fast delivery"* templates; guesses specs or leaves blanks you have to fix manually | AI reads your verified models, specs, certifications, lead times, and use cases to draft **specific, credible outreach & replies** |
| **AI Model Lookup & Understanding** | Literal keyword search misses real intent (e.g. buyer asks *"outdoor coastal use"* while your sheet says "316 stainless / IP68"); raw PDFs mix up models | **Structured spec filters + AI semantic understanding + product knowledge graph** connect buyer scenarios to exact models across languages |
| **Comparison & Product Relations** | Raw text chunks lose track of differences across models in a series, alternative options, market certifications, or complementary items | Connects series, model differences, certifications, scenarios, alternatives, and complementary items into a **product knowledge graph** |
| **Accuracy & Governance** | Drafts and outdated catalogs collide; risk of unauthorized edits or price promises | **Human review required before publishing**; AI edit proposals generate diff previews; drafts only — never auto-sends sales emails |

---

## How It Works

<p align="center">
  <img src="docs/assets/workflow-en.svg" alt="SuperWiki Workflow Overview" width="100%" />
</p>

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
- **Multimodal Parsing & Product Knowledge Graph**: Unifies text, complex parameter tables, product images, and relational graphs across series, model differences, certifications, scenarios, and alternatives so AI handles both single-item lookups and smart recommendations.
- **Composable RAG Retrieval & AI Workflows**: Combines structured filtering, full-text tokenization, model substring lookup, vector search, and graph relations with ready-to-use export workflows.
- **Local-First Desktop Experience**: Runs locally on Windows and macOS so your product data and media stay directly on your own device.

---

## Editions & Commercial Licensing

SuperWiki is released under the **[PolyForm Noncommercial License 1.0.0](LICENSE)**: **source-available, free for noncommercial use; commercial use requires a separate commercial license**.

- **Desktop Personal Edition (Windows / macOS)**: Source code is available in this repository for personal learning, research, noncommercial export use, and personal AI/MCP terminal workflows (Codex / Claude / Gemini / dsh).
- **Enterprise Team & Export Website AI Assistant Edition**: If you have enterprise team or export website AI assistant needs related to SuperWiki, please contact the author Fleix (`45186482@qq.com`) for commercial editions and deployment support.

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

- [LICENSE](LICENSE) — PolyForm Noncommercial License 1.0.0
- [NOTICE](NOTICE) — Copyright & Attribution Notice (Bilingual)
- [Terms of Use / 使用条款](docs/TERMS.md)
- [Privacy Policy / 隐私政策](docs/PRIVACY.md)
- [Third-Party Licenses / 第三方许可证清单](docs/THIRD-PARTY-LICENSES.md)
