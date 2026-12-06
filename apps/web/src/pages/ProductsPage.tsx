import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Eye,
  ImagePlus,
  Lock,
  Plus,
  Search,
  SlidersHorizontal,
  Upload,
} from "lucide-react";
import { api, type ImageAssetRef } from "../api/client";
import { AuthImage } from "../components/AuthImage";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "../components/ui/dialog";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "../components/ui/popover";
import {
  PageActions,
  PageHeading,
  useWorkspace,
} from "../components/Workspace";
import {
  EmptyState,
  ErrorNotice,
  LoadingRows,
  Status,
  ValueText,
} from "../components/Feedback";
import { ImageLightbox } from "../components/ImageLightbox";
import {
  displayValue,
  extractImages,
  FIELD_GROUPS,
  formatDate,
  statusLabel,
} from "../lib/presentation";

type ExtraField = { key: string; value: string; unit: string };
export function ProductsPage({
  productId,
  onProductChange,
  onProductLabelChange,
}: {
  productId?: string;
  onProductChange: (id?: string) => void;
  onProductLabelChange?: (value: { productId?: string; label: string }) => void;
}) {
  const queryClient = useQueryClient();
  const { navigate } = useWorkspace();
  const productsQuery = useQuery({
    queryKey: ["products"],
    queryFn: api.listProducts,
  });
  const fieldsQuery = useQuery({
    queryKey: ["fields"],
    queryFn: api.listFields,
  });
  const products = productsQuery.data || [];
  const fields = fieldsQuery.data || [];
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(() =>
    window.innerWidth <= 1050 ? 4 : 6,
  );
  const [selected, setSelected] = useState<string[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [batchOpen, setBatchOpen] = useState(false);
  const [audience, setAudience] = useState<"internal" | "external">("internal");
  const [detailTab, setDetailTab] = useState("fields");
  const [showEmptyGroups, setShowEmptyGroups] = useState(false);
  const [name, setName] = useState("");
  const [model, setModel] = useState("");
  const [extraFields, setExtraFields] = useState<ExtraField[]>([]);
  const [formError, setFormError] = useState("");
  const [preview, setPreview] = useState<ImageAssetRef | null>(null);
  const detailQuery = useQuery({
    queryKey: ["product-detail", productId, audience],
    queryFn: () => api.getProductDetail(productId!, audience),
    enabled: !!productId,
  });
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["products"] });
    void queryClient.invalidateQueries({ queryKey: ["product-detail"] });
  };
  const create = useMutation({
    mutationFn: api.createProduct,
    onSuccess: (result) => {
      invalidate();
      setCreateOpen(false);
      setName("");
      setModel("");
      setExtraFields([]);
      onProductChange(result.product_id);
    },
  });
  const publish = useMutation({
    mutationFn: ({ id, version }: { id: string; version: string }) =>
      api.publishVersion(id, version),
    onSuccess: invalidate,
  });
  const upload = useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) =>
      api.uploadProductImage(id, file),
    onSuccess: invalidate,
  });
  const batch = useMutation({
    mutationFn: async () => {
      const targets = products.filter(
        (p) =>
          selected.includes(p.product_id) &&
          p.latest_version_id &&
          p.latest_status === "draft",
      );
      const results: Array<{ name: string; error?: string }> = [];
      for (const target of targets) {
        try {
          await api.publishVersion(
            target.product_id,
            target.latest_version_id!,
          );
          results.push({ name: target.display_name });
        } catch (error) {
          results.push({
            name: target.display_name,
            error: (error as Error).message,
          });
        }
      }
      return results;
    },
    onSuccess: invalidate,
  });
  const fieldMap = useMemo(
    () => new Map(fields.map((f) => [f.field_key, f])),
    [fields],
  );
  const filtered = products.filter(
    (p) =>
      `${p.display_name} ${p.model_code || ""} ${p.product_code || ""}`
        .toLowerCase()
        .includes(search.trim().toLowerCase()) &&
      (status === "all" ||
        (status === "published" && !!p.current_published_version_id) ||
        (status === "draft" && p.latest_status === "draft") ||
        (status === "unpublished" && !p.current_published_version_id)),
  );
  const lastPage = Math.max(0, Math.ceil(filtered.length / pageSize) - 1);
  const currentPage = Math.min(page, lastPage);
  const rows = filtered.slice(
    currentPage * pageSize,
    (currentPage + 1) * pageSize,
  );
  const selectedProducts = products.filter((p) =>
    selected.includes(p.product_id),
  );
  const publishable = selectedProducts.filter(
    (p) => p.latest_status === "draft" && p.latest_version_id,
  );
  const detail = detailQuery.data;
  useEffect(() => setShowEmptyGroups(false), [productId]);
  useEffect(() => {
    onProductLabelChange?.({ productId, label: detail?.model_code || detail?.display_name || "产品详情" });
  }, [productId, detail?.model_code, detail?.display_name, onProductLabelChange]);
  const detailImages = extractImages(detail?.fields.images?.value);
  const detailGroups = useMemo(() => {
    if (!detail) return [];
    const buckets: Record<
      string,
      Array<{
        key: string;
        label: string;
        value: unknown;
        unit?: string | null;
        internal: boolean;
      }>
    > = {};
    for (const [key, field] of Object.entries(detail.fields)) {
      if (
        key === "images" ||
        field.value === null ||
        field.value === undefined ||
        field.value === ""
      )
        continue;
      const meta = fieldMap.get(key) || detail.schema_snapshot?.fields?.[key];
      const group = meta?.group_key || "other";
      (buckets[group] ||= []).push({
        key,
        label: meta?.label_i18n?.zh || key,
        value: field.value,
        unit: field.unit,
        internal: detail.internal_only_keys?.includes(key),
      });
    }
    const identity = (buckets.identity ||= []);
    if (
      !identity.some(
        (r) => r.key === "display_name" || r.key === "product_name",
      )
    )
      identity.unshift({
        key: "display_name",
        label: "产品名称",
        value: detail.display_name,
        internal: false,
      });
    if (detail.model_code && !identity.some((r) => r.key === "model_code"))
      identity.push({
        key: "model_code",
        label: "型号",
        value: detail.model_code,
        internal: detail.internal_only_keys.includes("model_code"),
      });
    const order: ReadonlyArray<readonly [string, string]> = [
      ...FIELD_GROUPS,
      ...Object.keys(buckets)
        .filter((key) => !FIELD_GROUPS.some(([known]) => known === key))
        .map((key) => [key, key === "other" ? "扩展字段" : key] as const),
    ];
    return order.map(([key, label]) => ({
      key,
      label,
      rows: buckets[key] || [],
    }));
  }, [detail, fieldMap]);
  const missingFields = detail
    ? fields.filter(
        (field) =>
          !["images", "display_name", "product_name", "model_code"].includes(
            field.field_key,
          ) &&
          !(
            audience === "external" &&
            field.capabilities.visibility === "internal_only"
          ) &&
          (detail.fields[field.field_key]?.value == null ||
            detail.fields[field.field_key]?.value === ""),
      )
    : [];
  const publishedVersion = detail?.versions.find(
    (v) => v.status === "published",
  );
  const draftVersion = detail?.versions.find((v) => v.status === "draft");
  const submitCreate = () => {
    try {
      const parsed = extraFields
        .filter((row) => row.key && row.value.trim())
        .map((row) => {
          const field = fieldMap.get(row.key);
          let value: unknown = row.value.trim();
          if (field?.value_type === "number") {
            value = Number(value);
            if (!Number.isFinite(value))
              throw new Error(
                `${field.label_i18n.zh || row.key}需填写有效数值`,
              );
          }
          if (field?.value_type === "boolean") value = row.value === "true";
          if (
            [
              "range",
              "parameter_table",
              "multi_select",
              "image",
              "file",
            ].includes(field?.value_type || "")
          )
            value = JSON.parse(row.value);
          return {
            field_key: row.key,
            value,
            ...(row.unit ? { unit: row.unit } : {}),
          };
        });
      setFormError("");
      create.mutate({
        display_name: name.trim(),
        model_code: model.trim() || null,
        fields: parsed,
      });
    } catch (error) {
      setFormError(`请检查字段格式：${(error as Error).message}`);
    }
  };
  const imageUpload = (id: string, className = "btn") => (
    <label
      className={className}
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          e.currentTarget.querySelector("input")?.click();
        }
      }}
      title="添加产品图片"
      onClick={(e) => e.stopPropagation()}
    >
      <ImagePlus size={14} />
      <span className="upload-label">添加图片</span>
      <input
        type="file"
        accept="image/png,image/jpeg,image/webp,image/gif"
        hidden
        disabled={upload.isPending}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) upload.mutate({ id, file });
          e.currentTarget.value = "";
        }}
      />
    </label>
  );

  return (
    <div className="page-pad products-page">
      <PageActions>
        {productId ? (
          <button className="btn" onClick={() => onProductChange()}>
            <ArrowLeft size={14} />
            返回列表
          </button>
        ) : (
          <button className="btn btn-primary" onClick={() => setCreateOpen(true)}>
            <Plus size={14} />
            新建产品
          </button>
        )}
      </PageActions>
      {!productId ? (
        <>
          <PageHeading
            title="产品知识库"
            description={
              <>
                全部产品 {productsQuery.isSuccess ? products.length : "—"} ·
                已发布{" "}
                {productsQuery.isSuccess
                  ? products.filter((p) => p.current_published_version_id)
                      .length
                  : "—"}{" "}
                · 含待修改草稿{" "}
                {productsQuery.isSuccess
                  ? products.filter((p) => p.latest_status === "draft").length
                  : "—"}
              </>
            }
          />
          <div className="filter-toolbar">
            <div className="input-icon-wrap grow">
              <Search size={16} />
              <input
                className="input"
                aria-label="搜索产品"
                placeholder="搜索名称、型号或产品编号"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
              />
            </div>
            <select
              className="select"
              aria-label="版本筛选"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(0);
              }}
            >
              <option value="all">正式版与草稿</option>
              <option value="published">含正式版本</option>
              <option value="draft">有待修改草稿</option>
              <option value="unpublished">尚未发布</option>
            </select>
            <Popover>
              <PopoverTrigger asChild>
                <button className="btn">
                  <SlidersHorizontal size={14} />
                  更多筛选
                </button>
              </PopoverTrigger>
              <PopoverContent align="end">
                <label className="form-label">
                  每页显示
                  <select
                    className="select"
                    value={pageSize}
                    onChange={(e) => {
                      setPageSize(Number(e.target.value));
                      setPage(0);
                    }}
                  >
                    {[4, 6, 12, 24].map((n) => (
                      <option key={n} value={n}>
                        {n} 个产品
                      </option>
                    ))}
                  </select>
                </label>
                <p className="muted">
                  按最近更新时间展示。品类筛选待列表接口提供对应字段后接入。
                </p>
              </PopoverContent>
            </Popover>
          </div>
          <ErrorNotice
            error={productsQuery.error}
            retry={() => void productsQuery.refetch()}
          />
          <ErrorNotice error={publish.error || upload.error} />
          {selectedProducts.length > 0 && (
            <div className="batch-bar">
              <span>
                已选 {selectedProducts.length} 个产品 · {publishable.length}{" "}
                个草稿可发布
              </span>
              <div className="row-flex">
                <button
                  className={selectedProducts.length > 0 ? "btn" : "btn btn-primary"}
                  onClick={() => {
                    batch.reset();
                    setBatchOpen(true);
                  }}
                >
                  <Eye size={14} />
                  预览发布范围
                </button>
                <button className="btn" onClick={() => setSelected([])}>
                  取消选择
                </button>
              </div>
            </div>
          )}
          <div className="table-frame">
            <table className="table products-table">
              <thead>
                <tr>
                  <th className="checkbox-cell">
                    <input
                      type="checkbox"
                      aria-label="选择本页产品"
                      checked={
                        rows.length > 0 &&
                        rows.every((p) => selected.includes(p.product_id))
                      }
                      onChange={(e) =>
                        setSelected(
                          e.target.checked
                            ? [
                                ...new Set([
                                  ...selected,
                                  ...rows.map((p) => p.product_id),
                                ]),
                              ]
                            : selected.filter(
                                (id) => !rows.some((p) => p.product_id === id),
                              ),
                        )
                      }
                    />
                  </th>
                  <th>产品 / 型号</th>
                  <th>正式版本</th>
                  <th>待修改草稿</th>
                  <th className="date-col">最近更新</th>
                  <th className="operation-col">操作</th>
                </tr>
              </thead>
              <tbody>
                {!productsQuery.isLoading &&
                  rows.map((p) => (
                    <tr
                      key={p.product_id}
                      className={
                        selected.includes(p.product_id) ? "selected-row" : ""
                      }
                    >
                      <td className="checkbox-cell">
                        <input
                          type="checkbox"
                          aria-label={`选择 ${p.display_name}`}
                          checked={selected.includes(p.product_id)}
                          onChange={(e) =>
                            setSelected(
                              e.target.checked
                                ? [...selected, p.product_id]
                                : selected.filter((id) => id !== p.product_id),
                            )
                          }
                        />
                      </td>
                      <td>
                        <div className="product-cell">
                          {p.images?.[0] ? (
                            <button
                              type="button"
                              className="product-thumb"
                              aria-label={`预览 ${p.display_name} 图片`}
                              onClick={() => setPreview(p.images![0])}
                            >
                              <AuthImage src={p.images[0].url} alt="" />
                            </button>
                          ) : (
                            <span className="product-thumb-placeholder" aria-hidden="true">
                              <ImagePlus size={15} />
                            </span>
                          )}
                          <button
                            className="product-title-button"
                            onClick={() => {
                              setAudience("internal");
                              onProductChange(p.product_id);
                            }}
                          >
                            <strong>{p.display_name}</strong>
                            {p.model_code && (
                              <span className={/[\u3400-\u9fff]/.test(p.model_code) ? "model-label" : "model-text"}>
                                {p.model_code}
                              </span>
                            )}
                          </button>
                        </div>
                      </td>
                      <td>
                        {p.current_published_version_id ? (
                          <span className="published-version">
                            <i className="dot dot-green" />
                            {p.current_published_version_id === p.latest_version_id && (
                              <span className="version-text">v{p.latest_version_number}</span>
                            )}
                            <span>已发布</span>
                          </span>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td className="draft-text">
                        {p.latest_status === "draft" ? (
                          <>
                            <span className="version-text">
                              v{p.latest_version_number}
                            </span>{" "}
                            ·{" "}
                            {p.current_published_version_id ? "待修改" : "草稿"}
                          </>
                        ) : (
                          <span className="muted">—</span>
                        )}
                      </td>
                      <td className="date-col">
                        {formatDate(p.updated_at, true)}
                      </td>
                      <td>
                        <div className="table-row-actions">
                          {imageUpload(
                            p.product_id,
                            "icon-action hover-action",
                          )}
                          {p.latest_status === "draft" &&
                            p.latest_version_id && (
                              <button
                                className="icon-action hover-action"
                                title="发布草稿"
                                aria-label={`发布 ${p.display_name}`}
                                disabled={publish.isPending}
                                onClick={() => {
                                  setSelected([p.product_id]);
                                  batch.reset();
                                  setBatchOpen(true);
                                }}
                              >
                                <Upload size={14} />
                              </button>
                            )}
                          <button
                            className="icon-action"
                            aria-label={`查看 ${p.display_name}`}
                            onClick={() => onProductChange(p.product_id)}
                          >
                            <ArrowUpRight size={16} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
            {productsQuery.isLoading && <LoadingRows />}
            {!productsQuery.isLoading &&
              !productsQuery.error &&
              rows.length === 0 && (
                <EmptyState
                  title={
                    search || status !== "all"
                      ? "没有匹配的产品"
                      : "知识库还没有产品"
                  }
                >
                  {search
                    ? "调整关键词或筛选条件后重试。"
                    : "新建产品草稿，或从资料审核导入真实产品。"}
                </EmptyState>
              )}
          </div>
          <div className="pagination">
            <span className="muted">
              {productsQuery.isSuccess
                ? `显示 ${filtered.length ? currentPage * pageSize + 1 : 0}–${Math.min((currentPage + 1) * pageSize, filtered.length)} / ${filtered.length} 个产品`
                : "产品数量 —"}
            </span>
            <div className="row-flex">
              <button
                className="btn"
                disabled={currentPage === 0}
                onClick={() => setPage(currentPage - 1)}
              >
                <ChevronLeft size={14} />
                上一页
              </button>
              <button
                className="btn"
                disabled={currentPage >= lastPage}
                onClick={() => setPage(currentPage + 1)}
              >
                下一页
                <ChevronRight size={14} />
              </button>
            </div>
          </div>
        </>
      ) : (
        <>
          <button
            className="text-link detail-breadcrumb"
            onClick={() => onProductChange()}
          >
            产品知识库 / {detail?.model_code || "产品详情"}
          </button>
          <PageHeading
            title={
              detail?.display_name ||
              (detailQuery.isLoading ? "加载产品…" : "产品详情")
            }
            description={
              detail && (
                <>
                  型号 {detail.model_code || "— 未提供"} · 产品编号{" "}
                  {detail.product_code || "— 未提供"}
                  {detail.published_at
                    ? ` · 正式版更新于 ${formatDate(detail.published_at, true)}`
                    : ""}
                </>
              )
            }
          />
          <div className="detail-view-toolbar">
            <div className="row-flex">
              <Status>
                {detail
                  ? `${statusLabel(detail.status)} v${detail.version_number}`
                  : "—"}
              </Status>
              {draftVersion && (
                <span className="draft-text">
                  待修改草稿{" "}
                  <span className="version-text">
                    v{draftVersion.version_number}
                  </span>
                </span>
              )}
            </div>
            <div className="audience-switch" aria-label="产品受众">
              <button
                className={`btn ${audience === "internal" ? "active" : ""}`}
                aria-pressed={audience === "internal"}
                onClick={() => setAudience("internal")}
              >
                <Lock size={14} />
                内部视角
              </button>
              <button
                className={`btn ${audience === "external" ? "active" : ""}`}
                aria-pressed={audience === "external"}
                onClick={() => setAudience("external")}
              >
                <Eye size={14} />
                客户视角
              </button>
            </div>
          </div>
          <ErrorNotice
            error={detailQuery.error}
            retry={() => void detailQuery.refetch()}
          />
          <ErrorNotice
            error={publish.error || upload.error || fieldsQuery.error}
          />
          {detailQuery.isLoading && <LoadingRows />}
          {detail && (
            <div className="detail-layout">
              <div className="detail-main">
                <div
                  className="text-tabs"
                  role="tablist"
                  aria-label="产品详情分区"
                >
                  {[
                    ["fields", "全部字段"],
                    ["images", "图片与资料"],
                    ["versions", "版本记录"],
                  ].map(([key, label]) => (
                    <button
                      role="tab"
                      aria-selected={detailTab === key}
                      className={detailTab === key ? "active" : ""}
                      key={key}
                      onClick={() => setDetailTab(key)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {detailTab === "fields" &&
                  detailGroups.filter((group) => group.rows.length > 0).map((group) => (
                    <section className="property-group" key={group.key}>
                      <div className="property-group-title">
                        {group.label}
                        <span>{group.rows.length} 项</span>
                      </div>
                      {group.rows.map((row) => (
                        <div className="property-row" key={row.key}>
                          <span className="property-label">{row.label}</span>
                          <div className="property-value">
                            {["model_code", "sku", "product_code"].includes(
                              row.key,
                            ) && !/[\u3400-\u9fff]/.test(String(row.value)) ? (
                              <span className="mono-chip">
                                {displayValue(row.value)}
                              </span>
                            ) : (
                              <ValueText value={row.value} unit={row.unit} />
                            )}
                          </div>
                          <span className="property-status">
                            {row.internal ? (
                              <>
                                <Lock size={12} />
                                仅内部
                              </>
                            ) : (
                              "客户可见"
                            )}
                          </span>
                        </div>
                      ))}
                    </section>
                  ))}
                {detailTab === "fields" && detailGroups.some((group) => group.rows.length === 0) && (
                  <>
                    <button
                      type="button"
                      className="empty-groups-toggle"
                      aria-expanded={showEmptyGroups}
                      onClick={() => setShowEmptyGroups((visible) => !visible)}
                    >
                      <ChevronRight size={14} className={showEmptyGroups ? "expanded" : ""} />
                      {showEmptyGroups ? "收起" : "展开其余"} {detailGroups.filter((group) => group.rows.length === 0).length} 个未填写分组
                    </button>
                    {showEmptyGroups && detailGroups.filter((group) => group.rows.length === 0).map((group) => (
                      <section className="property-group property-group-empty" key={group.key}>
                        <div className="property-group-title">{group.label}<span>— 未提供</span></div>
                      </section>
                    ))}
                  </>
                )}
                {detailTab === "images" && (
                  <>
                    <h3>图片与资料</h3>
                    <div className="gallery-grid">
                      {detailImages.map((img) => (
                        <button
                          className="gallery-card"
                          key={img.asset_id}
                          onClick={() => setPreview(img)}
                        >
                          <AuthImage
                            src={img.url}
                            alt={img.caption || detail.display_name}
                          />
                          <span>
                            {img.role === "catalog_card" ? (
                              <>
                                <Lock size={12} />
                                原始资料 · 仅内部
                              </>
                            ) : (
                              img.caption || img.filename || "产品图片"
                            )}
                          </span>
                        </button>
                      ))}
                    </div>
                    {!detailImages.length && (
                      <EmptyState title="— 未提供图片" />
                    )}
                    {audience === "internal" && imageUpload(detail.product_id)}
                  </>
                )}
                {detailTab === "versions" && (
                  <>
                    <h3>版本记录</h3>
                    <div className="table-frame">
                      <table className="table">
                        <thead>
                          <tr>
                            <th>版本</th>
                            <th>状态</th>
                            <th>发布时间</th>
                          </tr>
                        </thead>
                        <tbody>
                          {detail.versions.map((v) => (
                            <tr key={v.version_id}>
                              <td>
                                <span className="mono-chip">
                                  v{v.version_number}
                                </span>
                              </td>
                              <td>{statusLabel(v.status)}</td>
                              <td>{formatDate(v.published_at, true)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="muted">
                      历史元信息保留。当前接口不提供任意历史版本的完整字段读取。
                    </p>
                  </>
                )}
              </div>
              <aside className="info-sidebar">
                <section>
                  {detailImages[0] ? (
                    <button
                      className="featured-image"
                      onClick={() => setPreview(detailImages[0])}
                    >
                      <AuthImage
                        src={detailImages[0].url}
                        alt={detail.display_name}
                      />
                    </button>
                  ) : (
                    <div className="image-empty">— 未提供产品图片</div>
                  )}
                  <div className="image-actions">
                    <div className="image-caption inline-meta">
                      {detailImages[0]?.role === "catalog_card" ? (
                        <>
                          <Lock size={12} />
                          原始资料图 · 仅内部
                        </>
                      ) : (
                        "产品图库"
                      )}
                    </div>
                    {audience === "internal" && imageUpload(detail.product_id)}
                  </div>
                  {detailImages.length > 1 && (
                    <div className="image-strip">
                      {detailImages.slice(1).map((img) => (
                        <button
                          className="image-tile"
                          key={img.asset_id}
                          onClick={() => setPreview(img)}
                        >
                          <AuthImage
                            src={img.url}
                            alt={img.caption || detail.display_name}
                          />
                        </button>
                      ))}
                    </div>
                  )}
                </section>
                <section>
                  <h3>原始依据</h3>
                  {detailImages
                    .filter((img) => img.role === "catalog_card")
                    .map((img) => (
                      <div className="evidence-card" key={img.asset_id}>
                        <div className="evidence-card-meta">
                          <strong>{img.filename || "原始资料图片"}</strong>
                          <span className="muted inline-meta">
                            <Lock size={12} />
                            仅内部可见
                          </span>
                        </div>
                        <button className="btn" onClick={() => setPreview(img)}>
                          <Eye size={14} />
                          打开原资料图片
                        </button>
                      </div>
                    ))}
                  {!detailImages.some((img) => img.role === "catalog_card") && (
                    <p className="muted">当前详情未提供可定位的原件依据。</p>
                  )}
                </section>
                <section>
                  <h3>待补充信息</h3>
                  <p className="muted">
                    {fieldsQuery.isSuccess
                      ? `${missingFields.length} 个词典字段未提供`
                      : "字段词典尚未读取"}
                  </p>
                  {missingFields.length > 0 && (
                    <details>
                      <summary>查看未提供字段</summary>
                      <div className="missing-fields">
                        {missingFields.map((f) => (
                          <div key={f.field_key}>
                            {f.label_i18n.zh || f.field_key}
                            <span>— 未提供</span>
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  <p className="muted">
                    未提供不代表不满足，需补充资料后判断。
                  </p>
                </section>
                <section>
                  <h3>版本信息</h3>
                  <div className="meta-rows">
                    <div>
                      <span>正式版本</span>
                      <strong>
                        {publishedVersion
                          ? `v${publishedVersion.version_number} · ${formatDate(publishedVersion.published_at)}发布`
                          : "尚未发布"}
                      </strong>
                    </div>
                    <div>
                      <span>待审草稿</span>
                      <strong>
                        {draftVersion
                          ? `v${draftVersion.version_number} · 草稿`
                          : "无待修改草稿"}
                      </strong>
                    </div>
                  </div>
                  <p className="muted">外部工具默认读取正式版本。</p>
                  {audience === "internal" && draftVersion && (
                    <button
                      className="btn btn-primary"
                      disabled={publish.isPending}
                      onClick={() => {
                        setSelected([detail.product_id]);
                        batch.reset();
                        setBatchOpen(true);
                      }}
                    >
                      <Upload size={14} />
                      发布草稿
                    </button>
                  )}
                  <button className="btn" onClick={() => navigate("proposals")}>
                    <ArrowUpRight size={14} />
                    进入修改审核
                  </button>
                </section>
                <section>
                  <div className="sidebar-note">
                    <Lock size={14} />
                    <span>
                      客户视角实时读取公开字段，隐藏内部字段与原始资料图。
                    </span>
                  </div>
                </section>
              </aside>
            </div>
          )}
        </>
      )}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="create-product-dialog">
          <DialogTitle className="dialog-title">新建产品草稿</DialogTitle>
          <DialogDescription className="dialog-description">
            先记录产品身份，字段由当前词典定义。发布前可继续审核。
          </DialogDescription>
          <form
            className="form-stack"
            onSubmit={(e) => {
              e.preventDefault();
              submitCreate();
            }}
          >
            <label className="form-label">
              产品名称
              <input
                className="input"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="输入产品名称"
              />
            </label>
            <label className="form-label">
              公开型号
              <input
                className="input"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="可选"
              />
            </label>
            <div className="section-heading">
              <h3>产品字段</h3>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!fields.length}
                onClick={() =>
                  setExtraFields([
                    ...extraFields,
                    { key: "", value: "", unit: "" },
                  ])
                }
              >
                <Plus size={13} />
                添加字段
              </button>
            </div>
            <ErrorNotice error={fieldsQuery.error} />
            {extraFields.map((row, index) => (
              <div className="extra-field-row" key={index}>
                <select
                  aria-label="字段"
                  className="select"
                  value={row.key}
                  onChange={(e) =>
                    setExtraFields(
                      extraFields.map((f, i) =>
                        i === index
                          ? {
                              ...f,
                              key: e.target.value,
                              unit:
                                fieldMap.get(e.target.value)?.standard_unit ||
                                "",
                            }
                          : f,
                      ),
                    )
                  }
                >
                  <option value="">选择词典字段</option>
                  {fields
                    .filter(
                      (f) =>
                        f.field_key === row.key ||
                        !extraFields.some((r) => r.key === f.field_key),
                    )
                    .map((f) => (
                      <option key={f.field_key} value={f.field_key}>
                        {f.label_i18n.zh || f.field_key}
                      </option>
                    ))}
                </select>
                {fieldMap.get(row.key)?.value_type === "boolean" ? (
                  <select
                    aria-label="字段值"
                    className="select"
                    value={row.value}
                    onChange={(e) =>
                      setExtraFields(
                        extraFields.map((f, i) =>
                          i === index ? { ...f, value: e.target.value } : f,
                        ),
                      )
                    }
                  >
                    <option value="">未提供</option>
                    <option value="true">是</option>
                    <option value="false">否</option>
                  </select>
                ) : (
                  <input
                    aria-label="字段值"
                    className="input"
                    type={
                      fieldMap.get(row.key)?.value_type === "number"
                        ? "number"
                        : "text"
                    }
                    step="any"
                    value={row.value}
                    placeholder={
                      [
                        "range",
                        "parameter_table",
                        "multi_select",
                        "image",
                        "file",
                      ].includes(fieldMap.get(row.key)?.value_type || "")
                        ? "JSON 格式"
                        : "字段值"
                    }
                    onChange={(e) =>
                      setExtraFields(
                        extraFields.map((f, i) =>
                          i === index ? { ...f, value: e.target.value } : f,
                        ),
                      )
                    }
                  />
                )}
                <input
                  aria-label="单位"
                  className="input"
                  value={row.unit}
                  placeholder="单位"
                  onChange={(e) =>
                    setExtraFields(
                      extraFields.map((f, i) =>
                        i === index ? { ...f, unit: e.target.value } : f,
                      ),
                    )
                  }
                />
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    setExtraFields(extraFields.filter((_, i) => i !== index))
                  }
                >
                  移除
                </button>
              </div>
            ))}
            <ErrorNotice error={create.error || formError} />
            <div className="dialog-footer">
              <button
                type="button"
                className="btn"
                onClick={() => setCreateOpen(false)}
              >
                取消
              </button>
              <button
                className="btn btn-primary"
                disabled={!name.trim() || create.isPending}
              >
                {create.isPending ? "保存中…" : "保存草稿"}
              </button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
      <Dialog
        open={batchOpen}
        onOpenChange={(open) => !batch.isPending && setBatchOpen(open)}
      >
        <DialogContent>
          <DialogTitle className="dialog-title">确认发布范围</DialogTitle>
          <DialogDescription className="dialog-description">
            已选择 {selectedProducts.length} 个产品，其中 {publishable.length}{" "}
            个最新草稿可发布。已发布版本将供外部工具读取公开字段。
          </DialogDescription>
          <div className="publish-scope">
            {selectedProducts.map((p) => (
              <div key={p.product_id}>
                <strong>{p.display_name}</strong>
                <span>
                  {p.latest_status === "draft"
                    ? `v${p.latest_version_number} · 将发布`
                    : "无草稿 · 跳过"}
                </span>
              </div>
            ))}
          </div>
          <p className="muted">
            范围根据当前已加载数据生成；提交时逐个调用真实发布接口，由服务重新校验。失败项保留草稿。
          </p>
          {batch.data && (
            <div className="notice">
              已发布 {batch.data.filter((r) => !r.error).length} 个，失败{" "}
              {batch.data.filter((r) => r.error).length} 个。
              {batch.data
                .filter((r) => r.error)
                .map((r) => (
                  <p key={r.name}>
                    {r.name}：{r.error}
                  </p>
                ))}
            </div>
          )}
          <ErrorNotice error={batch.error} />
          <div className="dialog-footer">
            <button
              className="btn"
              disabled={batch.isPending}
              onClick={() => setBatchOpen(false)}
            >
              {batch.data ? "关闭" : "取消"}
            </button>
            {!batch.data && (
              <button
                className="btn btn-primary"
                disabled={!publishable.length || batch.isPending}
                onClick={() => batch.mutate()}
              >
                <Check size={14} />
                {batch.isPending
                  ? "发布中…"
                  : `确认发布 ${publishable.length} 个草稿`}
              </button>
            )}
          </div>
        </DialogContent>
      </Dialog>
      <ImageLightbox image={preview} onClose={() => setPreview(null)} />
    </div>
  );
}
