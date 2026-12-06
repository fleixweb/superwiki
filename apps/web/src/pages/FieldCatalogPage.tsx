import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ChevronDown,
  ChevronRight,
  Eye,
  EyeOff,
  Plus,
  Search,
} from "lucide-react";
import { api, type FieldDefinitionItem } from "../api/client";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "../components/ui/dialog";
import { PageActions, PageHeading } from "../components/Workspace";
import { ErrorNotice } from "../components/Feedback";

const FIELD_GROUPS: Array<{ key: string; label: string }> = [
  { key: "identity", label: "产品身份" },
  { key: "attributes", label: "产品属性" },
  { key: "specs_performance", label: "参数与性能" },
  { key: "commercial", label: "商务条件" },
  { key: "compliance_market", label: "合规与市场" },
  { key: "packaging_logistics", label: "包装与物流" },
  { key: "sales_knowledge", label: "销售知识" },
];

const VALUE_TYPES = [
  { value: "text", label: "短文本 (text)" },
  { value: "long_text", label: "长文本 (long_text)" },
  { value: "number", label: "数值 (number)" },
  { value: "range", label: "范围 (range)" },
  { value: "boolean", label: "布尔 (boolean)" },
  { value: "single_select", label: "单选 (single_select)" },
  { value: "multi_select", label: "多选 (multi_select)" },
  { value: "date", label: "日期 (date)" },
  { value: "parameter_table", label: "参数表 (parameter_table)" },
  { value: "image", label: "图片 (image)" },
  { value: "file", label: "文件 (file)" },
  { value: "url", label: "链接 (url)" },
];

