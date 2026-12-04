# SuperWiki MCP 契约规范（Stage 0 冻结基线）

日期：2026-12-03  
协议基线：Model Context Protocol（基于官方 Python `mcp` SDK，MIT 许可）

## 1. 传输方式与鉴权

| 运行版本 | 传输模式 | 鉴权与范围约束 |
| --- | --- | --- |
| 桌面个人版 | 1. **`stdio`**（默认，直接供本地 Codex / Claude Desktop / Gemini CLI / dsh 拉起）<br>2. 可选本机 `Streamable HTTP`（仅监听 `127.0.0.1`） | 绑定当前本机实例的 Agent API Key（可限定只读或允许提交草稿/提案） |
| 自托管服务版 | **`Streamable HTTP` over HTTPS**（挂载于 `/mcp`） | 强制校验 `Bearer <agent_api_key>`，严格限定所属实例、站点、客服渠道、产品范围与允许操作 |

## 2. v0.1 冻结 Tool 清单

所有 MCP Tool 均直接调用 `services/core` 内部应用服务层，**严禁**绕过版本发布、资源范围、幂等与审计规则。

### 只读查询类（仅返回已发布产品版本）

| Tool 名称 | 用途 | 关键入参 | 关键出参 |
| --- | --- | --- | --- |
| `list_fields` | 获取当前实例全部内置外贸字段与自定义字段目录，供 AI 终端作为防遗漏检查清单精确映射抽取结果 | `include_deprecated?` | 字段列表（`field_key`、分组、类型、中英文标签、标准单位、枚举选项） |
| `create_custom_field` | 当用户真实产品资料包含 53 项内置字段未覆盖的品类专属参数（如 OEM 零件号、适配机型等）时，幂等新增自定义字段 | `field_key`, `label_zh`, `label_en?`, `group_key?`, `value_type?`, `standard_unit?` | 返回字段定义及 `created` 标记（已存在则直接返回原定义，不覆盖） |
| `search_products` | 执行字段 + 全文 + 语义混合检索 | `query`, `language?`, `strategy?`, `filters?`, `top_k?` | 统一 `UnifiedSearchResponse`（含产品版本、命中字段/知识块、单位换算说明、`is_published: true`） |
| `get_product` | 获取已发布产品的完整字段、图片引用与知识块 | `product_id`, `version_id?` | 产品详情、字段定义快照摘要、图片元数据、知识块（不含导入原始资料） |
| `compare_products` | 跨产品字段与参数表比较 | `product_ids[]`, `field_keys[]?`, `display_units?` | 比较矩阵（显式区分 `same` / `different` / `missing` / `incomparable` / `unit_converted`） |
| `match_requirements` | 按客户需求条件匹配产品 | `requirements`（文本或结构化条件）, `top_k?` | 候选产品列表，逐条标注 `matched` / `unmatched` / `unknown` 及产品级引用 |
| `run_workflow` | 运行预设 RAG 工作流（问答、产品描述草稿、客户回复草稿、报价前整理） | `workflow_key`, `input`, `scope?` | 只读回答或草稿输出 + 产品级引用（不修改正式产品） |

### 受控写入类（仅草稿/候选/提案，严禁直接发布）

| Tool 名称 | 用途 | 关键入参 | 护栏与确认机制 |
| --- | --- | --- | --- |
| `push_import_candidates` | **外部 AI 终端（Codex/dsh 等）直接识图/解析文档后推送结构化产品候选（可附带 `images` 列表：本地图片路径或 `asset_id`）** | `source_type`, `source_label`, `products[]`, `idempotency_key` | 创建 `review_required` 状态的导入候选批次，自动入库附带图片资产，等待管理者在审核工作台核对发布，不直接进入正式库 |
| `upload_image_asset` | 将本机产品图片（PNG/JPEG/WebP，如精修白底主图或画册资料图）安全写入 SuperWiki 媒体存储并去重 | `file_path`, `role?`, `caption?` | 仅校验格式/大小并登记媒体资产，返回 `asset_id`、`sha256` 与预览 `url`，不修改正式产品 |
| `attach_product_image` | **一步为已有产品追加本地图片（自动兼容带引号的 Windows 路径与型号查询）** | `model_or_product_id`, `file_path`, `role?`, `caption?` | 自动查型号、入库图片并生成修改提案（保留原图不覆盖），需人工在界面确认后发布新版本 |
| `create_change_proposal` | 对已有产品提交字段/知识块修改提案 | `product_id`, `base_version_id`, `summary`, `proposed_changes[]`, `idempotency_key` | 校验字段类型、基线版本与资源范围，生成不可变提案 + 差异预览 + `content_hash` |
| `get_proposal_status` | 查询提案审核状态与差异摘要 | `proposal_id` | `pending_review` / `confirmed` / `rejected` / `expired` / `conflicted` |

## 3. v1.0 扩展预留（不在 v0.1 开放）

- `query_product_graph`：多跳知识图谱关系路径查询。
- `publish_proposal_with_token`：无交互客户端持管理界面针对具体提案签发的**一次性确认令牌**（绑定 `proposal_id`、`content_hash`、目标版本、范围与过期时间）完成发布。

## 4. 安全与审计硬约束

1. **绝不暴露导入原文**：MCP Tool 不返回原始上传文件二进制、PDF 页码级原文证据或供应商内部档案。
2. **绝不自动对外触达**：不提供任何发送客户邮件、WhatsApp 或自动发布营销页面的 Tool。
3. **全量审计**：每次调用均写入 `audit_logs`（含凭据 ID、实例/站点/渠道范围、Tool 名称、耗时、结果与错误码）。
