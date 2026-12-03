# Third-Party Licenses

最后更新：2026-12-03（阶段 0 退出基线，由 `scripts/check_licenses.py` 自动扫描 + 人工复核生成）

本文档记录 SuperWiki 引入的所有第三方代码依赖、二进制运行时、解析组件、数据库扩展、前端组件及外部服务条款。

> **合规红线**：严禁引入未获商业授权的 `GPL`、`AGPL`（如 `PyMuPDF / fitz`）以及在静态打包形态下无法满足替换条款的 `LGPL` 依赖。每次依赖变更均由 CI 门禁 `scripts/check_licenses.py` 自动校验。

## 1. 运行时与数据库组件

| 组件 | 版本基线 | 许可证 | 来源 | 分发方式 | 修改状态 |
| --- | --- | --- | --- | --- | --- |
| `PostgreSQL` | `16.x`（macOS Homebrew 对齐 `pgvector` 目标版本） | PostgreSQL License | https://www.postgresql.org/ | 桌面端按平台打包/下载预编译二进制；服务版由 Linux 原生安装 | 未修改 |
| `pgvector` | `0.8.x` | PostgreSQL License | https://github.com/pgvector/pgvector | 桌面端随 PG 扩展目录分发；服务版 Linux 原生包安装 | 未修改 |
| `python-build-standalone` | `CPython 3.12.x` | PSF-2.0 / BSD | https://github.com/astral-sh/python-build-standalone | 桌面端 Tauri `resources` 打包分发 | 未修改 |
| `PDFium`（经 `pypdfium2` 分发） | 随 `pypdfium2 5.15.2` | BSD-3-Clause / Apache-2.0 | https://pdfium.googlesource.com/pdfium/ | 随 Python wheel 分发 | 未修改 |

## 2. Python 后端依赖（共 77 个第三方包，0 个 GPL/AGPL/LGPL）

