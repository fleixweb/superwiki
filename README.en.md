# SuperWiki

**The Product Knowledge Base & AI Assistant Foundation Built for Foreign Trade**

[简体中文](README.md) | [English](README.en.md)

---

## Why SuperWiki?

Export and trading teams deal with scattered product files every day — factory PDF catalogs, Excel spec sheets, product photos, and supplier web pages. That usually leads to:

- **Slow spec lookups**: Digging through folders and spreadsheets whenever a buyer asks about voltage, material, certifications, carton packing, or compatible accessories.
- **Cross-language friction**: Factory docs are in Chinese while overseas inquiries arrive in English or other languages, with error-prone unit conversions (`g/kg`, `mm/inch`, `W/kW`).
- **Unreliable generic AI**: Dropping raw files into general AI tools often causes hallucinated specs or unauthorized price/delivery promises.

**SuperWiki turns scattered product files into a structured, human-verified product knowledge base that AI assistants and website customer service can use safely.**

---

## What SuperWiki Helps You Do

- **Foreign-Trade Field System + Unlimited Custom Fields**
  Ships with **7 export-ready groups and 53 common fields** (Identity, Attributes, Specs & Performance, Commercial Terms, Compliance & Market, Packaging & Logistics, Sales Knowledge). Because export categories are endless, you can add custom fields at any time with built-in multilingual storage and automatic standard unit conversion.
- **Multi-Source Import with Human Review**
  Import from PDF catalogs, Excel/CSV sheets, web pages, or structured candidates extracted by AI tools such as Codex, Claude, Gemini, or dsh. **Nothing enters your official catalog until you review and publish it** — drafts and published versions stay strictly separated.
- **Fast Search, Side-by-Side Comparison & Buyer Matching**
  Search across Chinese/English text, model numbers, and semantic meaning. Compare products side by side with unit normalization, and match buyer requirements with clear `matched / unmatched / unknown` indicators (blank optional fields are never treated as defects).
- **Controlled AI & MCP Assistance**
  Connect your favorite AI tools (Codex, Claude, Gemini, dsh, etc.) to look up specs, generate product descriptions, draft buyer replies, and prepare quotation sheets. Any AI-suggested product edit creates a diff preview and **requires your explicit confirmation before publishing**. SuperWiki never sends unsolicited sales emails to your customers.
- **Local-First Desktop App**
  The Desktop Personal Edition runs locally on Windows and macOS — your product data and images stay on your own machine.

---

## Editions & Commercial Licensing

SuperWiki is released under the **[PolyForm Noncommercial License 1.0.0](LICENSE)**: **source-available, free for noncommercial use; commercial use requires a separate commercial license**.

| Edition | Intended Use | Availability |
| --- | --- | --- |
| **Desktop Personal Edition (Windows / macOS)** | Personal learning, research, noncommercial export workbench, and personal AI/MCP workflows | Source code available in this repository; free for noncommercial use |
| **Commercial License & Self-Hosted Website Assistant Edition** | Business/team commercial use, 24/7 export website AI chat widget (rate limiting, budget guardrails, refusal/human handoff, inquiry capture & email notifications), and official deployment services | Contact the author for commercial licensing and delivery |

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
