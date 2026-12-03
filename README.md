# SuperWiki

**面向外贸行业的专属产品知识库与多模态 RAG 底座**

[简体中文](README.md) | [English](README.en.md)

---

## 为什么需要 SuperWiki？

无论是制造工厂、工贸一体企业、贸易公司还是外贸 SOHO，手里往往都沉淀了大量产品资料：PDF 产品手册、Excel 参数表、产品图片、官网或平台详情页。你自己非常熟悉这些产品，但想让 AI 帮你干活时，通常会卡在两件事上：

### 1. 用 AI 写开发信、回询盘，为什么总是一股“模板味”？
很多外贸人用 AI 写开发信或回复客户询盘，写出来的总是那几句固定套路：
> *"We are a professional manufacturer with high quality, competitive price, and fast delivery..."*

不是 AI 不会写，而是 **AI 手里没有你产品的真实信息**。没有可靠的产品依据，AI 只能用放之四海而皆准的空话凑字数；一涉及具体型号、参数、认证、包装或定制能力，要么胡编乱造，要么留一堆空白，还得你亲自去翻 PDF 和表格补。

### 2. 直接把资料丢给 AI，为什么 AI 还是经常“找不准、答不对”？
把 PDF 手册和 Excel 表格直接喂给 AI，或者靠传统关键词去匹配，AI 很难稳定工作：
- **字面关键词对不上真实需求**：客户用英文问 *"outdoor coastal use"*（海边户外使用），而你的中文资料里写的是“316不锈钢 / IP68 / 耐盐雾”。只靠字面关键词根本匹配不到，必须结合 **AI 语义理解** 与结构化参数，AI 才能准确把“使用场景”和“产品属性”对上号。
- **长文档、多模态与产品关系容易串台**：把整本画册或大表格直接塞给 AI，AI 很容易漏看参数、混淆相近型号，更搞不清楚“哪个型号配哪个配件、适配哪款设备、哪张图对应哪个版本”。

---

## 有了 SuperWiki 之后，AI 能直接拿到什么？

SuperWiki 把你现有的 PDF 手册、Excel 表格、网页和产品图片，整理成结构清晰、经过你核对确认的产品知识库与多模态 RAG 底座。当你用 Codex、Claude、Gemini、dsh 等 AI 工具写开发信、回询盘、做报价准备，或在独立站接入智能客服时，AI 通过**精确型号/参数筛选 + 语义理解 + 产品关系网络**，能直接拿到：

- **准确的产品身份**：中英文名称、型号、SKU、系列与变体关系，不再张冠李戴。
- **可对比的规格参数**：材质、尺寸、重量、性能参数表、测试条件，以及自动换算好的单位（如 `g/kg`、`mm/inch`、`W/kW`）。
- **过硬的合规与交付信息**：CE/UL/RoHS 等认证、适用标准、HS 编码、MOQ、交期、是否支持 OEM/ODM 与定制能力。
- **完整的包装与物流数据**：包装方式、装箱数、内外箱尺寸、净重/毛重、托盘与装柜量。
- **贴合业务的销售知识与配件关系**：核心卖点、典型应用场景、适用行业、常见问答（FAQ）、配套配件与替代型号。

拿到这些真实、确认过的数据后，AI 才能基于你手里的真实型号和参数，帮你快速产出**言之有物、专业可信的开发信草稿、客户回复草稿、多型号对比表和报价前资料清单**。

---

## 核心特性

- **外贸专属字段体系，支持任意自定义**：内置外贸常用的 7 大分组、53 项基础字段；外贸品类千差万别，你可以随时按需新增品类专属字段，系统原生支持中英文内容与单位换算。
- **多模态资料解析与产品知识图谱**：不仅处理纯文本，还将复杂参数表、产品图片以及“型号 → 配件 → 适配设备 → 认证 → 场景”的关系网络统一建模，让 AI 既能查单品参数，也能顺着关系做配套推荐。
- **可组合的 RAG 检索与 AI 工作流**：融合字段过滤、全文分词、型号匹配、语义向量检索与图谱关系，提供开箱即用的外贸预设工作流，并向可视化 RAG 工作流编排与高级检索调优演进。
- **人工审核才入库，AI 可控不越界**：所有导入解析结果必须经你确认后才发布为正式产品版本；AI 提出的任何修改建议都会先生成差异对比，经你同意后才更新。系统只辅助生成草稿，绝不替你擅自报价或群发邮件。
- **开箱即用，数据留在自己电脑上**：桌面个人版支持 Windows 与 macOS，安装后直接管理你的产品资料和图片，无需折腾复杂的服务器。

---

## 适用版本与商业授权

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 协议发布：**公开源代码、非商业使用免费；商业使用需购买授权**。

| 版本 | 适用人群与场景 | 获取方式 |
| --- | --- | --- |
| **桌面个人版（Windows / macOS）** | 个人学习、研究、非商业外贸使用与个人 AI 终端（Codex/Claude/Gemini/dsh）连接 | 本仓库提供公开源码，非商业用途免费使用 |
| **企业团队版 & 外贸独立站智能客服版** | 企业团队商业使用、外贸独立站 7×24 智能客服（网页聊天插件、防刷限流与预算保护、拒答/转人工、自动收集询盘并邮件通知业务员）及官方部署实施服务 | 联系作者获取商业团队版本和部署支持 |

---

## 作者与联系方式

- **作者 / 版权持有人**：Fleix
- **商业授权 / 部署咨询 / 合作联系**：`45186482@qq.com`
- **官方仓库**：https://github.com/fleixweb/superwiki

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
- [第三方依赖许可证清单 / Third-Party Licenses](docs/THIRD-PARTY-LICENSES.md)
