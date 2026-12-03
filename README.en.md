# SuperWiki

**The Dedicated Product Knowledge Base & Multimodal RAG Foundation for Foreign Trade**

[简体中文](README.md) | [English](README.en.md)

---

## Why SuperWiki?

Whether you are a manufacturer, an integrated factory-and-trading business, a trading company, or an independent export SOHO, you already know your products inside out — and you have years of PDF catalogs, Excel spec sheets, product photos, and web pages on hand. Yet when you ask AI to help with daily export work, two problems immediately show up:

### 1. Why Do AI-Written Cold Emails & Inquiry Replies Always Sound Like Generic Templates?
Almost every export professional has seen AI produce the same hollow lines:
> *"We are a professional manufacturer with high quality, competitive price, and fast delivery..."*

It is not that AI cannot write — it is that **AI has no reliable access to your actual product facts**. Without verified product data, AI falls back to clichés, invents specs, or leaves blanks that force you back into digging through PDFs and spreadsheets manually.

### 2. Why Does AI Still Misread Files Even When You Upload PDFs or Spreadsheets?
Feeding raw catalogs directly to AI or relying on literal keyword matching breaks down quickly:
- **Keyword search misses real buyer intent**: A buyer asks for *"outdoor coastal use"*, while your Chinese sheet says "316 stainless steel / IP68 / salt-spray resistant". Literal keyword search misses the match — **AI semantic understanding** combined with structured specs is required to connect real-world scenarios to the right models.
- **Long catalogs, tables, images, and relations get mixed up**: Raw PDFs and multi-model spreadsheets easily cause AI to confuse neighboring models, drop table columns, or lose track of which accessories, certifications, and images belong to which product version.

---

## What AI Gets Directly Once Connected to SuperWiki

SuperWiki turns your existing PDF catalogs, Excel sheets, web pages, and product photos into a human-verified product knowledge base and multimodal RAG foundation. When you use Codex, Claude, Gemini, dsh, or an independent website assistant, AI can accurately retrieve:

- **Verified Product Identity**: Multilingual names, model numbers, SKUs, series, and variant groups.
- **Comparable Technical Specs**: Materials, dimensions, weights, multi-model parameter tables, test conditions, and automatically normalized units (`g/kg`, `mm/inch`, `W/kW`).
- **Compliance & Commercial Readiness**: Certifications (CE, UL, RoHS, etc.), applicable standards, HS codes, MOQ, lead time, and OEM/ODM customization capabilities.
- **Complete Packaging & Logistics**: Packaging methods, pcs per carton, inner/outer carton dimensions, net/gross weight, palletization, and container loading.
- **Sales Knowledge & Product Relations**: Key selling points, target industries, application scenarios, FAQs, compatible accessories, and alternatives.

With confirmed facts in hand, AI can draft **specific, credible outreach emails, buyer replies, side-by-side comparisons, and quotation prep sheets** grounded in your real catalog.

---

## Key Capabilities

- **Foreign-Trade Field System + Unlimited Custom Fields**: Built-in 7 export groups and 53 common fields, with effortless custom field creation, multilingual content storage, and standard unit conversion.
- **Multimodal Parsing & Product Knowledge Graph**: Unifies text, complex parameter tables, product images, and relational graphs (`Model -> Accessory -> Compatible Device -> Certification -> Scenario`) so AI can answer both single-item specs and full-solution recommendations.
- **Composable RAG Retrieval & AI Workflows**: Combines structured filtering, full-text tokenization, model substring lookup, vector search, and graph relations — shipping with ready-to-use export workflows and evolving toward visual workflow orchestration.
- **Human-in-the-Loop Governance**: Every imported candidate requires your review before publishing; AI-proposed edits generate diff previews and never overwrite published versions without your confirmation. SuperWiki drafts content for you and never sends unsolicited sales emails.
- **Local-First Desktop Experience**: Runs locally on Windows and macOS so your product data and media stay on your own computer.

---

## Editions & Commercial Licensing

SuperWiki is released under the **[PolyForm Noncommercial License 1.0.0](LICENSE)**: **source-available, free for noncommercial use; commercial use requires a separate commercial license**.

| Edition | Intended Use | Availability |
| --- | --- | --- |
| **Desktop Personal Edition (Windows / macOS)** | Personal learning, research, noncommercial export use, and personal AI/MCP terminal workflows | Source code available in this repository; free for noncommercial use |
| **Enterprise Team & Export Website AI Assistant Edition** | Business/team commercial use, 24/7 export website AI chat widget (rate limiting, budget circuit breaker, refusal/human handoff, inquiry capture & email notifications), and official deployment services | Contact the author for commercial team edition licensing and deployment support |

---

## Author & Contact

- **Author / Copyright Holder**: Fleix
- **Commercial Licensing, Deployment & Inquiries**: `45186482@qq.com`
- **Official Repository**: https://github.com/fleixweb/superwiki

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
- [Third-Party Licenses / 第三方依赖许可证清单](docs/THIRD-PARTY-LICENSES.md)
