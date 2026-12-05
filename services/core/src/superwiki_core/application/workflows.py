from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from superwiki_core.application.audit import record_audit
from superwiki_core.application.auth import ActorContext
from superwiki_core.application.errors import DomainServiceError
from superwiki_core.application.retrieval import unified_search
from superwiki_core.infrastructure.providers.embedding import EmbeddingProvider

PRESET_WORKFLOWS: dict[str, dict[str, Any]] = {
    "product_qa": {
        "name": "Product Q&A",
        "output_mode": "readonly_answer",
        "is_draft": False,
    },
    "product_description_draft": {
        "name": "Product Description Draft",
        "output_mode": "draft",
        "is_draft": True,
    },
    "customer_reply_draft": {
        "name": "Customer Reply Draft",
        "output_mode": "draft",
        "is_draft": True,
    },
    "quotation_prep": {
        "name": "Quotation Preparation Summary",
        "output_mode": "draft",
        "is_draft": True,
    },
}


async def run_preset_workflow(
    session: AsyncSession,
    *,
    actor: ActorContext,
    workflow_key: str,
    query: str,
    allowed_product_ids: set[uuid.UUID] | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    embedding_profile_key: str | None = None,
    top_k: int = 5,
    filters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute a v0.1 preset RAG workflow grounded strictly in published product knowledge."""
    spec = PRESET_WORKFLOWS.get(workflow_key)
    if spec is None:
        raise DomainServiceError(
            "WORKFLOW_NOT_FOUND",
            f"Unknown preset workflow '{workflow_key}'. Available: {sorted(PRESET_WORKFLOWS)}",
            status_code=404,
        )

    search_res = await unified_search(
        session,
        query=query,
        strategy="hybrid_default",
        top_k=top_k,
        allowed_product_ids=allowed_product_ids,
        embedding_provider=embedding_provider,
        embedding_profile_key=embedding_profile_key,
        filters=filters,
    )
    hits = search_res["items"]

    citations: list[dict[str, Any]] = []
    evidence_lines: list[str] = []
    evidence_gaps: list[dict[str, Any]] = []
    for hit in hits:
        citations.append(
            {
                "product_id": hit["product_id"],
                "product_version_id": hit["product_version_id"],
                "product_name": hit["display_name"],
                "model_code": hit["model_code"],
                "version_number": hit["version_number"],
                "matched_fields": hit["matched_fields"],
            }
        )
        evidence_gaps.extend(
            {"product_id": hit["product_id"], "product_version_id": hit["product_version_id"],
             "version_number": hit["version_number"], **gap}
            for gap in hit.get("evidence_gaps", [])
        )
        snippet = hit["matched_blocks"][0]["snippet"] if hit["matched_blocks"] else hit["display_name"]
        evidence_lines.append(f"- {hit['display_name']} ({hit['model_code'] or 'N/A'}): {snippet}")

    if not hits:
        output_text = (
            "知识库中未检索到与当前问题匹配的已发布产品依据，无法给出确定回答。"
            "请补充产品型号或转人工确认。"
        )
        answer_type = "refusal"
        evidence_gaps.append({"reason": "No matching published product evidence."})
    else:
        header = f"[{spec['name']}] 基于已发布产品知识生成"
        if spec["is_draft"]:
            header += "（草稿，需人工核对后在外部业务工具中使用）"
        output_text = header + "\n" + "\n".join(evidence_lines)
        answer_type = "factual"

    await record_audit(
        session,
        actor_type=actor.actor_type,
        credential_id=actor.credential_id,
        website_id=actor.website_id,
        channel_id=actor.channel_id,
        resource_type="rag_workflow",
        resource_id=workflow_key,
        action="run_preset_workflow",
        metadata={"hit_count": len(hits), "answer_type": answer_type},
    )

    return {
        "workflow_key": workflow_key,
        "output_mode": spec["output_mode"],
        "is_draft": spec["is_draft"],
        "answer_type": answer_type,
        "content": output_text,
        "citations": citations,
        "evidence_gaps": evidence_gaps,
    }
