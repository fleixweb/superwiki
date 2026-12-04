import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Eye, EyeOff, Plus } from "lucide-react";
import { api, type FieldDefinitionItem } from "../api/client";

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
  const { data: fields = [], isLoading, error } = useQuery({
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
      const currentVis = field.capabilities?.visibility === "internal_only" ? "internal_only" : "public";
      const nextVis = currentVis === "internal_only" ? "public" : "internal_only";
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
    () => fields.filter((f) => f.capabilities?.visibility === "internal_only").length,
    [fields],
  );

  const keyword = globalSearch.trim().toLowerCase();

  return (
    <div>
      <div className="card">
        <div className="card-header" style={{ marginBottom: 8 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>外贸字段词典（全部默认生效 · 无需手动勾选）</h2>
            <div className="muted" style={{ marginTop: 4 }}>
              内置 53 项外贸通用字段自动作为 Codex / Claude / Gemini 录入时的<strong>防遗漏检查清单</strong>
              ：资料里有的字段自动归位，没提到的自动留空；遇到本词典未覆盖的品类专属参数，AI 也可通过 MCP 自动新增，或由你在下方随时补充。
            </div>
          </div>
          <div className="row-flex">
            <span className="badge badge-green">全部生效：{fields.length} 项</span>
            {internalOnlyCount > 0 && (
              <span className="badge badge-amber">仅内部可见：{internalOnlyCount} 项</span>
            )}
            {customCount > 0 && <span className="badge badge-blue">含自定义 {customCount} 项</span>}
          </div>
        </div>
        <div className="row-flex" style={{ marginTop: 10 }}>
          <input
            className="input"
            style={{ width: 320 }}
            placeholder="快速检索字段名、英文名或 field_key..."
            value={globalSearch}
            onChange={(e) => setGlobalSearch(e.target.value)}
          />
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowCustomForm((v) => !v)}
          >
            <Plus size={14} /> 新增品类专属字段
          </button>
        </div>
      </div>

      {showCustomForm && (
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>
            新增自定义外贸字段
          </h3>
          <div className="row-flex" style={{ marginBottom: 10 }}>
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
              placeholder="英文名称（如 OEM Part Number）"
              value={customEn}
              onChange={(e) => setCustomEn(e.target.value)}
            />
          </div>
          <div className="row-flex" style={{ marginBottom: 12 }}>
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
              placeholder="标准单位（可选，如 mm / kg / W）"
              value={customUnit}
              onChange={(e) => setCustomUnit(e.target.value)}
            />
          </div>
          {createMutation.isError && (
            <div className="badge-red" style={{ padding: 8, marginBottom: 10 }}>
              {(createMutation.error as Error).message}
            </div>
          )}
          <div className="row-flex">
            <button
              type="button"
              className="btn btn-primary"
              disabled={!customKey || !customZh || createMutation.isPending}
              onClick={() =>
                createMutation.mutate({
                  field_key: customKey.trim(),
                  group_key: customGroup,
                  value_type: customType,
                  label_i18n: { zh: customZh.trim(), en: (customEn || customKey).trim() },
                  standard_unit: customUnit.trim() || null,
                })
              }
            >
              保存自定义字段
            </button>
            <button type="button" className="btn" onClick={() => setShowCustomForm(false)}>
              取消
            </button>
          </div>
        </div>
      )}

      {isLoading && <div className="card">正在加载字段词典...</div>}
      {error && <div className="card badge-red">{(error as Error).message}</div>}

      {FIELD_GROUPS.map((group) => {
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
          <div className="card" key={group.key}>
            <div className="card-header" style={{ marginBottom: isCollapsed ? 0 : 10 }}>
              <button
                type="button"
                className="btn"
                style={{ border: "none", padding: 0, fontWeight: 600, fontSize: 15 }}
                onClick={() => setCollapsed((p) => ({ ...p, [group.key]: !p[group.key] }))}
              >
                {isCollapsed ? <ChevronRight size={16} /> : <ChevronDown size={16} />}
                {group.label}
              </button>
              <span className="muted">{visibleItems.length} 项</span>
            </div>

            {!isCollapsed && (
              <div className="field-grid">
                {visibleItems.map((f) => {
                  const isCustom = f.capabilities?.is_builtin === false;
                  const isInternal = f.capabilities?.visibility === "internal_only";
                  return (
                    <div
                      className="field-item"
                      key={f.field_key}
                      style={{
                        border: `1px solid ${isInternal ? "rgba(245, 158, 11, 0.25)" : "var(--border)"}`,
                        borderRadius: 8,
                        padding: "8px 10px",
                        background: isInternal ? "rgba(245, 158, 11, 0.05)" : "var(--surface-2)",
                        justifyContent: "space-between",
                      }}
                    >
                      <div className="row-flex" style={{ gap: 6 }}>
                        <span style={{ fontWeight: 550, color: "var(--text)" }}>
                          {f.label_i18n.zh || f.field_key}
                        </span>
                        <span className="mono-chip">{f.field_key}</span>
                        {f.standard_unit && <span className="muted">{f.standard_unit}</span>}
                        {isCustom && <span className="badge">自定义</span>}
                      </div>
                      <button
                        type="button"
                        className="btn btn-sm"
                        title="切换该字段在对外 MCP / 官网客服接口中是否隐藏（防跳单）"
                        disabled={toggleVisibilityMutation.isPending}
                        onClick={() => toggleVisibilityMutation.mutate({ field: f })}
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
            )}
          </div>
        );
      })}
    </div>
  );
}