| 组件 | 版本 | 许可证 | 状态 |
| --- | --- | --- | --- |
| `alembic` | `1.20.1` | MIT | ok |
| `annotated-doc` | `0.0.7` | MIT | ok |
| `annotated-types` | `0.8.0` | MIT | ok |
| `anyio` | `4.16.0` | MIT | ok |
| `argon2-cffi` | `25.1.0` | MIT | ok |
| `argon2-cffi-bindings` | `26.2.0` | MIT | ok |
| `asyncpg` | `0.32.0` | Apache-2.0 | ok |
| `attrs` | `26.1.0` | MIT | ok |
| `beautifulsoup4` | `4.15.0` | MIT | ok |
| `certifi` | `2026.11.20` | MPL-2.0 | ok |
| `cffi` | `2.1.1` | MIT-0 | ok |
| `charset-normalizer` | `3.5.3` | MIT | ok |
| `click` | `8.5.1` | BSD-3-Clause | ok |
| `courlan` | `1.5.0` | Apache-2.0 | ok |
| `cryptography` | `51.0.0` | Apache-2.0 OR BSD-3-Clause | ok |
| `dateparser` | `1.5.1` | BSD-3-Clause | ok |
| `et_xmlfile` | `2.0.0` | MIT | ok |
| `fastapi` | `0.165.0` | MIT | ok |
| `flexcache` | `0.3` | BSD | ok |
| `flexparser` | `0.4` | BSD-3-Clause | ok |
| `greenlet` | `3.5.6` | MIT AND PSF-2.0 | ok |
| `h11` | `0.16.0` | MIT | ok |
| `htmldate` | `1.11.0` | Apache-2.0 | ok |
| `httpcore` | `1.0.9` | BSD-3-Clause | ok |
| `httpcore2` | `2.17.0` | BSD-3-Clause | ok |
| `httpx` | `0.29.0` | BSD-3-Clause | ok |
| `httpx2` | `2.17.0` | BSD-3-Clause | ok |
| `idna` | `3.20` | BSD-3-Clause | ok |
| `iniconfig` | `2.3.1` | MIT | ok |
| `jieba` | `0.42.1` | MIT | ok |
| `jsonschema` | `4.26.0` | MIT | ok |
| `jsonschema-specifications` | `2025.9.1` | MIT | ok |
| `lxml` | `6.2.1` | BSD-3-Clause | ok |
| `Mako` | `1.4.3` | MIT | ok |
| `MarkupSafe` | `3.0.4` | BSD-3-Clause | ok |
| `mcp` | `2.3.0` | MIT | ok |
| `mcp-types` | `2.3.0` | MIT | ok |
| `openpyxl` | `3.1.5` | MIT | ok |
| `opentelemetry-api` | `1.45.3` | Apache-2.0 | ok |
| `packaging` | `26.4` | Apache-2.0 OR BSD-2-Clause | ok |
| `pdfminer.six` | `20260107` | MIT | ok |
| `pdfplumber` | `0.11.11` | MIT | ok |
| `pgvector` | `0.5.1` | MIT | ok |
| `pillow` | `13.0.0` | MIT-CMU | ok |
| `Pint` | `0.26.2` | BSD-3-Clause | ok |
| `platformdirs` | `4.14.9` | MIT | ok |
| `pluggy` | `1.7.0` | MIT | ok |
| `pycparser` | `3.12` | BSD-3-Clause | ok |
| `pydantic` | `2.14.4` | MIT | ok |
| `pydantic-settings` | `2.16.3` | MIT | ok |
| `pydantic_core` | `2.50.5` | MIT | ok |
| `Pygments` | `2.21.0` | BSD-2-Clause | ok |
| `PyJWT` | `2.15.1` | MIT | ok |
| `pypdfium2` | `5.15.2` | BSD-3-Clause / Apache-2.0 | ok |
| `pytest` | `9.2.0` | MIT | ok |
| `pytest-asyncio` | `1.5.0` | Apache-2.0 | ok |
| `python-calamine` | `0.10.0` | MIT | ok |
| `python-dateutil` | `4.0.0` | BSD-3-Clause | ok |
| `python-dotenv` | `1.2.4` | BSD-3-Clause | ok |
| `python-multipart` | `0.0.34` | Apache-2.0 | ok |
| `pytz` | `2026.6` | MIT | ok |
| `referencing` | `0.37.0` | MIT | ok |
| `regex` | `2026.12.2` | Apache-2.0 AND CNRI-Python | ok |
| `rpds-py` | `2026.9.1` | MIT | ok |
| `ruff` | `0.17.6` | MIT | ok |
| `soupsieve` | `4.1.4` | MIT | ok |
| `SQLAlchemy` | `2.1.9` | MIT | ok |
| `sse-starlette` | `3.7.1` | BSD-3-Clause | ok |
| `starlette` | `1.10.0` | BSD-3-Clause | ok |
| `trafilatura` | `2.4.0` | Apache-2.0 | ok |
| `truststore` | `0.10.5` | MIT | ok |
| `typing-inspection` | `0.4.5` | MIT | ok |
| `typing_extensions` | `4.16.0` | PSF-2.0 | ok |
| `tzdata` | `2026.6` | Apache-2.0 | ok |
| `tzlocal` | `5.4.5` | MIT | ok |
| `urllib3` | `2.8.0` | MIT | ok |
| `uvicorn` | `0.55.0` | BSD-3-Clause | ok |

> 注：以上为 `services/core/uv.lock` 锁定的全量直接与传递依赖（含 dev 工具 `pytest`/`ruff`）。其中 `certifi` 为 `MPL-2.0`（弱文件级许可，允许商用集成与双许可，不具备 GPL/AGPL 传染性）。

## 3. 前端与桌面端依赖

| 组件 | 版本 | 许可证 | 来源 | 修改状态 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `react` / `react-dom` | `19.x` | MIT | https://react.dev/ | 未修改 | `apps/web` 核心 UI 框架 |
| `@tanstack/react-query` | `5.x` | MIT | https://tanstack.com/query | 未修改 | 服务端查询缓存 |
| `lucide-react` | `0.468.x` | ISC | https://lucide.dev/ | 未修改 | UI 图标库 |
| `vite` / `@vitejs/plugin-react` | `6.x` / `4.x` | MIT | https://vite.dev/ | 未修改 | 构建工具（开发依赖） |
| `typescript` | `5.7.x` | Apache-2.0 | https://www.typescriptlang.org/ | 未修改 | 类型检查（开发依赖） |
| `tauri` / `tauri-build` | `2.x` | Apache-2.0 OR MIT | https://tauri.app/ | 未修改 | `apps/desktop` 桌面应用壳 |
| `serde` / `serde_json` / `rand` | `1.x` / `0.8.x` | Apache-2.0 OR MIT | https://crates.io/ | 未修改 | `apps/desktop` 序列化与安全随机数 |

## 4. 外部模型与服务

用户或自托管部署方自行配置的外部 LLM / Vision / Embedding / Reranker API 与 SMTP 服务，其数据隐私与服务条款由对应服务提供商和用户自行承担，不受 SuperWiki 许可证覆盖。
