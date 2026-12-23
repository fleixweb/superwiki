# 第三方依赖许可证清单 / Third-Party Licenses

最后更新 / Last updated: 2026-12-23

本文档列出 SuperWiki 使用的第三方软件依赖、运行时组件、前端/桌面端库及外部服务条款，所有第三方组件均保留其各自原版权与许可证。  
This document lists third-party software dependencies, runtime components, frontend/desktop libraries, and external services used by SuperWiki. All third-party components remain subject to their respective copyrights and licenses.

## 1. 运行时与基础组件 / Runtimes & Core Components

| 组件 / Component | 许可证 / License | 来源 / Source |
| --- | --- | --- |
| `PostgreSQL` | PostgreSQL License | https://www.postgresql.org/ |
| `pgvector` | PostgreSQL License | https://github.com/pgvector/pgvector |
| `python-build-standalone` | PSF-2.0 / BSD | https://github.com/astral-sh/python-build-standalone |
| `PDFium` | BSD-3-Clause / Apache-2.0 | https://pdfium.googlesource.com/pdfium/ |
| `IBM Granite Embedding R2` | Apache-2.0 | https://huggingface.co/ibm-granite/granite-embedding-97m-multilingual-r2 |
| `GTE Multilingual Reranker` | Apache-2.0 | https://huggingface.co/Alibaba-NLP/gte-multilingual-reranker-base |
| `Google SigLIP2` | Apache-2.0 | https://huggingface.co/google/siglip2-base-patch16-224 |
| `RapidOCR / PaddleOCR` | Apache-2.0 | https://github.com/RapidAI/RapidOCR |

## 2. Python 后端依赖 / Python Backend Dependencies

| 组件 / Package | 版本 / Version | 许可证 / License | 状态 / Status |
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
| `colorama` | `0.4.6` | BSD | 平台条件依赖，查 PyPI |
| `fastembed` | `0.8.1` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `filelock` | `4.5.1` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `flatbuffers` | `26.12.11` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `fsspec` | `2026.9.0` | BSD-3-Clause | 核对本机 wheel，另查二进制附属许可 |
| `hf-xet` | `1.8.2` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `httpx2-jsfetch` | `1.0` | BSD-3-Clause | 平台条件依赖，查 PyPI |
| `huggingface-hub` | `1.33.0` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `ijson` | `3.6.0` | BSD-3-Clause AND ISC | 核对本机 wheel，另查二进制附属许可 |
| `loguru` | `0.7.3` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `mmh3` | `5.3.2` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `numpy` | `2.5.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 核对本机 wheel，另查二进制附属许可 |
| `onnxruntime` | `1.32.0` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `opencv-python` | `5.1.0.95` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `protobuf` | `7.37.0` | BSD-3-Clause | 核对本机 wheel，另查二进制附属许可 |
| `py-rust-stemmers` | `0.1.8` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `pyclipper` | `1.4.0` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `pywin32` | `312` | PSF | 平台条件依赖，查 PyPI |
| `pyyaml` | `6.0.4` | MIT | 核对本机 wheel，另查二进制附属许可 |
| `rapidocr-onnxruntime` | `1.4.4` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `requests` | `2.34.2` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `shapely` | `2.2.0` | BSD-3-Clause | 核对本机 wheel，另查二进制附属许可 |
| `tokenizers` | `0.23.3` | Apache-2.0 | 核对本机 wheel，另查二进制附属许可 |
| `tqdm` | `4.70.1` | MPL-2.0 AND MIT | 核对本机 wheel，另查二进制附属许可 |
| `win32-setctime` | `1.2.1` | MIT | 平台条件依赖，查 PyPI |
| `zstandard` | `0.26.0` | BSD-3-Clause | 核对本机 wheel，另查二进制附属许可 |

表内版本来自 uv.lock，含平台条件包、可选 local-ai 和开发工具。ok 仅为原清单登记状态。交付时以实际安装文件为准。保留 FastEmbed 的 NOTICE，模型条款单独核对。ONNX Runtime 需随附其 [MIT 文本](https://github.com/microsoft/onnxruntime/blob/main/LICENSE)和第三方通知。MPL 文件需保留许可并告知对应源代码获取方式。

## 3. 前端与桌面端依赖 / Frontend & Desktop Dependencies

| 组件 / Component | 版本 / Version | 许可证 / License | 来源 / Source | 修改状态 / Modified | 备注 / Notes |
| --- | --- | --- | --- | --- | --- |
| `@xyflow/react` | 13.0.3 | MIT | https://github.com/xyflow/xyflow | No | Graph UI |
| `@dagrejs/dagre` | 3.1.4 | MIT | https://github.com/dagrejs/dagre | No | 保留 dagre.esm.js.LEGAL.txt |
| `react` / `react-dom` | `19.3.1` | MIT | https://react.dev/ | No / 未修改 | `apps/web` UI framework |
| `@tanstack/react-query` | `5.x` | MIT | https://tanstack.com/query | No / 未修改 | Server query cache |
| `lucide-react` | `0.468.x` | ISC | https://lucide.dev/ | No / 未修改 | UI icon set |
| `vite` / `@vitejs/plugin-react` | `6.x` / `4.x` | MIT | https://vite.dev/ | No / 未修改 | Build tool (dev) |
| `typescript` | `5.9.3` | Apache-2.0 | https://www.typescriptlang.org/ | No / 未修改 | Type checking (dev) |
| `tauri` / `tauri-build` | `2.x` | Apache-2.0 OR MIT | https://tauri.app/ | No / 未修改 | `apps/desktop` shell |
| `serde` / `serde_json` / `rand` | `1.x` / `0.8.x` | Apache-2.0 OR MIT | https://crates.io/ | No / 未修改 | `apps/desktop` runtime utilities |

## 4. 外部模型与服务 / External Models & Services

用户或部署方自行配置的外部 LLM / Vision / Embedding / Reranker API 与 SMTP 服务，其数据隐私与服务条款由对应服务提供商和用户自行承担，不受 SuperWiki 许可证覆盖。  
External LLM, Vision, Embedding, Reranker APIs, and SMTP services configured by users or deployment operators remain governed by their respective providers' terms and privacy policies, and are not covered by the SuperWiki license.
