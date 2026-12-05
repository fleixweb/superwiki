from __future__ import annotations

import math
import re
from pathlib import Path

import pytest

from superwiki_core.api.mcp_server import mcp
from superwiki_core.application.indexing import tokenize_for_fts
from superwiki_core.config import Settings
from superwiki_core.infrastructure.providers.embedding import (
    DeterministicHashEmbeddingProvider,
    IdleReleasingLocalOnnxEmbeddingProvider,
    OpenAICompatibleEmbeddingProvider,
)
from superwiki_core.infrastructure.providers.selector import (
    get_embedding_settings_view,
    resolve_embedding_selection,
    update_embedding_settings,
)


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
        "list_fields",
        "create_custom_field",
        "upload_image_asset",
        "attach_product_image",
        "search_products",
        "get_product",
        "compare_products",
        "match_requirements",
        "run_workflow",
        "push_import_candidates",
        "create_proposal",
    }
    assert expected == tool_names
    settings_page = (Path(__file__).resolve().parents[3] /
                     "apps/web/src/pages/SettingsMcpPage.tsx").read_text(encoding="utf-8")
    tool_list = settings_page.split("const MCP_TOOL_LIST = [", 1)[1].split("];", 1)[0]
    listed_names = re.findall(r'name: "([a-z_]+)"', tool_list)
    assert len(listed_names) == len(tool_names) == 11
    assert set(listed_names) == tool_names
    # Must never expose direct publish or outbound email tools to agents
    assert "publish_product_version" not in tool_names
    assert "send_sales_email" not in tool_names


@pytest.mark.asyncio
async def test_idle_releasing_local_onnx_provider_lifecycle() -> None:
    class _FakeOnnxModel:
        def embed(self, texts: list[str]) -> list[list[float]]:
            return [[0.5, 0.5, 0.5, 0.5] for _ in texts]

    load_count = 0

    def _loader() -> _FakeOnnxModel:
        nonlocal load_count
        load_count += 1
        return _FakeOnnxModel()

    provider = IdleReleasingLocalOnnxEmbeddingProvider(
        dimensions=4,
        idle_ttl_seconds=180.0,
        loader=_loader,
    )
    assert provider.is_loaded is False

    vecs = await provider.embed_texts(["304 stainless steel pump"])
    assert len(vecs) == 1 and len(vecs[0]) == 4
    assert provider.is_loaded is True
    assert load_count == 1

    # Not idle yet -> stays loaded
    assert provider.release_if_idle(now=provider._last_used_monotonic + 30.0) is False
    assert provider.is_loaded is True

    # Exceeds idle TTL -> unloaded to free RAM on low-spec office PCs
    assert provider.release_if_idle(now=provider._last_used_monotonic + 200.0) is True
    assert provider.is_loaded is False


def test_embedding_dual_safeguard_selector() -> None:
    # Default zero-config: none (structured + jieba FTS + model substring)
    sel_default = resolve_embedding_selection(Settings(embedding_mode="auto"))
    assert sel_default.provider is None
    assert sel_default.provider_name == "none"

    # Local ONNX fallback enabled when no cloud key configured
    sel_local = resolve_embedding_selection(
        Settings(embedding_mode="auto", local_embedding_enabled=True)
    )
    assert isinstance(sel_local.provider, IdleReleasingLocalOnnxEmbeddingProvider)
    assert sel_local.provider_name == "local_onnx"

    # Cloud OpenAI-compatible takes precedence in auto mode when configured
    sel_cloud = resolve_embedding_selection(
        Settings(
            embedding_mode="auto",
            local_embedding_enabled=True,
            embedding_api_base="https://api.example.com/v1",
            embedding_api_key="sk-test",
            embedding_model="BAAI/bge-m3",
            embedding_dimensions=1024,
        )
    )
    assert isinstance(sel_cloud.provider, OpenAICompatibleEmbeddingProvider)
    assert sel_cloud.provider_name == "openai_compatible"

    # Explicit local_onnx mode forces offline even if cloud keys exist
    sel_forced_local = resolve_embedding_selection(
        Settings(
            embedding_mode="local_onnx",
            embedding_api_base="https://api.example.com/v1",
            embedding_api_key="sk-test",
        )
    )
    assert isinstance(sel_forced_local.provider, IdleReleasingLocalOnnxEmbeddingProvider)


