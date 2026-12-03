import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Plus } from "lucide-react";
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

  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(
    () => new Set(["product_name", "sku", "model_code", "material", "weight", "moq"]),
  );
  const [groupFilters, setGroupFilters] = useState<Record<string, string>>({});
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
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["fields"] });
      setSelectedKeys((prev) => new Set(prev).add(created.field_key));
      setCustomKey("");
      setCustomZh("");
      setCustomEn("");
      setCustomUnit("");
      setShowCustomForm(false);
    },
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

  const toggleKey = (key: string) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const selectAllInGroup = (groupKey: string, items: FieldDefinitionItem[]) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      for (const item of items) next.add(item.field_key);
      return next;
    });
    void groupKey;
  };

  const clearGroup = (items: FieldDefinitionItem[]) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      for (const item of items) next.delete(item.field_key);
      return next;
    });
  };

  return (
    <div>
      <div className="card-header">
        <div>
          <h2 style={{ margin: 0 }}>七组外贸字段目录（继承 Superwork 53 项 + 任意自定义）</h2>
          <div className="muted">
            不同外贸品类可按需勾选字段，也可随时新增专属字段；不兼容类型变更会自动生成新版本，不破坏历史产品。
          </div>
        </div>
        <span className="badge badge-blue">
          已启用 {selectedKeys.size} / {fields.length}
        </span>
      </div>

      {isLoading && <div className="card">正在加载字段目录...</div>}
      {error && <div className="card badge-red">{(error as Error).message}</div>}

      {FIELD_GROUPS.map((group) => {
        const allItems = byGroup[group.key] || [];
        const filterText = (groupFilters[group.key] || "").trim().toLowerCase();
        const visibleItems = filterText
          ? allItems.filter(
              (f) =>
                (f.label_i18n.zh || "").toLowerCase().includes(filterText) ||
                (f.label_i18n.en || "").toLowerCase().includes(filterText) ||
                f.field_key.toLowerCase().includes(filterText),
            )
          : allItems;
        const selectedCount = allItems.filter((f) => selectedKeys.has(f.field_key)).length;
        const isCollapsed = !!collapsed[group.key];

        return (
          <div className="card" key={group.key}>
            <div className="card-header" style={{ marginBottom: isCollapsed ? 0 : 12 }}>
              <button
                type="button"
                className="btn"
                style={{ border: "none", padding: 0, fontWeight: 600, fontSize: 15 }}
                onClick={() => setCollapsed((p) => ({ ...p, [group.key]: !p[group.key] }))}
              >
                {isCollapsed ? <ChevronRight size={16} /> : <ChevronDown size={16} />}
                {group.label}
              </button>
              <span className="muted">
                {selectedCount} / {allItems.length}
              </span>
            </div>

            {!isCollapsed && (
              <>
                <div className="row-flex" style={{ justifyContent: "space-between" }}>
                  <input
                    className="input"
                    style={{ width: 260 }}
                    placeholder="搜索当前分组字段"
                    value={groupFilters[group.key] || ""}
                    onChange={(e) => setGroupFilters((p) => ({ ...p, [group.key]: e.target.value }))}
                  />
                  <div className="row-flex">
                    <button
                      type="button"
                      className="btn"
                      onClick={() => selectAllInGroup(group.key, visibleItems)}
                    >
                      全选
                    </button>
                    <button type="button" className="btn" onClick={() => clearGroup(visibleItems)}>
                      清空
                    </button>
                  </div>
                </div>

                <div className="field-grid">
                  {visibleItems.map((f) => {
                    const isCustom = f.capabilities?.is_builtin === false;
                    return (
                      <label className="field-item" key={f.field_key}>
                        <input
                          type="checkbox"
                          checked={selectedKeys.has(f.field_key)}
                          onChange={() => toggleKey(f.field_key)}
                        />
                        <span>{f.label_i18n.zh || f.field_key}</span>
                        <span className="muted">({f.value_type})</span>
                        {f.standard_unit && <span className="badge">{f.standard_unit}</span>}
                        {isCustom && <span className="badge badge-blue">自定义</span>}
                      </label>
                    );
                  })}
                </div>
              </>
            )}
          </div>
        );
      })}

      <button
        type="button"
        className="add-custom-bar"
        onClick={() => setShowCustomForm((v) => !v)}
      >
        <Plus size={15} style={{ verticalAlign: "middle", marginRight: 6 }} />
        添加自定义字段
      </button>

      {showCustomForm && (
        <div className="card" style={{ marginTop: 12 }}>
          <h3 className="card-title" style={{ marginBottom: 12 }}>
            新增自定义外贸字段
          </h3>
          <div className="row-flex" style={{ marginBottom: 10 }}>
            <input
              className="input"
              placeholder="稳定 key（如 impeller_diameter）"
              value={customKey}
              onChange={(e) => setCustomKey(e.target.value)}
            />
            <input
              className="input"
              placeholder="中文名称（如 叶轮直径）"
              value={customZh}
              onChange={(e) => setCustomZh(e.target.value)}
            />
            <input
              className="input"
              placeholder="英文名称（如 Impeller Diameter）"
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
    </div>
  );
}
