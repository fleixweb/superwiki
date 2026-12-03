<div align="center">

<h1>SuperWiki</h1>

<p><strong>面向外贸行业的专属产品知识库与多模态 RAG 底座</strong></p>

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
  <a href="#适用版本与商业授权">版本与授权</a> ·
  <a href="#作者与联系方式">联系作者</a>
</p>

</div>

---

> [!NOTE]
> 无论是制造工厂、工贸一体企业、贸易公司还是外贸 SOHO，手里往往都沉淀了大量 PDF 产品手册、Excel 参数表、产品图片和网页详情。**SuperWiki 把这些原本给人看的资料，转化为结构清晰、经人工核对、且能被 AI 直接理解和调用的多模态产品知识底座。**

---

## 为什么需要 SuperWiki？

你自己非常熟悉自家产品，但想让 AI 帮你写开发信、回询盘或做客服时，往往卡在 **AI 读不懂、读不准你的原始资料**：

| 常见场景 | 直接用通用 AI / 传统文档搜索 | 接入 SuperWiki 之后 |
| --- | --- | --- |
| **写开发信 / 回询盘** | 永远是 *"high quality, competitive price"* 固定模板套话；碰到型号、认证、包装要么胡编，要么留空让你自己翻 PDF 补 | AI 直接读取你核对过的真实型号、参数、认证、交期与应用场景，快速生成**言之有物、专业可信**的邮件与回复草稿 |
| **AI 理解与查找型号** | 字面关键词对不上真实需求（如客户问 *"outdoor coastal use"*，中文表里写的是“316不锈钢 / IP68 / 耐盐雾”）；长 PDF 和大表格极易串台 | **精确型号/参数筛选 + AI 语义理解 + 产品知识图谱**协同工作，既能按参数范围精准过滤，也能跨语言理解买家使用场景 |
| **配件与整套方案** | AI 只能孤立看单页文字，搞不清哪个主机配哪个配件、适配哪款设备 | 将“型号 → 配件 → 适配设备 → 认证 → 场景”织成**产品知识图谱**，支持配套推荐与替代型号查询 |
| **资料安全与风控** | 草稿与旧版混在一起，存在 AI 擅自修改资料或乱报价的风险 | **人工审核才发布正式版本**，AI 修改建议先预览差异再由你确认；只产出草稿，绝不替你擅自报价或群发邮件 |

---

## 工作流程一览

```mermaid
flowchart LR
    A["现有产品资料<br/>PDF手册 · Excel/CSV · 图片 · 网页"] --> B["多模态解析与抽取<br/>文字 · 参数表 · 图片 · 关系候选"]
    B --> C["人工核对与发布<br/>7大外贸分组 · 53基础字段 + 自定义"]
    C --> D["多模态产品知识底座<br/>版本快照 · 混合检索 · 产品知识图谱"]
    D --> E["AI 终端调用 (MCP / API)<br/>Codex · Claude · Gemini · dsh"]
    D --> F["外贸独立站智能客服<br/>7x24 问答 · 拒答转人工 · 询盘通知"]
```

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
- **多模态解析与产品知识图谱**：将文字、复杂参数表、产品图片与配件/适配关系统一建模，让 AI 既能精准查参数，也能顺着关系做方案推荐。
- **可组合的 RAG 检索与 AI 工作流**：融合字段过滤、全文分词、型号子串匹配、语义向量检索与图谱关系，内置外贸高频工作流（产品问答、开发信/回复草稿、多型号对比、报价前资料整理）。
- **开箱即用，数据留在自己电脑上**：桌面个人版支持 Windows 与 macOS，安装后直接管理你的产品资料和图片，无需折腾复杂的服务器。

---

## 适用版本与商业授权

> [!IMPORTANT]
> 本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 协议发布：**公开源代码、非商业使用免费；商业使用需购买授权**。

| 版本 | 适用人群与场景 | 获取方式 |
| --- | --- | --- |
| **桌面个人版（Windows / macOS）** | 个人学习、研究、非商业外贸使用与个人 AI 终端（Codex / Claude / Gemini / dsh）连接 | 本仓库提供公开源码，非商业用途免费使用 |
| **企业团队版 & 外贸独立站智能客服版** | 企业团队商业使用、外贸独立站 7×24 智能客服（网页聊天插件、防刷限流与预算保护、拒答/转人工、自动收集询盘并邮件通知业务员）及官方部署实施服务 | 联系作者获取商业团队版本和部署支持 |

---

## 作者与联系方式

| 项目 | 信息 |
| --- | --- |
| **作者 / 版权持有人** | Fleix |
| **商业授权 / 团队版 / 部署咨询** | `45186482@qq.com` |
| **官方仓库** | https://github.com/fleixweb/superwiki |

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

[LICENSE](LICENSE) · [NOTICE（中英双语）](NOTICE) · [使用条款 / Terms of Use](docs/TERMS.md) · [隐私政策 / Privacy Policy](docs/PRIVACY.md) · [第三方许可证清单 / Third-Party Licenses](docs/THIRD-PARTY-LICENSES.md)
