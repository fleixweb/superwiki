import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Play, Search } from "lucide-react";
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
        <h3 className="card-title" style={{ marginBottom: 10 }}>
          混合检索 & 预设 RAG 工作流测试（仅读取已发布版本）
        </h3>
        <div className="row-flex" style={{ marginBottom: 12 }}>
          <input
            className="input"
            style={{ flex: 1, minWidth: 240 }}
            placeholder="输入中文或英文关键词 / 型号（如 离心水泵 或 3000X）"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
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
          <div className="badge-red" style={{ padding: 8, borderRadius: 6, marginBottom: 10 }}>
            检索失败：{(searchMutation.error as Error).message}
          </div>
        )}
        {workflowMutation.isError && (
          <div className="badge-red" style={{ padding: 8, borderRadius: 6, marginBottom: 10 }}>
            工作流运行失败：{(workflowMutation.error as Error).message}
          </div>
        )}

        {searchMutation.data && (
          <div style={{ marginBottom: 12 }}>
            <div className="muted" style={{ marginBottom: 6 }}>
              检索命中 {searchMutation.data.total} 条（策略：{searchMutation.data.strategy_used}）
            </div>
            {searchMutation.data.items.map((item) => (
              <div
                key={item.product_version_id}
                style={{ borderTop: "1px solid var(--border)", padding: "8px 0" }}
              >
                <strong>{item.display_name}</strong>{" "}
                {item.model_code && <span className="badge">{item.model_code}</span>}{" "}
                <span className="badge badge-green">v{item.version_number} 已发布</span>{" "}
                <span className="muted">score: {item.score}</span>
              </div>
            ))}
          </div>
        )}

        {workflowMutation.data && (
          <div style={{ borderTop: "1px solid var(--border)", paddingTop: 12 }}>
            <div className="row-flex" style={{ marginBottom: 6 }}>
              <span className="badge badge-blue">{workflowMutation.data.workflow_key}</span>
              <span className="badge">{workflowMutation.data.answer_type}</span>
              {workflowMutation.data.is_draft && (
                <span className="badge badge-amber">草稿（未改动正式产品）</span>
              )}
            </div>
            <pre className="pre-box">{workflowMutation.data.content}</pre>
          </div>
        )}
      </div>

      <div className="card">
        <h3 className="card-title" style={{ marginBottom: 10 }}>
          关键操作审计时间线
        </h3>
        <table className="table">
          <thead>
            <tr>
              <th>时间</th>
              <th>调用者</th>
              <th>操作</th>
              <th>对象</th>
              <th>结果</th>
            </tr>
          </thead>
          <tbody>
            {auditLogs.map((log) => (
              <tr key={log.id}>
                <td className="muted">{log.occurred_at.slice(0, 19).replace("T", " ")}</td>
                <td>{log.actor_type}</td>
                <td>
                  <code>{log.action}</code>
                </td>
                <td className="muted">
                  {log.resource_type} {log.resource_id ? `(${log.resource_id.slice(0, 8)}...)` : ""}
                </td>
                <td>
                  <span className={`badge ${log.outcome === "success" ? "badge-green" : "badge-red"}`}>
                    {log.outcome}
                  </span>
                </td>
              </tr>
            ))}
            {auditLogs.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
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
