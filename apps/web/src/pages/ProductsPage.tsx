import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  ChevronRight,
  Eye,
  ImagePlus,
  Lock,
  Plus,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  api,
  type FieldDefinitionItem,
  type ImageAssetRef,
  type ProductDetailFieldValue,
} from "../api/client";
import { AuthImage } from "../components/AuthImage";

const GROUP_ORDER: Array<{ key: string; title: string }> = [
  { key: "identity", title: "产品身份" },
  { key: "attributes", title: "产品属性" },
  { key: "specs_performance", title: "参数与性能" },
  { key: "commercial", title: "商务条件" },
  { key: "compliance_market", title: "合规与市场" },
  { key: "packaging_logistics", title: "包装与物流" },
  { key: "sales_knowledge", title: "销售知识" },
  { key: "other", title: "扩展字段" },
];

function extractImagesFromField(fv?: ProductDetailFieldValue): ImageAssetRef[] {
  if (!fv || !fv.value || typeof fv.value !== "object") return [];
  const raw = fv.value as Record<string, unknown>;
  if (Array.isArray(raw.items)) {
    return raw.items.filter(
      (it): it is ImageAssetRef => Boolean(it && typeof it === "object" && "asset_id" in it),
    );
  }
  if ("asset_id" in raw && "url" in raw) {
    return [raw as unknown as ImageAssetRef];
  }
  return [];
}

