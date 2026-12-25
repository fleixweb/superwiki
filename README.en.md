<div align="center">

<h1><img src="assets/brand-icon.png" alt="SuperWiki project logo" width="52" height="52" align="absmiddle" style="vertical-align: middle;" />&nbsp; SuperWiki · Foreign Trade Knowledge Base</h1>

<p><strong>Your Products. Your Knowledge. Any AI.</strong></p>

<p>
  <a href="https://github.com/fleixweb/superwiki/releases"><img src="https://img.shields.io/badge/Download-Windows-2563eb?style=flat-square" alt="Download Windows" /></a>
  <a href="#download--quick-start"><img src="https://img.shields.io/badge/macOS-Coming%20Soon-0f172a?style=flat-square" alt="macOS Coming Soon" /></a>
  <a href="#core-capabilities"><img src="https://img.shields.io/badge/Search-50%2B%20Languages-1d4ed8?style=flat-square" alt="Search 50+ Languages" /></a>
  <a href="#connect-ai-tools-and-check-mcp-status"><img src="https://img.shields.io/badge/AI%20Protocol-MCP%20Ready-16a34a?style=flat-square" alt="AI Protocol MCP Ready" /></a>
</p>

<p>
  <a href="#connect-ai-tools-and-check-mcp-status"><img src="https://img.shields.io/badge/Codex-ChatGPT%20Desktop-087f69?style=flat-square" alt="Codex / ChatGPT Desktop" /></a>
  <a href="#connect-ai-tools-and-check-mcp-status"><img src="https://img.shields.io/badge/DSH-DeepSeek%20Harness-315bea?style=flat-square" alt="DSH DeepSeek Harness" /></a>
  <a href="#connect-ai-tools-and-check-mcp-status"><img src="https://img.shields.io/badge/AGY-Antigravity-7047cb?style=flat-square" alt="AGY Antigravity" /></a>
  <a href="#connect-ai-tools-and-check-mcp-status"><img src="https://img.shields.io/badge/Claude-Desktop-D97757?style=flat-square" alt="Claude Desktop" /></a>
</p>

<p><a href="README.md">简体中文</a> · <strong>English</strong></p>

<p>
  <a href="#download--quick-start">Windows Download</a> ·
  <a href="#connect-ai-tools-and-check-mcp-status">Connect AI Tools</a> ·
  <a href="#export-sales-examples">Examples</a> ·
  <a href="#core-capabilities">Features</a> ·
  <a href="#how-it-works">Workflow</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="#editions--licensing">Licensing</a>
</p>

<img src="assets/superwiki-startup.png" alt="SuperWiki startup screen with Claude, Codex, Antigravity and DSH icons" width="100%" />

</div>

**SuperWiki is a local AI knowledge base for export sales professionals, independent traders and manufacturers’ sales staff.** The Personal Desktop Edition is permanently free for individual users in international trade. Organize PDF product catalogs, Excel specifications, photos and buyer FAQs on your own computer. Review and publish the details, then search by model, specification, image or a buyer’s description.

**Switch AI assistants. Keep your knowledge base.** Find a model in ChatGPT Desktop, then ask Claude Desktop to draft a reply using the same verified product data. You only need to import the catalog once.

SuperWiki connects to **Codex / ChatGPT Desktop, DSH (DeepSeek Harness), Antigravity (AGY) and Claude Desktop** through local MCP (Model Context Protocol). Only **desktop apps and command-line clients (CLIs)** installed on the same computer are supported. Web versions cannot connect directly.

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## Download & Quick Start

**The Personal Desktop Edition is permanently free for individual export professionals. Windows is the first release platform.**

> **Before you install**　To keep up with AI clients and improve performance, SuperWiki sometimes requires an update before you can continue. The Personal Edition uses security safeguards and anonymous telemetry that excludes product and business data. If you’re uncomfortable with these settings, you may prefer to skip installation.

