<div align="center">

<h1>SuperWiki</h1>

<p><strong>面向外贸行业的 AI 产品知识库 / Wiki 与 RAG 框架</strong></p>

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
  <strong>简体中文</strong> · <a href="README.en.md">English</a>
</p>

<p>
  <a href="#为什么需要-superwiki">为什么需要</a> ·
  <a href="#工作流程一览">工作流程</a> ·
  <a href="#ai-能直接拿到哪些产品信息">AI 可调用信息</a> ·
  <a href="#适用版本与商业授权">版本与授权</a>
</p>

</div>

---

外贸行业无论是工贸一体的工厂、贸易公司还是外贸 SOHO，手里往往都沉淀了大量 PDF 产品手册、Excel 参数表、产品图片和网页详情。如果直接把原始 PDF 手册和表格丢给大模型，或只靠字面关键词检索，一旦买家换种说法、用不同语言描述使用场景，AI 很容易漏查、混淆相近型号或拿错旧参数。

**SuperWiki 把这些原本给人看的资料，转化为结构清晰、经人工核对、支持多语言管理、且能被 AI 直接理解和调用的产品知识库 / Wiki 与 RAG 框架**——融合精确参数筛选与 AI 语义理解，无论面对哪种语言或场景化提问，AI 都能稳定匹配到你确认过的正确型号与产品信息；同时可通过本地 MCP 或 API 直接对接 Claude、Codex、Gemini、dsh 等常用 AI 工具，让你日常使用的 AI 真正懂你的产品和外贸业务。

---

## 为什么需要 SuperWiki？

你非常熟悉自家产品，但想让 AI 帮你写开发信、回询盘或做客服时，往往卡在 **AI 读不懂、读不准你的原始资料**：

| 常见场景 | 直接用通用 AI / 传统文档搜索 | 接入 SuperWiki 之后 |
| --- | --- | --- |
| **写开发信 / 回询盘** | 永远是 *"high quality, competitive price"* 固定模板套话；碰到型号、认证、包装要么胡编，要么留空让你自己翻 PDF 补 | AI 直接读取你核对过的真实型号、参数、认证、交期与应用场景，快速生成**言之有物、专业可信**的邮件与回复草稿 |
| **AI 理解与查找型号** | 字面关键词对不上真实需求（如客户问 *"outdoor coastal use"*，中文表里写的是“316不锈钢 / IP68 / 耐盐雾”）；长 PDF 和大表格极易串台 | **精确型号/参数筛选 + AI 语义理解 + 产品知识图谱**协同工作，既能按参数范围精准过滤，也能跨语言理解买家使用场景 |
| **多型号对比与关联推荐** | AI 只能孤立看单页文字，搞不清同系列不同型号的差异、替代款式、适用认证，或哪些产品适合搭配组合 | 将“产品系列 → 型号差异 → 适用认证 → 应用场景 → 替代/配套产品”织成**产品知识图谱**，支持跨型号对比、替代推荐与组合搭配 |
| **资料安全与风控** | 草稿与旧版混在一起，存在 AI 擅自修改资料或乱报价的风险 | **人工审核才发布正式版本**，AI 修改建议先预览差异再由你确认；只产出草稿，绝不替你擅自报价或群发邮件 |

---

## 工作流程一览

<p align="center">
  <img src="docs/assets/workflow-zh.svg" alt="SuperWiki 工作流程一览" width="100%" />
</p>

---

## AI 能直接拿到哪些产品信息？

当你的 AI 工具接入 SuperWiki 后，可直接按需调用以下经过核对的正式产品事实：

| 信息维度 | AI 可直接读取的具体内容 |
| --- | --- |
| **产品身份** | 中英文名称、别名、型号、SKU、品类、品牌、产品系列与变体关系 |
| **规格与性能** | 材质、颜色、尺寸、重量、标准/品类/性能参数表、测试条件，以及自动换算的标准单位（`g/kg`、`mm/inch`、`W/kW`） |
| **合规与商务** | CE/UL/RoHS 等认证、适用标准、HS 编码、目标市场、MOQ、交期、OEM/ODM 与定制能力 |
| **包装与物流** | 包装方式、装箱数、内外箱尺寸、净重/毛重、托盘与装柜量 |
| **销售知识与关系** | 核心卖点、典型应用场景、适用行业、常见问答（FAQ）、配套配件与替代型号 |

---

## 核心特性

- **外贸专属字段体系，支持任意自定义**：内置外贸常用的 7 大分组、53 项基础字段；外贸品类千差万别，随时可按需新增专属字段，原生支持中英文内容与单位自动换算。
- **多模态解析与产品知识图谱**：将文字、复杂参数表、产品图片以及“系列、型号差异、认证、应用场景与替代/配套产品”的关系网络统一建模，让 AI 既能精准查单品参数，也能顺着关系做对比和推荐。
- **可组合的 RAG 检索与 AI 工作流**：融合字段过滤、全文分词、型号子串匹配、语义向量检索与图谱关系，内置外贸高频工作流（产品问答、开发信/回复草稿、多型号对比、报价前资料整理）。
- **本地优先，数据自主可控**：桌面个人版支持 Windows 与 macOS，安装后即可在本地管理产品资料与图片，数据保存在用户自己的设备中。

---

## 适用版本与商业授权

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 协议发布：**公开源代码、非商业使用免费；商业使用需购买授权**。

- **桌面个人版（Windows / macOS）**：本仓库提供公开源码，适用于个人学习、研究、非商业外贸使用及个人 AI 终端（Codex / Claude / Gemini / dsh）连接。
- **企业团队版 & 外贸独立站智能客服版**：如有 SuperWiki 相关的企业团队版本或外贸独立站智能客服需求，请联系作者 Fleix（`45186482@qq.com`）获取商业版本和部署支持。

---

<details>
<summary><strong>开发者指南（本地运行与 MCP 接入）</strong></summary>

### 后端核心（Python 3.12 + PostgreSQL 16 + pgvector）

```bash
# 安装依赖
uv sync --project services/core

# 运行测试与代码检查
uv run --project services/core pytest -c services/core/pyproject.toml services/core/tests
uv run --project services/core ruff check services/core

# 启动本地服务
uv run --project services/core uvicorn superwiki_core.main:app --host 127.0.0.1 --port 8000 --reload
```

### 前端工作台（React + TypeScript + Vite）

```bash
pnpm install
pnpm --filter @superwiki/web dev
```

### MCP 终端配置（Codex / Claude / Gemini / dsh）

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

## 法律与合规

- [LICENSE](LICENSE) — PolyForm Noncommercial License 1.0.0
- [NOTICE](NOTICE) — 版权与归属声明（中英双语）
- [使用条款 / Terms of Use](docs/TERMS.md)
- [隐私政策 / Privacy Policy](docs/PRIVACY.md)
- [第三方许可证清单 / Third-Party Licenses](docs/THIRD-PARTY-LICENSES.md)