function formatFieldValue(fv: ProductDetailFieldValue): string {
  const val = fv.value;
  if (val === null || val === undefined || val === "") return "-";
  if (typeof val === "number") {
    return fv.unit ? `${val} ${fv.unit}` : String(val);
  }
  if (typeof val === "boolean") {
    return val ? "是" : "否";
  }
  if (typeof val === "string") {
    return fv.unit && !val.endsWith(fv.unit) ? `${val} ${fv.unit}` : val;
  }
  if (Array.isArray(val)) {
    return val
      .map((item) => (typeof item === "object" && item !== null ? JSON.stringify(item) : String(item)))
      .join(" · ");
  }
  if (typeof val === "object") {
    const obj = val as Record<string, unknown>;
    if ("min" in obj && "max" in obj) {
      const unit = (obj.unit as string | undefined) || fv.unit || "";
      return `${obj.min} ~ ${obj.max}${unit ? ` ${unit}` : ""}`;
    }
    if ("length" in obj || "width" in obj || "height" in obj) {
      const parts = [obj.length, obj.width, obj.height].filter((x) => x !== undefined && x !== null);
      const unit = (obj.unit as string | undefined) || fv.unit || "";
      return `${parts.join(" × ")}${unit ? ` ${unit}` : ""}`;
    }
    return Object.entries(obj)
      .filter(([, v]) => v !== null && v !== undefined && v !== "")
      .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`)
      .join(" / ");
  }
  return String(val);
}

export function ProductsPage() {
  const queryClient = useQueryClient();
  const { data: products = [], isLoading, error } = useQuery({
    queryKey: ["products"],
    queryFn: api.listProducts,
  });
  const { data: fieldCatalog = [] } = useQuery({
    queryKey: ["fields"],
    queryFn: api.listFields,
  });

  const [searchText, setSearchText] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "published" | "draft">("all");
  const [createOpen, setCreateOpen] = useState(false);

  const [displayName, setDisplayName] = useState("");
  const [modelCode, setModelCode] = useState("");
  const [material, setMaterial] = useState("");
  const [weight, setWeight] = useState("");
  const [weightUnit, setWeightUnit] = useState("kg");

  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [audience, setAudience] = useState<"internal" | "external">("internal");
  const [previewImg, setPreviewImg] = useState<ImageAssetRef | null>(null);

  const fieldMetaMap = useMemo(() => {
    const map = new Map<string, FieldDefinitionItem>();
    for (const f of fieldCatalog) {
      map.set(f.field_key, f);
    }
    return map;
  }, [fieldCatalog]);

  const filteredProducts = useMemo(() => {
    const kw = searchText.trim().toLowerCase();
    return products.filter((p) => {
      if (statusFilter === "published" && p.latest_status !== "published") return false;
      if (statusFilter === "draft" && p.latest_status !== "draft") return false;
      if (!kw) return true;
      return (
        p.display_name.toLowerCase().includes(kw) ||
        (p.model_code || "").toLowerCase().includes(kw) ||
        (p.product_code || "").toLowerCase().includes(kw)
      );
    });
  }, [products, searchText, statusFilter]);

  const detailQuery = useQuery({
    queryKey: ["product-detail", selectedProductId, audience],
    queryFn: () => api.getProductDetail(selectedProductId!, audience),
    enabled: Boolean(selectedProductId),
  });

  const createMutation = useMutation({
    mutationFn: api.createProduct,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["products"] });
      setDisplayName("");
      setModelCode("");
      setMaterial("");
      setWeight("");
      setCreateOpen(false);
    },
  });

  const publishMutation = useMutation({
    mutationFn: ({ pid, vid }: { pid: string; vid: string }) => api.publishVersion(pid, vid),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["products"] });
      if (selectedProductId) {
        queryClient.invalidateQueries({ queryKey: ["product-detail", selectedProductId] });
      }
    },
  });

  const uploadImgMutation = useMutation({
    mutationFn: ({ pid, file }: { pid: string; file: File }) => api.uploadProductImage(pid, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["products"] });
      if (selectedProductId) {
        queryClient.invalidateQueries({ queryKey: ["product-detail", selectedProductId] });
      }
    },
  });

  const handleCreate = () => {
    const fields: Array<Record<string, unknown>> = [];
    if (material.trim()) fields.push({ field_key: "material", value: material.trim() });
    if (weight.trim()) {
      fields.push({ field_key: "weight", value: Number(weight), unit: weightUnit });
    }
    createMutation.mutate({
      display_name: displayName.trim(),
      model_code: modelCode.trim() || null,
      fields,
    });
  };

  const detail = detailQuery.data;
  const internalKeySet = useMemo(
    () => new Set(detail?.internal_only_keys || []),
    [detail?.internal_only_keys],
  );

  const groupedProperties = useMemo(() => {
    if (!detail) return [];
    const buckets = new Map<
      string,
      Array<{ key: string; label: string; valueText: string; isInternal: boolean }>
    >();
    const snapshotFields = detail.schema_snapshot?.fields || {};

    for (const [key, fv] of Object.entries(detail.fields || {})) {
      if (key === "images") continue;
      const meta = fieldMetaMap.get(key);
      const snap = snapshotFields[key];
      const groupKey = meta?.group_key || snap?.group_key || "other";
      const label =
        meta?.label_i18n?.zh ||
        meta?.label_i18n?.["zh-CN"] ||
        snap?.label_i18n?.zh ||
        snap?.label_i18n?.["zh-CN"] ||
        meta?.label_i18n?.en ||
        key;
      const valueText = formatFieldValue(fv);
      if (valueText === "-") continue;
      const list = buckets.get(groupKey) || [];
      list.push({
        key,
        label,
        valueText,
        isInternal: internalKeySet.has(key),
      });
      buckets.set(groupKey, list);
    }

    return GROUP_ORDER.filter((g) => (buckets.get(g.key)?.length || 0) > 0).map((g) => ({
      ...g,
      rows: buckets.get(g.key) || [],
    }));
  }, [detail, fieldMetaMap, internalKeySet]);

  const detailImages = useMemo(
    () => extractImagesFromField(detail?.fields?.images),
    [detail?.fields?.images],
  );

  const publishedCount = products.filter((p) => p.latest_status === "published").length;
  const draftCount = products.filter((p) => p.latest_status === "draft").length;

  return (
    <div>
      {/* Edge-to-edge Linear toolbar */}
      <div className="workspace-bar">
        <div className="row-flex" style={{ gap: 10 }}>
          <div className="input-icon-wrap">
            <Search size={13} />
            <input
              className="input"
              style={{ width: 250 }}
              placeholder="搜索产品名称或型号..."
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
            />
          </div>

          <div className="segmented" role="tablist" aria-label="状态筛选">
            <button
              type="button"
              className={`seg-btn ${statusFilter === "all" ? "active" : ""}`}
              onClick={() => setStatusFilter("all")}
            >
              全部 {isLoading ? "—" : products.length}
            </button>
            <button
              type="button"
              className={`seg-btn ${statusFilter === "published" ? "active" : ""}`}
              onClick={() => setStatusFilter("published")}
            >
              已发布 {isLoading ? "—" : publishedCount}
            </button>
            <button
              type="button"
              className={`seg-btn ${statusFilter === "draft" ? "active" : ""}`}
              onClick={() => setStatusFilter("draft")}
            >
              草稿 {isLoading ? "—" : draftCount}
            </button>
          </div>
        </div>

        <button
          type="button"
          className="btn btn-primary"
          onClick={() => setCreateOpen((v) => !v)}
        >
          <Plus size={13} /> 新建产品
        </button>
      </div>

      {createOpen && (
        <div className="card" style={{ background: "var(--surface)" }}>
          <div className="row-flex" style={{ gap: 8 }}>
            <input
              className="input"
              style={{ width: 200 }}
              placeholder="产品名称（必填）"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
            <input
              className="input"
              style={{ width: 150 }}
              placeholder="型号（如 SW-3000X）"
              value={modelCode}
              onChange={(e) => setModelCode(e.target.value)}
            />
            <input
              className="input"
              style={{ width: 150 }}
              placeholder="材质（如 304不锈钢）"
              value={material}
              onChange={(e) => setMaterial(e.target.value)}
            />
            <input
              className="input"
              style={{ width: 96 }}
              type="number"
              placeholder="重量"
              value={weight}
              onChange={(e) => setWeight(e.target.value)}
            />
            <select
              className="select"
              value={weightUnit}
              onChange={(e) => setWeightUnit(e.target.value)}
            >
              <option value="kg">kg</option>
              <option value="g">g</option>
              <option value="lb">lb</option>
            </select>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!displayName.trim() || createMutation.isPending}
              onClick={handleCreate}
            >
              保存草稿
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => setCreateOpen(false)}
            >
              取消
            </button>
          </div>
          {createMutation.isError && (
            <div className="badge badge-red" style={{ marginTop: 10 }}>
              {(createMutation.error as Error).message}
            </div>
          )}
        </div>
      )}

      {/* Edge-to-edge Product Table (skeleton rows inside tbody, no gap above thead) */}
      <div style={{ width: "100%", overflowX: "auto" }}>
        {error && (
          <div style={{ padding: "10px 20px", borderBottom: "1px solid var(--border)" }}>
            <span className="badge badge-red">{(error as Error).message}</span>
          </div>
        )}
        {uploadImgMutation.isError && (
          <div style={{ padding: "10px 20px", borderBottom: "1px solid var(--border)" }}>
            <span className="badge badge-red">
              上传图片失败：{(uploadImgMutation.error as Error).message}
            </span>
          </div>
        )}

        <table className="table" style={{ tableLayout: "fixed" }}>
          <colgroup>
            <col style={{ width: 68 }} />
            <col style={{ width: "42%" }} />
            <col style={{ width: 170 }} />
            <col style={{ width: 76 }} />
            <col style={{ width: 96 }} />
            <col style={{ width: 112 }} />
            <col style={{ width: 176 }} />
          </colgroup>
          <thead>
            <tr>
              <th style={{ paddingLeft: 20 }}>图片</th>
              <th>产品名称</th>
              <th>公开型号</th>
              <th>版本</th>
              <th>状态</th>
              <th>更新日期</th>
              <th style={{ textAlign: "right", paddingRight: 20 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {isLoading &&
              Array.from({ length: 6 }).map((_, idx) => (
                <tr key={`skeleton-${idx}`}>
                  <td style={{ paddingLeft: 20 }}>
                    <span className="skeleton-bar" style={{ width: 36, height: 36, borderRadius: 6 }} />
                  </td>
                  <td>
                    <span className="skeleton-bar" style={{ width: `${55 + (idx % 3) * 14}%` }} />
                  </td>
                  <td>
                    <span className="skeleton-bar" style={{ width: 92 }} />
                  </td>
                  <td>
                    <span className="skeleton-bar" style={{ width: 32 }} />
                  </td>
                  <td>
                    <span className="skeleton-bar" style={{ width: 52 }} />
                  </td>
                  <td>
                    <span className="skeleton-bar" style={{ width: 72 }} />
                  </td>
                  <td style={{ textAlign: "right", paddingRight: 20 }}>
                    <span className="skeleton-bar" style={{ width: 80 }} />
                  </td>
                </tr>
              ))}
            {!isLoading &&
              filteredProducts.map((p) => {
                const imgs = p.images || [];
                const isSelected = selectedProductId === p.product_id;
                return (
                  <tr
                    key={p.product_id}
                    className={`clickable-row ${isSelected ? "selected-row" : ""}`}
                    onClick={() => {
                      setSelectedProductId(p.product_id);
                      setAudience("internal");
                    }}
                  >
                    <td style={{ paddingLeft: 20 }} onClick={(e) => e.stopPropagation()}>
                      <div className="row-flex" style={{ gap: 4 }}>
                        {imgs.length > 0 ? (
                          <AuthImage
                            src={imgs[0].url}
                            alt={imgs[0].caption || p.display_name}
                            title="点击查看大图"
                            onClick={() => setPreviewImg(imgs[0])}
                            style={{
                              width: 36,
                              height: 36,
                              objectFit: "contain",
                              background: "rgba(255, 255, 255, 0.94)",
                              border: "1px solid var(--border)",
                              borderRadius: 5,
                              cursor: "pointer",
                            }}
                          />
                        ) : (
                          <div
                            style={{
                              width: 36,
                              height: 36,
                              borderRadius: 5,
                              border: "1px dashed var(--border-strong)",
                              background: "var(--surface-2)",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              color: "var(--placeholder)",
                              fontSize: 10,
                            }}
                          >
                            无图
                          </div>
                        )}
                      </div>
                    </td>
                    <td style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      <span style={{ fontWeight: 550, color: "var(--text)" }} title={p.display_name}>
                        {p.display_name}
                      </span>
                    </td>
                    <td style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {p.model_code ? (
                        <span className="mono-chip">{p.model_code}</span>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td>
                      <span className="mono-chip">v{p.latest_version_number}</span>
                    </td>
                    <td>
                      <span className="status-dot-label">
                        <span
                          className={`dot ${
                            p.latest_status === "published" ? "dot-green" : "dot-amber"
                          }`}
                        />
                        {p.latest_status === "published" ? "已发布" : "草稿"}
                      </span>
                    </td>
                    <td className="muted">{new Date(p.updated_at).toLocaleDateString()}</td>
                    <td
                      style={{ textAlign: "right", paddingRight: 20 }}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="row-flex" style={{ justifyContent: "flex-end", gap: 4 }}>
                        {p.latest_status === "draft" && p.latest_version_id && (
                          <button
                            type="button"
                            className="btn btn-sm btn-primary"
                            disabled={publishMutation.isPending}
                            onClick={() =>
                              publishMutation.mutate({ pid: p.product_id, vid: p.latest_version_id! })
                            }
                          >
                            <CheckCircle2 size={12} /> 发布
                          </button>
                        )}
                        <label className="btn btn-sm btn-ghost" style={{ cursor: "pointer" }}>
                          <ImagePlus size={12} /> 传图
                          <input
                            type="file"
                            accept="image/png,image/jpeg,image/webp,image/gif"
                            style={{ display: "none" }}
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f) uploadImgMutation.mutate({ pid: p.product_id, file: f });
                              e.currentTarget.value = "";
                            }}
                          />
                        </label>
                        <button
                          type="button"
                          className="btn btn-sm btn-ghost"
                          onClick={() => {
                            setSelectedProductId(p.product_id);
                            setAudience("internal");
                          }}
                        >
                          详情 <ChevronRight size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            {!isLoading && filteredProducts.length === 0 && (
              <tr>
                <td colSpan={7} className="muted" style={{ padding: 32, textAlign: "center" }}>
                  没有匹配的产品记录。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Slide-over Product Detail Sheet */}
      {selectedProductId && (
        <div className="drawer-backdrop" onClick={() => setSelectedProductId(null)}>
          <div className="drawer-panel" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-header">
              <div className="row-flex" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
                <div style={{ minWidth: 0 }}>
                  <div className="row-flex" style={{ gap: 8, marginBottom: 4 }}>
                    <h3 style={{ margin: 0, fontSize: 17, fontWeight: 650, letterSpacing: "-0.02em" }}>
                      {detail?.display_name || "加载产品详情..."}
                    </h3>
                  </div>
                  <div className="row-flex" style={{ gap: 8 }}>
                    {detail?.model_code && <span className="mono-chip">{detail.model_code}</span>}
                    {detail && <span className="mono-chip">v{detail.version_number}</span>}
                    {detail && (
                      <span className="status-dot-label">
                        <span
                          className={`dot ${
                            detail.status === "published" ? "dot-green" : "dot-amber"
                          }`}
                        />
                        {detail.status === "published" ? "正式版本" : "草稿版本"}
                      </span>
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  aria-label="关闭详情"
                  onClick={() => setSelectedProductId(null)}
                >
                  <X size={16} />
                </button>
              </div>

              {/* Audience Switcher */}
              <div className="row-flex" style={{ justifyContent: "space-between" }}>
                <div className="segmented" role="tablist" aria-label="视角切换">
                  <button
                    type="button"
                    className={`seg-btn ${audience === "internal" ? "active" : ""}`}
                    onClick={() => setAudience("internal")}
                  >
                    <Eye size={13} /> 内部视角（全量）
                  </button>
                  <button
                    type="button"
                    className={`seg-btn ${audience === "external" ? "active" : ""}`}
                    onClick={() => setAudience("external")}
                  >
                    <ShieldCheck size={13} /> 客户视角（防跳单预览）
                  </button>
                </div>

                {detail?.status === "draft" && (
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    disabled={publishMutation.isPending}
                    onClick={() =>
                      publishMutation.mutate({ pid: detail.product_id, vid: detail.version_id })
                    }
                  >
                    <CheckCircle2 size={13} /> 确认发布正式版
                  </button>
                )}
              </div>
            </div>

            <div className="drawer-body">
              {detailQuery.isLoading && <div className="muted">正在加载产品属性表...</div>}
              {detailQuery.isError && (
                <div className="badge badge-red">{(detailQuery.error as Error).message}</div>
              )}

              {detail && (
                <>
                  {audience === "external" && (
                    <div className="alert-banner" style={{ marginBottom: 18 }}>
                      <ShieldCheck size={15} style={{ flexShrink: 0, marginTop: 2 }} />
                      <div>
                        <strong>客户视角防跳单预览已开启</strong>：所有标记为「仅内部」的字段（如供应商名、底价、原厂型号、未脱敏画册原页
                        <span className="mono-chip" style={{ margin: "0 4px" }}>
                          catalog_card
                        </span>
                        ）均已在后端物理剥离，对外 AI 客服与外贸客户仅可见下方内容。
                      </div>
                    </div>
                  )}

                  {/* Image Gallery */}
                  <div className="prop-group">
                    <div className="prop-group-title">
                      <span>产品图库 ({detailImages.length})</span>
                      <label className="btn btn-sm" style={{ cursor: "pointer" }}>
                        <ImagePlus size={12} /> 添加图片
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp,image/gif"
                          style={{ display: "none" }}
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) uploadImgMutation.mutate({ pid: detail.product_id, file: f });
                            e.currentTarget.value = "";
                          }}
                        />
                      </label>
                    </div>
                    {detailImages.length > 0 ? (
                      <div className="row-flex" style={{ gap: 10 }}>
                        {detailImages.map((img) => {
                          const isInternalImg = img.role === "catalog_card";
                          return (
                            <div
                              key={img.asset_id}
                              style={{
                                border: "1px solid var(--border)",
                                borderRadius: 8,
                                padding: 6,
                                background: "var(--surface-2)",
                                width: 112,
                              }}
                            >
                              <AuthImage
                                src={img.url}
                                alt={img.caption || detail.display_name}
                                onClick={() => setPreviewImg(img)}
                                style={{
                                  width: "100%",
                                  height: 82,
                                  objectFit: "contain",
                                  background: "rgba(255, 255, 255, 0.94)",
                                  borderRadius: 5,
                                  cursor: "pointer",
                                }}
                              />
                              <div
                                className="muted"
                                style={{
                                  marginTop: 5,
                                  fontSize: 11,
                                  display: "flex",
                                  alignItems: "center",
                                  justifyContent: "space-between",
                                  gap: 4,
                                }}
                              >
                                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                                  {img.role === "catalog_card" ? "画册原页" : "商品主图"}
                                </span>
                                {isInternalImg && <Lock size={11} aria-label="仅内部可见" />}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="muted" style={{ padding: "8px 0" }}>
                        {audience === "external"
                          ? "当前无可对外展示的商品主图（画册原页已自动隐藏）。"
                          : "暂无图片，可点击右上角「添加图片」或通过 MCP 上传。"}
                      </div>
                    )}
                  </div>

                  {/* Continuous Property Sheet */}
                  {groupedProperties.map((group) => (
                    <div key={group.key} className="prop-group">
                      <h4 className="prop-group-title">{group.title}</h4>
                      <div className="prop-sheet">
                        {group.rows.map((row) => (
                          <div key={row.key} className="prop-row">
                            <div className="prop-key">
                              <span>{row.label}</span>
                              {row.isInternal && (
                                <span className="badge" title="仅内部可见，对外检索自动隐藏">
                                  <Lock size={10} /> 内部
                                </span>
                              )}
                            </div>
                            <div className="prop-val">{row.valueText}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}

                  {groupedProperties.length === 0 && (
                    <div className="muted" style={{ padding: "12px 0" }}>
                      暂无已填写的结构化字段。
                    </div>
                  )}

                  {/* Version History */}
                  <div className="prop-group" style={{ marginTop: 28 }}>
                    <h4 className="prop-group-title">版本记录 ({detail.versions.length})</h4>
                    <div className="prop-sheet">
                      {detail.versions.map((v) => (
                        <div key={v.version_id} className="prop-row">
                          <div className="prop-key">
                            <span className="mono-chip">v{v.version_number}</span>
                            <span className="status-dot-label">
                              <span
                                className={`dot ${v.status === "published" ? "dot-green" : "dot-amber"}`}
                              />
                              {v.status === "published" ? "已发布" : "草稿"}
                            </span>
                          </div>
                          <div className="prop-val muted">
                            {v.published_at
                              ? `发布于 ${new Date(v.published_at).toLocaleString()}`
                              : "未发布草稿"}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Lightbox */}
      {previewImg && (
        <div
          onClick={() => setPreviewImg(null)}
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(9, 9, 11, 0.72)",
            backdropFilter: "blur(3px)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: 24,
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              background: "var(--surface)",
              borderRadius: 12,
              border: "1px solid var(--border-strong)",
              padding: 16,
              maxWidth: "85vw",
              maxHeight: "88vh",
              display: "flex",
              flexDirection: "column",
              gap: 10,
              boxShadow: "var(--shadow-md)",
            }}
          >
            <div className="row-flex" style={{ justifyContent: "space-between" }}>
              <div className="row-flex">
                <strong>{previewImg.caption || previewImg.filename || previewImg.asset_id}</strong>
                {previewImg.role && <span className="mono-chip">{previewImg.role}</span>}
              </div>
              <button type="button" className="btn btn-sm" onClick={() => setPreviewImg(null)}>
                <X size={14} /> 关闭
              </button>
            </div>
            <AuthImage
              src={previewImg.url}
              alt={previewImg.caption || "preview"}
              style={{ maxWidth: "80vw", maxHeight: "75vh", objectFit: "contain", borderRadius: 6 }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