def test_embedding_runtime_settings_persistence_and_masking(tmp_path: Path) -> None:
    cfg = Settings(storage_root=str(tmp_path), embedding_mode="auto")

    initial = get_embedding_settings_view(cfg)
    assert initial["active_provider"] == "none"
    assert initial["has_embedding_api_key"] is False

    updated = update_embedding_settings(
        {
            "embedding_mode": "auto",
            "embedding_api_base": "https://api.siliconflow.cn/v1",
            "embedding_api_key": "sk-1234567890abcdef",
            "embedding_model": "BAAI/bge-m3",
            "embedding_dimensions": 1024,
            "local_embedding_enabled": True,
        },
        cfg=cfg,
    )
    assert updated["active_provider"] == "openai_compatible"
    assert updated["has_embedding_api_key"] is True
    assert updated["embedding_api_key_masked"] == "sk-1****cdef"
    assert (tmp_path / "runtime_settings.json").is_file()

    # Empty api_key update keeps existing key intact
    kept = update_embedding_settings({"embedding_api_key": "", "local_embedding_idle_ttl_seconds": 120.0}, cfg=cfg)
    assert kept["has_embedding_api_key"] is True
    assert kept["local_embedding_idle_ttl_seconds"] == 120.0

    # Explicit clear falls back to local_onnx in auto mode
    cleared = update_embedding_settings({}, clear_embedding_api_key=True, cfg=cfg)
    assert cleared["has_embedding_api_key"] is False
    assert cleared["active_provider"] == "local_onnx"


def test_image_gallery_field_validation_and_mime_detection() -> None:
    from superwiki_core.application.assets import _detect_image_mime
    from superwiki_core.domain.enums import FieldValueType
    from superwiki_core.domain.fields import validate_and_normalize_value

    assert _detect_image_mime("photo.png", b"\x89PNG\r\n\x1a\n1234") == "image/png"
    assert _detect_image_mime("photo.webp", b"RIFF0000WEBP") == "image/webp"

    norm = validate_and_normalize_value(
        value_type=FieldValueType.IMAGE,
        raw_value={
            "asset_id": "11111111-1111-1111-1111-111111111111",
            "items": [
                {"asset_id": "11111111-1111-1111-1111-111111111111", "role": "retouched_main"},
                {"asset_id": "22222222-2222-2222-2222-222222222222", "role": "catalog_card"},
            ],
        },
    )
    assert norm.structured_value is not None
    assert len(norm.structured_value["items"]) == 2


@pytest.mark.parametrize(
    ("environment", "release"),
    [
        ({"WSL_DISTRO_NAME": "DemoLinux"}, "6.1.0"),
        ({"WSL_INTEROP": "/run/demo-interop"}, "6.1.0"),
        ({}, "5.15.0-Microsoft-standard-WSL2"),
    ],
)
def test_windows_image_path_is_mapped_only_on_wsl(
    monkeypatch: pytest.MonkeyPatch, environment: dict[str, str], release: str
) -> None:
    from types import SimpleNamespace

    from superwiki_core.application import assets

    monkeypatch.setattr(assets, "os", SimpleNamespace(name="posix", environ=environment))
    monkeypatch.setattr(assets, "platform", SimpleNamespace(release=lambda: release))

    assert assets.resolve_local_file_path('"C:\\demo\\sample.png"') == Path(
        "/mnt/c/demo/sample.png"
    ).resolve()


@pytest.mark.parametrize("release", ["6.1.0-generic", "24.0.0-Darwin"])
def test_windows_image_path_is_rejected_on_non_wsl_posix(
    monkeypatch: pytest.MonkeyPatch, release: str
) -> None:
    from types import SimpleNamespace

    from superwiki_core.application import assets
    from superwiki_core.application.errors import DomainServiceError

    monkeypatch.setattr(assets, "os", SimpleNamespace(name="posix", environ={}))
    monkeypatch.setattr(assets, "platform", SimpleNamespace(release=lambda: release))

    with pytest.raises(DomainServiceError) as exc_info:
        assets.resolve_local_file_path(r"C:\demo\sample.png")
    assert exc_info.value.code == "ASSET_FILE_NOT_FOUND"
    assert exc_info.value.status_code == 404
    assert "Windows or WSL" in exc_info.value.message


def test_windows_image_path_is_preserved_on_native_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock

    from superwiki_core.application import assets

    # Simulate native Path resolution without changing the host's pathlib platform.
    native_path = Mock(spec=Path)
    native_path.expanduser.return_value.resolve.return_value = native_path
    path_factory = Mock(return_value=native_path)
    monkeypatch.setattr(assets, "os", SimpleNamespace(name="nt", environ={}))
    monkeypatch.setattr(assets, "Path", path_factory)

    assert assets.resolve_local_file_path('"C:\\demo\\sample.png"') is native_path
    path_factory.assert_called_once_with(r"C:\demo\sample.png")