- **Windows** — Open [GitHub Releases](https://github.com/fleixweb/superwiki/releases) to check availability. Once published, download the `.exe` installer under Assets.
- **macOS** — The `.dmg` installer is planned for release **after January 1, 2027**. It is not yet available.

**Windows installation.** After downloading the `.exe` installer, right-click it, select **Run as administrator**, and follow the prompts to install SuperWiki.

**Before using a built-in AI assistant, install and initialize its matching client on this computer. The Claude assistant requires Claude Code CLI, the Codex assistant requires Codex CLI, the Antigravity (AGY) assistant requires AGY CLI, and the DSH assistant uses the DSH Web UI version.**

Try your first product lookup in three steps.

1. **Connect your AI client.** Open Settings → Connect AI Tools, select One-click Connect, then fully quit and reopen the client.
2. **Import your products.** Open Data Import, upload a PDF, Excel file or product photo, check the model numbers and specifications, then publish to your local library.
3. **Search your catalog.** Start a new chat in the connected desktop app or CLI for **Claude, Codex / ChatGPT Desktop, Antigravity or DSH**. Try either of these prompts.

> Show me my products in SuperWiki.

> What can SuperWiki do?

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## Connect AI Tools and Check MCP Status

### Set up a client in SuperWiki

1. Launch the desktop app or CLI on the computer running SuperWiki. Signing in through a browser alone won’t connect it. Start SuperWiki and wait for the local library indicator at the bottom left to show it is ready.
2. Open Settings (系统设置) at the bottom left and scroll to Connect AI Tools (连接 AI 工具). Select **One-click Connect (一键连接)** on the card for Codex / ChatGPT Desktop, DSH, Antigravity or Claude Desktop. Repeat for each client you use.
3. Once you see **Configured · Key valid (已配置 · 密钥有效)**, leave SuperWiki running. Save your work, **quit the external AI client completely** from its menu or system tray, then reopen it. For a CLI, end the session and start a new one.

Connected clients show Rotate Key. You can leave it alone during normal use. Rotation invalidates the previous key immediately and requires another client restart.

### Check the MCP server in your Windows desktop client

| Client | Where to look | What to check |
| --- | --- | --- |
| **Codex / ChatGPT Desktop** | Settings → Plugins → MCP → Servers | Find `superwiki` with the switch on, startup time and a tool count, and no startup error. |
| **DSH (DeepSeek Harness)** | Plugins → Connectors → Scroll to Custom MCP Servers | Check that the switch beside `superwiki` is on. |
| **Antigravity (AGY)** | Plugins → Installed → Expand MCP Servers | Look for a green dot and the number of tools enabled beside `superwiki`. |

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## Export Sales Examples

SuperWiki supports **cross-language search in over 50 languages commonly used in international trade**. Even if your catalogs are in Chinese, you can search with a buyer’s original message in Spanish, French, German or another supported language. No need to translate it into keywords first.

### Promotional gifts · Search a Chinese catalog with a Spanish inquiry

A buyer asks, *“¿Tienen botellas de acero inoxidable de 500 ml con logotipo personalizado?”* (Do you offer 500 ml stainless steel bottles with a custom logo?)

Paste the inquiry into your AI client and add a short request.

> Find matching bottles in SuperWiki and draft a reply in Spanish with the minimum order quantity and lead time.

### Auto parts · Start with a buyer’s exploded diagram

Paste the diagram into Hybrid Search and select the part the buyer wants. Use image search to find similar products, then share their model numbers with your AI assistant.

> Look up these models in SuperWiki and highlight the differences in OE numbers and vehicle fitment.

### Hardware · Search by installation conditions in French

A buyer writes, *“Nous cherchons des supports pour une installation en extérieur, en bord de mer.”* (We’re looking for brackets for outdoor installation by the sea.)

> Find suitable brackets in SuperWiki. Compare materials and finishes in English, then introduce each option to the buyer in French.

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## Core Capabilities

- **Multilingual and semantic search.** Search in over 50 languages or filter by model, OE number and specification range. Local searches don’t count against your AI usage limits.
- **Product graph.** Explore related models, replacements and accessories from any product in a series.
- **Image search.** Paste a photo, drawing or exploded diagram and select a part to find similar products.
- **Catalog import.** Import PDFs, Excel, Word, PowerPoint and images. Start with 62 fields in 8 groups, add your own fields and keep a record of each published version.
- **Cross-client conversations.** Connect your AI clients through MCP and continue your work in another assistant. SuperWiki stores your preferences and business rules locally.
- **Conversation learning.** Review product facts and FAQs from local sales conversations and choose which items to save.
- **Privacy settings.** Mark costs, floor prices and supplier details as internal-only. Add `/no-wiki` to a message to skip learning for that turn.

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## How It Works

<p align="center">
  <img src="assets/workflow-en.svg" alt="Import catalogs, review fields, search locally and query via MCP" width="100%" />
</p>

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## What AI Can Access

Once connected, external AI tools can retrieve verified public product data on demand:

| Dimension | Available Data |
| --- | --- |
| **Product Identity** | Multilingual names, aliases, model numbers, SKUs, categories, brands, series, and variants |
| **Specs & Performance** | Materials, colors, dimensions, weights, parameter tables, test conditions, and unit normalization (`g/kg`, `mm/inch`, `W/kW`) |
| **Compliance & Commercial** | Certifications (CE, UL, RoHS, etc.), standards, HS codes, target markets, MOQ, lead times, and OEM/ODM options |
| **Packaging & Logistics** | Packaging methods, units per carton, carton dimensions, net/gross weights, palletization, and container loads |
| **Knowledge & Graph** | Selling points, application scenarios, industries, FAQs, compatible accessories, replacements, and long-term memory rules |

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## FAQ

### Who is SuperWiki for, and is it free?

The Personal Desktop Edition is permanently free for individual international trade professionals. Export sales reps, independent traders and factory sales staff can use it to compare models, check specifications and answer inquiries.

### How do I let ChatGPT search my PDF product catalogs?

Follow the [connection guide](#connect-ai-tools-and-check-mcp-status) to connect and restart Codex / ChatGPT Desktop. Import your PDF into SuperWiki, review the products and publish them. In ChatGPT Desktop, ask “Which models are in my SuperWiki catalog?”

### Can multiple AI assistants use the same knowledge base? How does this differ from chat memory?

Yes. Connect each client on your computer to the same SuperWiki library. They can all look up the same products and business knowledge while keeping their own chat histories.

### Can I search Chinese specifications with an inquiry in another language?

Yes. Paste the buyer’s original inquiry to find matching products in your Chinese catalog. Choose a model and ask your assistant to draft a reply in the buyer’s language using its specifications.

### Can I find parts using a photo or an exploded diagram?

Yes. Use image search in Hybrid Search or select a single part in the image. Results come from images indexed in your local product library.

### Do I need a separate AI API subscription?

Local search, image matching and field filters require no paid LLM API. External AI clients use your existing accounts and subscriptions. Their providers set fees and usage limits.

### Can I use SuperWiki offline?

Local catalog management and search work offline. Online AI services require an internet connection. Software updates and anonymous telemetry also use the network.

### What product data can reach external AI services?

The library stays on your computer. When you query it via MCP, SuperWiki supplies relevant, externally shareable excerpts to the connected client. Its provider may process those excerpts. Mark sensitive fields such as costs and floor prices as internal-only in the field dictionary. See the [Privacy Policy](PRIVACY.md).

### Can I move my library to a new computer or merge two backups?

Export a full backup from Settings and restore it into an empty library on your new computer. The Personal Edition does not merge changes made independently on two computers, even for the same user.

### Can a team share the Personal Edition?

The Personal Edition is for one person working locally. If your colleagues need to maintain the same catalog together, ask Fleix about the Team Edition.

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## Editions & Licensing

- **Personal Desktop Edition.** Individual export professionals can use SuperWiki free of charge forever on their own computer with their preferred AI tools. SuperWiki is closed source. The developer owns the source code, interface and related algorithms.
- **Team Edition and custom services.** Team collaboration, custom features and AI customer support for export websites are paid options. Email Fleix at `45186482@qq.com` for pricing and setup details.

<img src="assets/divider.svg" width="100%" height="3" alt="" />

<h3 align="center">⭐ Support SuperWiki</h3>

<p align="center">If SuperWiki helps you in your export work, please click <strong>⭐ Star</strong> at the top right of the <a href="https://github.com/fleixweb/superwiki">project page</a>. Your support keeps me motivated to maintain and improve SuperWiki!</p>

<img src="assets/divider.svg" width="100%" height="3" alt="" />

## Terms and Privacy

- [Copyright & Attribution / NOTICE](NOTICE)
- [Terms of Use](TERMS.md)
- [Privacy Policy](PRIVACY.md)
- [Third-Party Licenses](THIRD-PARTY-LICENSES.md)
