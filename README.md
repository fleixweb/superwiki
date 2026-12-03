# SuperWiki

**面向外贸行业的专属产品知识库与 AI 助手底座**

[简体中文](README.md) | [English](README.en.md)

---

## 为什么做 SuperWiki？

外贸团队每天都在和海量产品资料打交道：工厂发来的 PDF 画册、Excel 报价表、图片铭牌、网页详情页……这些资料散落在不同文件夹和聊天记录里，导致：

- **查参数慢**：客户问电压、材质、认证、装箱数或适配配件，要翻半天表格和老 PDF。
- **跨语言沟通累**：工厂给的是中文资料，回复海外客户要反复翻译核对，还容易算错单位（如 `g/kg`、`mm/inch`、`W/kW`）。
- **不敢直接用通用 AI**：直接把资料丢给大模型，AI 容易张冠李戴、编造参数甚至乱承诺价格和交期。

**SuperWiki 把散乱的产品资料变成一份“可随时维护、AI 绝不瞎编、还能直接对接独立站客服”的正式产品知识库。**

---

## 能帮你做什么？

- **外贸专属字段体系，想加什么参数就加什么**
  内置外贸常用的 **7 大产品分组、53 项核心字段**（产品身份、属性、参数性能、商务条件、合规与市场、包装物流、销售知识）。外贸品类成千上万，你随时可以一键添加任意品类专属字段，系统自动支持中英文存储与标准单位换算。
- **多来源导入，人工审核后再入库**
  支持直接导入 PDF 目录、Excel/CSV 表格、网页内容，也支持用 Codex / Claude / Gemini / dsh 等 AI 工具识图提取后一键送入审核台。**所有解析结果必须经你确认才会发布成正式产品版本**，草稿与正式知识严格隔离。
- **找产品、比参数、配需求，秒级给出依据**
  支持中英文混合搜索与型号模糊查找（例如中文建库、英文提问），支持多款产品并排参数对比，支持按客户需求逐项核对“满足 / 不满足 / 尚未填写”，绝不把空缺信息误判为缺陷。
- **AI 帮你干活，但不越权乱发**
  支持连接你常用的 AI 终端（Codex、Claude、Gemini、dsh 等）生成产品描述、客户回复草稿和报价前资料清单。AI 提出的任何产品修改建议都会生成直观对比预览，**必须经你点击确认才会生效**；系统绝不替你擅自向海外客户群发邮件。
- **本地优先，数据牢牢掌握在自己手里**
  桌面个人版支持 Windows 与 macOS，产品数据与图片保存在你自己的电脑上，无需复杂运维，开箱即用。

---

## 适用版本与商业授权

本项目采用 **[PolyForm Noncommercial License 1.0.0](LICENSE)** 协议发布：**公开源代码、非商业使用免费；商业使用需购买授权**。

| 版本 | 适用人群与场景 | 获取方式 |
| --- | --- | --- |
| **桌面个人版（Windows / macOS）** | 个人学习、研究、非商业外贸工作台体验与个人 AI 终端连接 | 本仓库提供公开源码，非商业用途免费使用 |
| **企业商业版 & 独立站智能客服版** | 企业团队商业使用、外贸独立站 7×24 智能客服（支持网页聊天插件、防刷限流与预算保护、拒答/转人工、自动收集询盘并邮件通知业务员）及官方部署实施服务 | 需联系作者获取商业授权与部署支持 |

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