def test_posix_image_paths_still_resolve_locally(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from types import SimpleNamespace

    from superwiki_core.application import assets

    monkeypatch.setattr(assets, "os", SimpleNamespace(name="posix", environ={}))
    monkeypatch.chdir(tmp_path)
    assert assets.resolve_local_file_path("'sample.png'") == tmp_path / "sample.png"
    assert assets.resolve_local_file_path(str(tmp_path / "sample.png")) == tmp_path / "sample.png"
    assert assets.resolve_local_file_path("~/sample.png") == Path.home() / "sample.png"


def test_external_visibility_filtering_strips_internal_fields_and_catalog_cards() -> None:
    from superwiki_core.application.products import _filter_external_images
    from superwiki_core.application.retrieval import _sanitize_snippet_for_external

    filtered = _filter_external_images(
        {
            "asset_id": "a1",
            "items": [
                {"asset_id": "a1", "role": "catalog_card", "visibility": "internal_only"},
                {"asset_id": "a2", "role": "retouched_main", "visibility": "public"},
            ],
        }
    )
    assert filtered is not None
    assert filtered["asset_id"] == "a2"
    assert len(filtered["items"]) == 1

    raw_snippet = (
        "V100 工业控制阀 | ACME-V100\n品牌: AcmeWorks\n型号: ACME-V100\n品类: 工业控制阀"
    )
    sanitized = _sanitize_snippet_for_external(
        raw_snippet,
        internal_labels={"品牌", "型号"},
        hidden_model_code="ACME-V100",
    )
    assert "AcmeWorks" not in sanitized
    assert "ACME-V100" not in sanitized
    assert "工业控制阀" in sanitized


def test_batch_candidate_anomaly_audit() -> None:
    from superwiki_core.application.importing import audit_candidate_batch

    batch = [
        {"display_name": "Gen 100", "model_code": "G-100", "fields": [{"field_key": "weight", "value": 1200}]},
        {"display_name": "Gen 150", "model_code": "G-150", "fields": [{"field_key": "weight", "value": 1500}]},
        {"display_name": "Gen 200", "model_code": "G-200", "fields": [{"field_key": "weight", "value": 1800}]},
        {"display_name": "Gen 250", "model_code": "G-250", "fields": [{"field_key": "weight", "value": 2100}]},
        {"display_name": "Gen 300", "model_code": "G-300", "fields": [{"field_key": "weight", "value": 23060}]},
        {
            "display_name": "Gen 100",
            "model_code": "G-100",
            "confidence": 0.6,
            "fields": [{"field_key": "spec_range", "value": {"min": 230, "max": 220}}],
        },
    ]
    warnings = audit_candidate_batch(batch)
    assert 4 in warnings
    assert any(w["code"] == "NUMERIC_OUTLIER" for w in warnings[4])
    assert 5 in warnings
    codes_5 = {w["code"] for w in warnings[5]}
    assert {"DUPLICATE_IN_BATCH", "LOW_CONFIDENCE", "INVALID_RANGE"}.issubset(codes_5)


def test_spreadsheet_numeric_and_unit_parsing_and_header_sync() -> None:
    from types import SimpleNamespace

    from superwiki_core.application.products import sync_version_header_from_fields
    from superwiki_core.infrastructure.parsers.spreadsheet import parse_csv_bytes

    csv_data = "产品名,型号,重量(g),MOQ\n不锈钢阀,V-100,1250,50\n齿轮泵,P-200,3.5 kg,10\n".encode()
    cands = parse_csv_bytes(csv_data, "parts.csv")
    assert len(cands) == 2

    f0 = {f.field_key: f for f in cands[0].fields}
    assert f0["weight"].value == 1250
    assert f0["weight"].unit == "g"
    assert f0["moq"].value == 50

    f1 = {f.field_key: f for f in cands[1].fields}
    assert f1["weight"].value == 3.5
    assert f1["weight"].unit == "kg"
    assert f1["moq"].value == 10

    ver = SimpleNamespace(display_name="Old Name", model_code="OLD-1")
    sync_version_header_from_fields(
        ver,  # type: ignore[arg-type]
        [
            {"field_key": "product_name", "value": "New Name"},
            {"field_key": "model_code", "value": "NEW-2"},
        ],
    )
    assert ver.display_name == "New Name"
    assert ver.model_code == "NEW-2"


def test_batch_outlier_audit_normalizes_units_and_agent_read_scope() -> None:
    from superwiki_core.api.agent import _require_read_scope
    from superwiki_core.application.auth import ActorContext
    from superwiki_core.application.errors import DomainServiceError
    from superwiki_core.application.importing import audit_candidate_batch

    # 1 kg == 1000 g: must NOT be falsely flagged as numeric outlier
    unit_batch = [
        {"display_name": f"P-{i}", "model_code": f"M-{i}", "fields": [{"field_key": "weight", "value": 1.0, "unit": "kg"}]}
        for i in range(5)
    ]
    unit_batch.append(
        {"display_name": "P-5", "model_code": "M-5", "fields": [{"field_key": "weight", "value": 1000, "unit": "g"}]}
    )
    assert audit_candidate_batch(unit_batch) == {}

    # Agent without read_products scope must be rejected
    no_read = ActorContext(actor_type="agent", allowed_scopes={"actions": ["propose_changes"]})
    with pytest.raises(DomainServiceError) as exc_info:
        _require_read_scope(no_read)
    assert exc_info.value.code == "SCOPE_DENIED"
