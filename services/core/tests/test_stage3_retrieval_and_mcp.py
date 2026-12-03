from __future__ import annotations

import math

import pytest

from superwiki_core.api.mcp_server import mcp
from superwiki_core.application.indexing import tokenize_for_fts
from superwiki_core.infrastructure.providers.embedding import DeterministicHashEmbeddingProvider


def test_jieba_fts_tokenization_preserves_model_code() -> None:
    tokens = tokenize_for_fts("304不锈钢工业离心水泵 SW-3000X")
    assert "离心" in tokens
    assert "3000X" in tokens or "SW" in tokens


@pytest.mark.asyncio
async def test_deterministic_hash_embedding_normalization_and_similarity() -> None:
    provider = DeterministicHashEmbeddingProvider(dimensions=32)
    vecs = await provider.embed_texts(["304不锈钢工业离心水泵", "不锈钢离心水泵", "纯棉T恤短袖"])
    assert len(vecs) == 3
    assert all(len(v) == 32 for v in vecs)
    assert math.isclose(math.sqrt(sum(x * x for x in vecs[0])), 1.0, rel_tol=1e-5)

    sim_close = sum(a * b for a, b in zip(vecs[0], vecs[1], strict=True))
    sim_far = sum(a * b for a, b in zip(vecs[0], vecs[2], strict=True))
    assert sim_close > sim_far


@pytest.mark.asyncio
async def test_mcp_server_registers_contract_tools_without_self_publish() -> None:
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    expected = {
        "search_products",
        "get_product",
        "compare_products",
        "match_requirements",
        "run_workflow",
        "push_import_candidates",
        "create_proposal",
    }
    assert expected.issubset(tool_names)
    # Must never expose direct publish or outbound email tools to agents
    assert "publish_product_version" not in tool_names
    assert "send_sales_email" not in tool_names
