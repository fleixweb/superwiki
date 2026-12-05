import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Check,
  Eye,
  GitPullRequest,
  Lock,
  ShieldCheck,
} from "lucide-react";
import { api } from "../api/client";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "../components/ui/dialog";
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
import { formatDate, statusLabel } from "../lib/presentation";

export function ProposalsMcpPage() {
  const queryClient = useQueryClient();
  const { navigate } = useWorkspace();
  const [selectedId, setSelectedId] = useState("");
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const proposalsQuery = useQuery({
    queryKey: ["proposals"],
    queryFn: api.listProposals,
  });
  const productsQuery = useQuery({
    queryKey: ["products"],
    queryFn: api.listProducts,
  });
  const fieldsQuery = useQuery({
    queryKey: ["fields"],
    queryFn: api.listFields,
  });
  const proposals = proposalsQuery.data || [];
  const visible = proposals.filter(
    (p) =>
      (status === "all" || p.status === status) &&
      `${p.summary} ${p.product_id} ${(productsQuery.data || []).find((product) => product.product_id === p.product_id)?.display_name || ""}`
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  const selected =
    visible.find((p) => p.proposal_id === selectedId) || visible[0];
  const product = productsQuery.data?.find(
    (p) => p.product_id === selected?.product_id,
  );
  const detailQuery = useQuery({
    queryKey: ["product-detail", selected?.product_id, "internal"],
    queryFn: () => api.getProductDetail(selected!.product_id, "internal"),
    enabled: !!selected,
  });
  const baseVersion = detailQuery.data?.versions.find(
    (v) => v.version_id === selected?.base_version_id,
  );
  const currentVersion = detailQuery.data?.versions.find(
    (v) => v.version_id === product?.current_published_version_id,
  );
  const staleBase =
    !!selected &&
    !!product?.current_published_version_id &&
    product.current_published_version_id !== selected.base_version_id;
  const confirm = useMutation({
    mutationFn: (id: string) => api.confirmProposal(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["proposals"] });
      void queryClient.invalidateQueries({ queryKey: ["products"] });
      void queryClient.invalidateQueries({ queryKey: ["product-detail"] });
      setConfirmOpen(false);
    },
  });
  const openConfirm = () => {
    confirm.reset();
    setConfirmOpen(true);
  };

  return (
    <div className="page-pad proposals-page">
      <PageActions>
        <button
          className="btn"
          disabled={!selected || selected.status !== "pending_review"}
          onClick={openConfirm}
        >
          <Eye size={14} />
          预览发布影响
        </button>
      </PageActions>
      <PageHeading
        title="修改审核"
        description={
          selected ? (
            <>
              提案 {selected.proposal_id.slice(0, 8)} ·{" "}
              {formatDate(selected.created_at, true)} · 来自外部 AI 工具
            </>
          ) : (
            "逐项核对修改内容与依据，再发布正式版本"
          )
        }
      />
      <div className="proposal-selector">
        <input
          className="input grow"
          aria-label="搜索修改提案"
          placeholder="搜索产品名称或提案摘要"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="select"
          aria-label="提案状态"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="all">全部状态</option>
          <option value="pending_review">待人工审核</option>
          <option value="confirmed">已确认</option>
          <option value="rejected">已拒绝</option>
        </select>
        <select
          className="select grow"
          aria-label="选择修改提案"
          value={selected?.proposal_id || ""}
          onChange={(e) => setSelectedId(e.target.value)}
        >
          {!visible.length && <option value="">暂无提案</option>}
          {visible.map((p) => (
            <option key={p.proposal_id} value={p.proposal_id}>
              {p.summary} · {statusLabel(p.status)}
            </option>
          ))}
        </select>
      </div>
      <ErrorNotice
        error={proposalsQuery.error || productsQuery.error || fieldsQuery.error}
        retry={() => void proposalsQuery.refetch()}
      />
      <ErrorNotice error={detailQuery.error || confirm.error} />
      {proposalsQuery.isLoading && <LoadingRows />}
      {!proposalsQuery.isLoading && !proposalsQuery.error && !selected && (
        <EmptyState title={search ? "没有匹配的修改提案" : "当前没有修改提案"}>
          外部 AI 工具提交的结构化修改会在此等待人工审核。
        </EmptyState>
      )}
      {selected && (
        <>
          <div className="identity-panel">
            <div>
              <h2>
                {product?.display_name ||
                  detailQuery.data?.display_name ||
                  "产品身份"}
              </h2>
              <p>
                {product?.model_code ||
                  detailQuery.data?.model_code ||
                  selected.product_id}{" "}
                · 当前正式{" "}
                {currentVersion
                  ? `v${currentVersion.version_number}`
                  : product?.current_published_version_id
                    ? "已发布"
                    : "尚未发布"}{" "}
                · 提案基于{" "}
                {baseVersion
                  ? `v${baseVersion.version_number}`
                  : selected.base_version_id.slice(0, 8)}
              </p>
            </div>
            <div className="row-flex">
              <Status
                tone={
                  selected.status === "pending_review"
                    ? "warning"
                    : selected.status === "rejected"
                      ? "error"
                      : "neutral"
                }
              >
                {statusLabel(selected.status)}
              </Status>
              <button
                className="btn"
                onClick={() => navigate("products", selected.product_id)}
              >
                <ArrowUpRight size={14} />
                打开产品
              </button>
            </div>
          </div>
          <div className="notice">
            <GitPullRequest size={16} />
            <span>
              提案拟修改 {selected.diff_preview.length}{" "}
              个字段。依据核对完成后，确认操作将发布新正式版本。
            </span>
          </div>
          {staleBase && (
            <div className="notice">
              <span className="dot dot-red" />
              <span>
                当前正式版本与提案基准不同，提交时服务将重新校验版本冲突。
              </span>
            </div>
          )}
          <div className="proposal-layout">
            <div className="proposal-main">
              <div className="section-heading">
                <h2>修改差异</h2>
                <span className="muted">{selected.diff_preview.length} 项</span>
              </div>
              <div className="table-frame">
                <table className="table diff-table">
                  <thead>
                    <tr>
                      <th>字段</th>
                      <th>基准值</th>
                      <th>提案新值</th>
                      <th>变更类型</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selected.diff_preview.map((diff, index) => (
                      <tr key={`${diff.field_key}-${index}`}>
                        <td>
                          <strong>
                            {fieldsQuery.data?.find(
                              (f) => f.field_key === diff.field_key,
                            )?.label_i18n.zh || diff.field_key}
                          </strong>
                          <div className="field-key">{diff.field_key}</div>
                        </td>
                        <td>
                          <ValueText value={diff.before} />
                        </td>
                        <td>
                          <ValueText value={diff.after} unit={diff.unit} />
                        </td>
                        <td>
                          <Status
                            tone={
                              diff.change_type === "removed"
                                ? "error"
                                : "warning"
                            }
                          >
                            {(
                              {
                                added: "新增",
                                modified: "修改",
                                removed: "移除",
                              } as Record<string, string>
                            )[diff.change_type] || diff.change_type}
                          </Status>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <section className="proposal-reason">
                <h2>修改理由</h2>
                <p>{selected.summary}</p>
              </section>
              <div className="notice">
                <span>
                  原值与新值来自提案差异预览。单独的原值单位、证书与字段来源未由当前提案接口提供，请结合原资料核实。
                </span>
              </div>
              <p className="verification-note">
                <ShieldCheck size={15} />
                内容指纹用于校验提案内容未变化，不代表事实已核实。
              </p>
              <div className="hash-note">
                <span className="muted">内容指纹</span>
                <code>{selected.content_hash}</code>
              </div>
            </div>
            <aside className="info-sidebar proposal-evidence">
              <section>
                <h3>修改依据</h3>
                <p>{selected.summary}</p>
                <p className="muted">— 未提供可定位的原件引用</p>
                <div className="sidebar-note">
                  <Lock size={13} />
                  <span>审核内容仅供内部核对。</span>
                </div>
              </section>
              <section>
                <h3>元信息摘要</h3>
                <div className="meta-rows">
                  <div>
                    <span>创建时间</span>
                    <strong>{formatDate(selected.created_at, true)}</strong>
                  </div>
                  <div>
                    <span>基准版本</span>
                    <strong>
                      {baseVersion
                        ? `v${baseVersion.version_number}`
                        : selected.base_version_id.slice(0, 8)}
                    </strong>
                  </div>
                  <div>
                    <span>字段变更</span>
                    <strong>{selected.diff_preview.length} 项</strong>
                  </div>
                </div>
              </section>
              <section>
                <h3>待确认信息</h3>
                <Status tone="warning">依据需人工核对</Status>
                <p className="muted">
                  当前接口支持确认发布。拒绝与退回补充尚无接口，暂不提供伪操作。
                </p>
              </section>
            </aside>
          </div>
          <footer className="action-footer">
            <span className="muted">
              {selected.status === "pending_review"
                ? "确认后生成新正式版本，原版本保留在历史中。"
                : `此提案${statusLabel(selected.status)}`}
            </span>
            {selected.status === "pending_review" && (
              <button className="btn" onClick={openConfirm}>
                <Eye size={14} />
                预览发布影响
              </button>
            )}
          </footer>
        </>
      )}
      <Dialog
        open={confirmOpen}
        onOpenChange={(open) => !confirm.isPending && setConfirmOpen(open)}
      >
        <DialogContent>
          <DialogTitle className="dialog-title">确认差异并发布</DialogTitle>
          <DialogDescription className="dialog-description">
            将「{product?.display_name || selected?.product_id}」的{" "}
            {selected?.diff_preview.length || 0}{" "}
            项变更发布为新正式版本。公开字段可供外部 AI 工具使用。
          </DialogDescription>
          <div className="publish-scope">
            {selected?.diff_preview.map((diff, index) => (
              <div key={`${diff.field_key}-${index}`}>
                <span>
                  {fieldsQuery.data?.find((f) => f.field_key === diff.field_key)
                    ?.label_i18n.zh || diff.field_key}
                </span>
                <ValueText value={diff.after} unit={diff.unit} />
              </div>
            ))}
          </div>
          <p className="muted">
            服务将校验提案内容指纹与基准版本。内部字段继续按可见性规则隔离。
          </p>
          <ErrorNotice error={confirm.error} />
          <div className="dialog-footer">
            <button
              className="btn"
              disabled={confirm.isPending}
              onClick={() => setConfirmOpen(false)}
            >
              取消
            </button>
            <button
              className="btn btn-primary"
              disabled={confirm.isPending || !selected}
              onClick={() => selected && confirm.mutate(selected.proposal_id)}
            >
              <Check size={14} />
              {confirm.isPending ? "发布中…" : "确认并发布"}
            </button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
