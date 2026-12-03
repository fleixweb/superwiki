# SuperWiki

**SuperWiki** 是面向外贸行业的产品知识库与 AI 调用框架。它将 PDF 目录、Excel/CSV 报价表、网页及产品图片解析为可维护、可版本化、可复用的产品知识，并通过统一的 **MCP** 与 **REST API** 供 Codex、Claude、Gemini、dsh 等 AI 终端安全调用。

---

## 核心特性

- **外贸专属动态字段体系**：内置七大外贸字段分组（53 项常用字段），支持按品类自由扩展自定义字段、多语言文本存储、标准单位自动换算与历史版本快照。
- **多源资料导入与人工审核**：支持 CSV、Excel、PDF、网页及外部 AI 终端识图推送产品候选；所有解析结果经审核确认后才进入正式版本，草稿与已发布知识严格隔离。
- **混合检索、比较与需求匹配**：融合结构化字段过滤、中英文全文检索、型号/SKU 子串匹配与 `pgvector` 语义检索，支持跨产品参数对比与客户需求精准匹配。
- **受控 AI 与 MCP 集成**：支持通过 MCP（`stdio`）与 REST API 为外部 AI 工具提供产品查询、比较、匹配及业务草稿生成；任何来自 Agent 的产品修改均生成差异提案，须经人工确认后方可发布。
- **本地优先桌面应用**：桌面版基于 Tauri + React + Python + PostgreSQL，支持 Windows 与 macOS，数据保存在本地，开箱即用。

---

## 版本说明与商业授权

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 发布：**公开源代码、非商业使用免费；商业使用需购买授权**。

- **桌面个人版（Windows / macOS）**：本仓库提供完整源代码，个人学习、研究与非商业外贸工作台体验可免费使用。
- **企业商业授权与独立站智能客服版**：面向企业的商业使用、外贸独立站智能客服（HTTPS Widget、多站点渠道隔离、询盘收集与邮件通知）以及官方部署实施服务，请联系版权持有人获取商业授权与交付支持。

---

## 快速开发

### 后端核心（Python 3.12 + PostgreSQL 16 + pgvector）

```bash
# 安装依赖
uv sync --project services/core

# 运行单元测试与代码检查
uv run --project services/core pytest -c services/core/pyproject.toml services/core/tests
uv run --project services/core ruff check services/core

# 启动本地开发服务
uv run --project services/core uvicorn superwiki_core.main:app --host 127.0.0.1 --port 8000 --reload
```

### 前端工作台（React + TypeScript + Vite）

```bash
pnpm install
pnpm --filter @superwiki/web dev
```

### MCP 终端接入（Codex / Claude / Gemini / dsh）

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

---

## 法律与合规

- [LICENSE](LICENSE) — PolyForm Noncommercial License 1.0.0
- [NOTICE](NOTICE) — 版权与归属声明
- [Terms of Use](docs/TERMS.md) — 使用条款
- [Privacy Policy](docs/PRIVACY.md) — 隐私政策
- [Third-Party Licenses](docs/THIRD-PARTY-LICENSES.md) — 第三方依赖许可证清单
