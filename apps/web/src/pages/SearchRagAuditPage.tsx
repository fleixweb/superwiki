import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertCircle, Play, Search } from "lucide-react";
import { api } from "../api/client";

export function SearchRagAuditPage() {
  const [query, setQuery] = useState("");
  const [workflowKey, setWorkflowKey] = useState("product_qa");

  const searchMutation = useMutation({
    mutationFn: () => api.search(query),
  });

  const workflowMutation = useMutation({
    mutationFn: () => api.runWorkflow(workflowKey, query),
  });

  const { data: auditLogs = [] } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: api.listAuditLogs,
  });

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <h3 className="card-title">混合检索 & 预设 RAG 工作流测试</h3>
          <span className="muted">仅检索已发布正式版本，自动保留未知项并输出字段级证据</span>
        </div>
        <div className="row-flex" style={{ marginBottom: 14 }}>
          <input
            className="input"
            style={{ flex: 1, minWidth: 240 }}
            placeholder="输入中文或英文关键词 / 型号（如 240kW 柴油发电机 或 TCD-300）"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && query.trim()) searchMutation.mutate();
            }}
          />
          <button
            type="button"
            className="btn btn-primary"
            disabled={!query.trim() || searchMutation.isPending}
            onClick={() => searchMutation.mutate()}
          >
            <Search size={14} /> 混合检索
          </button>
          <select
            className="select"
            value={workflowKey}
            onChange={(e) => setWorkflowKey(e.target.value)}
          >
            <option value="product_qa">产品问答 (product_qa)</option>
            <option value="product_description_draft">产品描述草稿</option>
            <option value="customer_reply_draft">客户回复草稿</option>
            <option value="quotation_prep">报价前资料整理</option>
          </select>
          <button
            type="button"
            className="btn"
            disabled={!query.trim() || workflowMutation.isPending}
            onClick={() => workflowMutation.mutate()}
          >
            <Play size={14} /> 运行工作流
          </button>
        </div>

        {searchMutation.isError && (
          <div className="badge badge-red" style={{ marginBottom: 12 }}>
            检索失败：{(searchMutation.error as Error).message}
          </div>
        )}
        {workflowMutation.isError && (
          <div className="badge badge-red" style={{ marginBottom: 12 }}>
            工作流运行失败：{(workflowMutation.error as Error).message}
          </div>
        )}

        {searchMutation.data && (
          <div style={{ marginBottom: 16 }}>
            <div className="muted" style={{ marginBottom: 8 }}>
              命中 {searchMutation.data.total} 条产品（策略：
              <span className="mono-chip" style={{ marginLeft: 4 }}>
                {searchMutation.data.strategy_used}
              </span>
              ）
            </div>
            {searchMutation.data.items.map((item) => (
              <div
                key={item.product_version_id}
                style={{
                  borderTop: "1px solid var(--border)",
                  padding: "12px 0",
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                }}
              >
                <div className="row-flex" style={{ justifyContent: "space-between" }}>
                  <div className="row-flex" style={{ gap: 8 }}>
                    <strong style={{ fontSize: 14 }}>{item.display_name}</strong>
                    {item.model_code && <span className="mono-chip">{item.model_code}</span>}
                    <span className="mono-chip">v{item.version_number}</span>
                    <span className="status-dot-label">
                      <span className="dot dot-green" /> 已发布
                    </span>
                  </div>
                  <span className="muted">相关度 {item.score.toFixed(3)}</span>
                </div>

                {item.matched_fields && item.matched_fields.length > 0 && (
                  <div className="row-flex" style={{ gap: 6 }}>
                    {item.matched_fields.slice(0, 6).map((mf, idx) => (
                      <span key={`${mf.field_key}-${idx}`} className="badge">
                        <span style={{ color: "var(--muted)" }}>{mf.label || mf.field_key}:</span>
                        <span>
                          {typeof mf.value === "object" ? JSON.stringify(mf.value) : String(mf.value)}
                          {mf.unit ? ` ${mf.unit}` : ""}
                        </span>
                      </span>
                    ))}
                  </div>
                )}

                {item.filter_evaluation?.unknown && item.filter_evaluation.unknown.length > 0 && (
                  <div className="muted" style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    <span className="dot dot-amber" />
                    待确认项：{item.filter_evaluation.unknown.map((u) => u.field_key).join("、")}
                  </div>
                )}

                {item.matched_blocks.length > 0 && (
                  <div className="muted" style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                    {item.matched_blocks[0].snippet}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {workflowMutation.data && (
          <div style={{ borderTop: "1px solid var(--border)", paddingTop: 14 }}>
            <div className="row-flex" style={{ marginBottom: 10 }}>
              <span className="mono-chip">{workflowMutation.data.workflow_key}</span>
              <span className="badge">{workflowMutation.data.answer_type}</span>
              {workflowMutation.data.is_draft && (
                <span className="status-dot-label">
                  <span className="dot dot-amber" /> 草稿（未改动正式产品）
                </span>
              )}
            </div>
            <pre className="pre-box">{workflowMutation.data.content}</pre>

            {workflowMutation.data.evidence_gaps && workflowMutation.data.evidence_gaps.length > 0 && (
              <div className="alert-banner" style={{ marginTop: 10 }}>
                <AlertCircle size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <strong>证据缺口（待核实）：</strong>
                  {workflowMutation.data.evidence_gaps.join("；")}
                </div>
              </div>
            )}

            {workflowMutation.data.citations.length > 0 && (
              <div className="row-flex" style={{ marginTop: 10, gap: 6 }}>
                <span className="muted">引用来源：</span>
                {workflowMutation.data.citations.map((c) => (
                  <span key={c.product_version_id} className="badge">
                    {c.product_name}
                    {c.model_code ? ` · ${c.model_code}` : ""}
                    {c.version_number ? ` · v${c.version_number}` : ""}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <div className="card-header" style={{ padding: "16px 20px 12px", marginBottom: 0 }}>
          <h3 className="card-title">关键操作审计时间线</h3>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th style={{ paddingLeft: 20 }}>时间</th>
              <th>调用者</th>
              <th>操作</th>
              <th>对象</th>
              <th style={{ paddingRight: 20 }}>结果</th>
            </tr>
          </thead>
          <tbody>
            {auditLogs.map((log) => (
              <tr key={log.id}>
                <td className="muted" style={{ paddingLeft: 20 }}>
                  {log.occurred_at.slice(0, 19).replace("T", " ")}
                </td>
                <td>{log.actor_type}</td>
                <td>
                  <span className="mono-chip">{log.action}</span>
                </td>
                <td className="muted">
                  {log.resource_type} {log.resource_id ? `(${log.resource_id.slice(0, 8)}...)` : ""}
                </td>
                <td style={{ paddingRight: 20 }}>
                  <span className="status-dot-label">
                    <span
                      className={`dot ${log.outcome === "success" ? "dot-green" : "dot-red"}`}
                    />
                    {log.outcome}
                  </span>
                </td>
              </tr>
            ))}
            {auditLogs.length === 0 && (
              <tr>
                <td colSpan={5} className="muted" style={{ padding: 24, textAlign: "center" }}>
                  暂无审计记录。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
