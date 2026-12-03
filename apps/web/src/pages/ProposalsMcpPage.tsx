import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Copy } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";

const MCP_STDIO_SNIPPET = JSON.stringify(
  {
    mcpServers: {
      superwiki: {
        command: "uv",
        args: ["run", "--project", "services/core", "python", "-m", "superwiki_core.api.mcp_server"],
      },
    },
  },
  null,
  2,
);

export function ProposalsMcpPage() {
  const queryClient = useQueryClient();
  const [copied, setCopied] = useState(false);

  const { data: proposals = [], isLoading } = useQuery({
    queryKey: ["proposals"],
    queryFn: api.listProposals,
  });

  const confirmMutation = useMutation({
    mutationFn: (proposalId: string) => api.confirmProposal(proposalId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["proposals"] });
      queryClient.invalidateQueries({ queryKey: ["products"] });
    },
  });

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">本地 MCP 连接配置（Codex / Claude / Gemini / dsh）</h3>
            <div className="muted">
              支持只读检索/比较/匹配/预设工作流，以及受控推入导入候选（push_import_candidates）与修改提案（create_proposal）。
            </div>
          </div>
          <button
            type="button"
            className="btn"
            onClick={() => {
              navigator.clipboard?.writeText(MCP_STDIO_SNIPPET);
              setCopied(true);
              setTimeout(() => setCopied(false), 2000);
            }}
          >
            <Copy size={14} /> {copied ? "已复制" : "复制配置"}
          </button>
        </div>
        <pre className="pre-box">{MCP_STDIO_SNIPPET}</pre>
      </div>

      <div className="card">
        <h3 className="card-title" style={{ marginBottom: 12 }}>
          Agent 修改提案与差异预览（必须由管理者在界面确认后才发布）
        </h3>
        {isLoading && <div className="muted">加载中...</div>}
        {confirmMutation.isError && (
          <div className="badge-red" style={{ padding: 8, marginBottom: 10 }}>
            {(confirmMutation.error as Error).message}
          </div>
        )}
        {proposals.map((p) => (
          <div
            key={p.proposal_id}
            style={{
              border: "1px solid var(--border)",
              borderRadius: 8,
              padding: 14,
              marginBottom: 12,
            }}
          >
            <div className="card-header" style={{ marginBottom: 8 }}>
              <div>
                <strong>{p.summary}</strong>{" "}
                <span
                  className={`badge ${
                    p.status === "confirmed"
                      ? "badge-green"
                      : p.status === "conflicted"
                        ? "badge-red"
                        : "badge-amber"
                  }`}
                >
                  {p.status}
                </span>
              </div>
              <span className="muted">哈希：{p.content_hash.slice(0, 12)}...</span>
            </div>

            <div style={{ marginBottom: 10 }}>
              {p.diff_preview.map((d, idx) => (
                <div key={idx} style={{ marginBottom: 4 }}>
                  <span className={`diff-${d.change_type}`}>{d.change_type}</span>{" "}
                  <strong>{d.field_key}</strong>：{JSON.stringify(d.before)} →{" "}
                  <strong>{JSON.stringify(d.after)}</strong> {d.unit || ""}
                </div>
              ))}
            </div>

            {p.status === "pending_review" && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={confirmMutation.isPending}
                onClick={() => confirmMutation.mutate(p.proposal_id)}
              >
                <CheckCircle2 size={14} /> 确认差异并发布新版本
              </button>
            )}
          </div>
        ))}
        {!isLoading && proposals.length === 0 && (
          <div className="muted">暂无 Agent 提交的修改提案。</div>
        )}
      </div>
    </div>
  );
}