export function FieldCatalogPage() {
  const queryClient = useQueryClient();
  const {
    data: fields = [],
    isLoading,
    error,
  } = useQuery({
    queryKey: ["fields"],
    queryFn: api.listFields,
  });

  const [globalSearch, setGlobalSearch] = useState("");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [showCustomForm, setShowCustomForm] = useState(false);

  const [customKey, setCustomKey] = useState("");
  const [customZh, setCustomZh] = useState("");
  const [customEn, setCustomEn] = useState("");
  const [customGroup, setCustomGroup] = useState("specs_performance");
  const [customType, setCustomType] = useState("text");
  const [customUnit, setCustomUnit] = useState("");

  const createMutation = useMutation({
    mutationFn: api.createField,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["fields"] });
      setCustomKey("");
      setCustomZh("");
      setCustomEn("");
      setCustomUnit("");
      setShowCustomForm(false);
    },
  });

  const toggleVisibilityMutation = useMutation({
    mutationFn: ({ field }: { field: FieldDefinitionItem }) => {
      const currentVis =
        field.capabilities?.visibility === "internal_only"
          ? "internal_only"
          : "public";
      const nextVis =
        currentVis === "internal_only" ? "public" : "internal_only";
      return api.patchField(field.field_key, {
        capabilities: { ...(field.capabilities || {}), visibility: nextVis },
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["fields"] }),
  });

  const byGroup = useMemo(() => {
    const map: Record<string, FieldDefinitionItem[]> = {};
    for (const g of FIELD_GROUPS) map[g.key] = [];
    for (const f of fields) {
      if (!map[f.group_key]) map[f.group_key] = [];
      map[f.group_key].push(f);
    }
    return map;
  }, [fields]);

  const customCount = useMemo(
    () => fields.filter((f) => f.capabilities?.is_builtin === false).length,
    [fields],
  );
  const internalOnlyCount = useMemo(
    () =>
      fields.filter((f) => f.capabilities?.visibility === "internal_only")
        .length,
    [fields],
  );

  const keyword = globalSearch.trim().toLowerCase();

  return (
    <div className="page-pad field-catalog">
      <PageActions>
        <button
          className={`btn ${showCustomForm ? "" : "btn-primary"}`}
          onClick={() => setShowCustomForm(true)}
        >
          <Plus size={14} />
          新增字段
        </button>
      </PageActions>
      <PageHeading
        title="字段词典"
        description={`全部生效 ${isLoading ? "—" : fields.length} 项 · 仅内部 ${internalOnlyCount} 项 · 自定义 ${customCount} 项`}
      />
      {/* Single flat edge-to-edge Linear toolbar */}
      <div className="workspace-bar">
        <div className="row-flex" style={{ gap: 10 }}>
          <div className="input-icon-wrap">
            <Search size={13} />
            <input
              className="input"
              style={{ width: 280 }}
              placeholder="筛选字段名、英文名或 field_key..."
              value={globalSearch}
              onChange={(e) => setGlobalSearch(e.target.value)}
            />
          </div>
          <span className="muted">
            全部生效 {isLoading ? "—" : fields.length}
          </span>
          {internalOnlyCount > 0 && (
            <span className="status-dot-label">
              <span className="dot dot-amber" /> 仅内部 {internalOnlyCount}
            </span>
          )}
          {customCount > 0 && (
            <span className="muted">· 自定义 {customCount}</span>
          )}
        </div>
      </div>

      <Dialog open={showCustomForm} onOpenChange={setShowCustomForm}>
        {showCustomForm && (
          <DialogContent>
            <DialogTitle className="dialog-title">新增自定义字段</DialogTitle>
            <DialogDescription className="dialog-description">
              加入字段词典后，导入审核和 Agent 提案可引用此字段。
            </DialogDescription>
            <div className="form-grid">
              <input
                className="input"
                placeholder="稳定 key（如 oem_part_number）"
                value={customKey}
                onChange={(e) => setCustomKey(e.target.value)}
              />
              <input
                className="input"
                placeholder="中文名称（如 OEM 零件号）"
                value={customZh}
                onChange={(e) => setCustomZh(e.target.value)}
              />
              <input
                className="input"
                placeholder="英文名称（可选）"
                value={customEn}
                onChange={(e) => setCustomEn(e.target.value)}
              />
              <select
                className="select"
                value={customGroup}
                onChange={(e) => setCustomGroup(e.target.value)}
              >
                {FIELD_GROUPS.map((g) => (
                  <option key={g.key} value={g.key}>
                    {g.label}
                  </option>
                ))}
              </select>
              <select
                className="select"
                value={customType}
                onChange={(e) => setCustomType(e.target.value)}
              >
                {VALUE_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>
              <input
                className="input"
                style={{ width: 110 }}
                placeholder="单位（可选）"
                value={customUnit}
                onChange={(e) => setCustomUnit(e.target.value)}
              />
              <button
                type="button"
                className="btn btn-primary"
                disabled={!customKey || !customZh || createMutation.isPending}
                onClick={() =>
                  createMutation.mutate({
                    field_key: customKey.trim(),
                    group_key: customGroup,
                    value_type: customType,
                    label_i18n: {
                      zh: customZh.trim(),
                      en: (customEn || customKey).trim(),
                    },
                    standard_unit: customUnit.trim() || null,
                  })
                }
              >
                保存
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setShowCustomForm(false)}
              >
                取消
              </button>
            </div>
            {createMutation.isError && (
              <div className="badge badge-red">
                {(createMutation.error as Error).message}
              </div>
            )}
          </DialogContent>
        )}
      </Dialog>

      {error && (
        <div
          style={{
            padding: "12px 20px",
            borderBottom: "1px solid var(--border)",
          }}
        >
          <span className="badge badge-red">{(error as Error).message}</span>
        </div>
      )}

      {isLoading &&
        Array.from({ length: 6 }).map((_, idx) => (
          <div className="list-row" key={`field-skel-${idx}`}>
            <div className="row-flex" style={{ gap: 12 }}>
              <span className="skeleton-bar" style={{ width: 110 }} />
              <span className="skeleton-bar" style={{ width: 130 }} />
              <span className="skeleton-bar" style={{ width: 52 }} />
            </div>
            <span className="skeleton-bar" style={{ width: 68 }} />
          </div>
        ))}

      {/* Linear-style flat grouped rows */}
      <ErrorNotice error={toggleVisibilityMutation.error} />
      {!isLoading &&
        [
          ...FIELD_GROUPS,
          ...Object.keys(byGroup)
            .filter((key) => !FIELD_GROUPS.some((group) => group.key === key))
            .map((key) => ({ key, label: key })),
        ].map((group) => {
          const allItems = byGroup[group.key] || [];
          const visibleItems = keyword
            ? allItems.filter(
                (f) =>
                  (f.label_i18n.zh || "").toLowerCase().includes(keyword) ||
                  (f.label_i18n.en || "").toLowerCase().includes(keyword) ||
                  f.field_key.toLowerCase().includes(keyword),
              )
            : allItems;
          if (keyword && visibleItems.length === 0) return null;
          const isCollapsed = !!collapsed[group.key] && !keyword;

          return (
            <div className="field-catalog-group" key={group.key}>
              <div
                role="button"
                tabIndex={0}
                aria-expanded={!isCollapsed}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    setCollapsed((p) => ({ ...p, [group.key]: !p[group.key] }));
                  }
                }}
                className="workspace-section-header"
                onClick={() =>
                  setCollapsed((p) => ({ ...p, [group.key]: !p[group.key] }))
                }
              >
                <span className="workspace-section-title">
                  {isCollapsed ? (
                    <ChevronRight size={14} />
                  ) : (
                    <ChevronDown size={14} />
                  )}
                  {group.label}
                  <span className="muted" style={{ fontWeight: 400 }}>
                    {visibleItems.length}
                  </span>
                </span>
              </div>

              {!isCollapsed &&
                visibleItems.map((f) => {
                  const isCustom = f.capabilities?.is_builtin === false;
                  const isInternal =
                    f.capabilities?.visibility === "internal_only";
                  return (
                    <div className="list-row" key={f.field_key}>
                      <div
                        className="row-flex"
                        style={{ gap: 10, minWidth: 0 }}
                      >
                        <span
                          style={{
                            fontWeight: 500,
                            color: "var(--text)",
                            minWidth: 130,
                          }}
                        >
                          {f.label_i18n.zh || f.field_key}
                        </span>
                        <span className="mono-chip">{f.field_key}</span>
                        <span className="muted">{f.value_type}</span>
                        {f.standard_unit && (
                          <span className={/[\u3400-\u9fff]/.test(f.standard_unit || "") ? "model-label" : "mono-chip"}>{f.standard_unit}</span>
                        )}
                        {isCustom && (
                          <span className="badge badge-blue">自定义</span>
                        )}
                      </div>
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        title="切换该字段在对外 MCP / 官网客服接口中是否隐藏（防跳单）"
                        disabled={toggleVisibilityMutation.isPending}
                        onClick={() =>
                          toggleVisibilityMutation.mutate({ field: f })
                        }
                      >
                        {isInternal ? (
                          <>
                            <span className="dot dot-amber" />
                            <EyeOff size={12} /> 仅内部
                          </>
                        ) : (
                          <>
                            <Eye size={12} /> 对外可见
                          </>
                        )}
                      </button>
                    </div>
                  );
                })}
            </div>
          );
        })}
    </div>
  );
}
