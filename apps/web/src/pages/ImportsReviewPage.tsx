import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, CheckCheck, Trash2, Upload, X } from "lucide-react";
import { api, type ImageAssetRef } from "../api/client";
import { AuthImage } from "../components/AuthImage";

function extractCandidateImages(
  fields: Array<{ field_key: string; value: unknown }>,
): ImageAssetRef[] {
  const imgField = fields.find((f) => f.field_key === "images");
  if (!imgField || !imgField.value || typeof imgField.value !== "object") return [];
  const val = imgField.value as Record<string, unknown>;
  if (Array.isArray(val.items)) {
    return val.items.filter(
      (it): it is ImageAssetRef => !!it && typeof it === "object" && typeof (it as ImageAssetRef).url === "string",
    );
  }
  if (typeof val.url === "string") {
    return [val as unknown as ImageAssetRef];
  }
  return [];
}

export function ImportsReviewPage() {
  const queryClient = useQueryClient();
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [sourceType, setSourceType] = useState("csv");
  const [file, setFile] = useState<File | null>(null);
  const [previewImg, setPreviewImg] = useState<ImageAssetRef | null>(null);
  const [candSearch, setCandSearch] = useState("");
  const [candFilter, setCandFilter] = useState<"all" | "pending" | "flagged">("all");
  const [batchNotice, setBatchNotice] = useState<string | null>(null);
  const [editingCandId, setEditingCandId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");

  const { data: jobs = [], isLoading } = useQuery({
    queryKey: ["imports"],
    queryFn: api.listImports,
    refetchInterval: (query) => {
      const list = query.state.data ?? [];
      return list.some((j) => j.status === "queued" || j.status === "processing") ? 2000 : false;
    },
  });

  const selectedJob = jobs.find((j) => j.import_job_id === selectedJobId) ?? null;

  const { data: candidates = [] } = useQuery({
    queryKey: ["candidates", selectedJobId],
    queryFn: () => api.listCandidates(selectedJobId!),
    enabled: !!selectedJobId,
    refetchInterval:
      selectedJob && (selectedJob.status === "queued" || selectedJob.status === "processing")
        ? 2000
        : false,
  });

  const uploadMutation = useMutation({
    mutationFn: () => api.uploadImport(file!, sourceType),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["imports"] });
      setSelectedJobId(res.import_job_id);
      setFile(null);
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      jobId,
      candidateId,
      decision,
      publishImmediately,
      displayName,
    }: {
      jobId: string;
      candidateId: string;
      decision: string;
      publishImmediately: boolean;
      displayName?: string;
    }) =>
      api.reviewCandidate(jobId, {
        candidate_id: candidateId,
        decision,
        publish_immediately: publishImmediately,
        ...(displayName ? { display_name: displayName } : {}),
      }),
    onSuccess: () => {
      setEditingCandId(null);
      queryClient.invalidateQueries({ queryKey: ["candidates", selectedJobId] });
      queryClient.invalidateQueries({ queryKey: ["imports"] });
      queryClient.invalidateQueries({ queryKey: ["products"] });
    },
  });

  const deleteSourceMutation = useMutation({
    mutationFn: (jobId: string) => api.deleteImportSource(jobId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["imports"] }),
  });

  const batchReviewMutation = useMutation({
    mutationFn: ({ jobId, skipFlagged }: { jobId: string; skipFlagged: boolean }) =>
      api.reviewCandidatesBatch(jobId, { publish_immediately: true, skip_flagged: skipFlagged }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["candidates", selectedJobId] });
      queryClient.invalidateQueries({ queryKey: ["imports"] });
      queryClient.invalidateQueries({ queryKey: ["products"] });
      const failedNote = res.failed_count ? `，失败 ${res.failed_count} 条` : "";
      setBatchNotice(
        `批量发布完成：已通过并发布 ${res.approved_count} 条，跳过异常项 ${res.skipped_flagged_count} 条${failedNote}，剩余待审 ${res.remaining_pending} 条。`,
      );
    },
  });

  const candStats = useMemo(() => {
    let pending = 0;
    let flagged = 0;
    let cleanPending = 0;
    for (const c of candidates) {
      const hasWarn = (c.review_warnings?.length || 0) > 0;
      if (hasWarn) flagged += 1;
      if (c.review_status === "pending") {
        pending += 1;
        if (!hasWarn) cleanPending += 1;
      }
    }
    return { pending, flagged, cleanPending };
  }, [candidates]);

  const visibleCandidates = useMemo(() => {
    const kw = candSearch.trim().toLowerCase();
    return candidates.filter((c) => {
      if (candFilter === "pending" && c.review_status !== "pending") return false;
      if (candFilter === "flagged" && (c.review_warnings?.length || 0) === 0) return false;
      if (!kw) return true;
      const inName = c.display_name.toLowerCase().includes(kw);
      const inModel = (c.model_code || "").toLowerCase().includes(kw);
      const inFields = JSON.stringify(c.fields).toLowerCase().includes(kw);
      return inName || inModel || inFields;
    });
  }, [candidates, candFilter, candSearch]);

  return (
    <div>
      <div className="card">
        <h3 className="card-title" style={{ marginBottom: 10 }}>
          导入外贸产品资料（也支持 Codex / dsh 直接识图推送候选）
        </h3>
        <div className="row-flex">
          <select className="select" value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
            <option value="csv">CSV 表格</option>
            <option value="xlsx">Excel (.xlsx)</option>
            <option value="pdf">PDF 目录/说明书</option>
          </select>
          <input
            type="file"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          <button
            type="button"
            className="btn btn-primary"
            disabled={!file || uploadMutation.isPending}
            onClick={() => uploadMutation.mutate()}
          >
            <Upload size={14} /> 上传并入队解析
          </button>
        </div>
        {uploadMutation.isError && (
          <div className="badge-red" style={{ marginTop: 8, padding: 8 }}>
            {(uploadMutation.error as Error).message}
          </div>
        )}
      </div>

      <div className="card">
        <h3 className="card-title" style={{ marginBottom: 10 }}>
          导入任务与原始资料保留状态
        </h3>
        {isLoading && <div className="muted">加载中...</div>}
        <table className="table">
          <thead>
            <tr>
              <th>来源文件/批次</th>
              <th>类型</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {jobs.map((job) => (
              <tr key={job.import_job_id}>
                <td>
                  <strong>{job.source_label}</strong>
                  <div className="muted">{job.import_job_id}</div>
                </td>
                <td>{job.source_type}</td>
                <td>
                  <span
                    className={`badge ${
                      job.status === "published"
                        ? "badge-green"
                        : job.status === "failed"
                          ? "badge-red"
                          : "badge-amber"
                    }`}
                  >
                    {job.status}
                  </span>
                </td>
                <td className="row-flex">
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setSelectedJobId(job.import_job_id)}
                  >
                    审核候选
                  </button>
                  {job.status === "published" && (
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => deleteSourceMutation.mutate(job.import_job_id)}
                    >
                      <Trash2 size={14} /> 清理原文件
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!isLoading && jobs.length === 0 && (
              <tr>
                <td colSpan={4} className="muted">
                  暂无导入任务。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {selectedJobId && (
        <div className="card">
          <div className="card-header" style={{ marginBottom: 10 }}>
            <div>
              <h3 className="card-title">
                候选审核工作台（{selectedJob?.source_label || selectedJobId}）
              </h3>
              <div className="muted">
                共 {candidates.length} 条 · 待审 {candStats.pending} 条 · 异常/待复核 {candStats.flagged} 条
              </div>
            </div>
            {candStats.pending > 0 && (
              <div className="row-flex">
                {candStats.cleanPending > 0 && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={batchReviewMutation.isPending}
                    onClick={() => {
                      setBatchNotice(null);
                      batchReviewMutation.mutate({ jobId: selectedJobId, skipFlagged: true });
                    }}
                  >
                    <CheckCheck size={14} />{" "}
                    {batchReviewMutation.isPending
                      ? "正在批量发布..."
                      : `一键发布无异常项 (${candStats.cleanPending})`}
                  </button>
                )}
                {candStats.flagged > 0 && (
                  <button
                    type="button"
                    className="btn"
                    disabled={batchReviewMutation.isPending}
                    onClick={() => {
                      setBatchNotice(null);
                      batchReviewMutation.mutate({ jobId: selectedJobId, skipFlagged: false });
                    }}
                  >
                    全部待审强制发布 ({candStats.pending})
                  </button>
                )}
              </div>
            )}
          </div>

          {batchNotice && (
            <div className="badge-green" style={{ padding: 8, borderRadius: 6, marginBottom: 10 }}>
              {batchNotice}
            </div>
          )}
          {batchReviewMutation.isError && (
            <div className="badge-red" style={{ padding: 8, borderRadius: 6, marginBottom: 10 }}>
              批量发布失败：{(batchReviewMutation.error as Error).message}
            </div>
          )}
          {reviewMutation.isError && (
            <div className="badge-red" style={{ padding: 8, borderRadius: 6, marginBottom: 10 }}>
              审核操作失败：{(reviewMutation.error as Error).message}
            </div>
          )}

          {candidates.length > 0 && (
            <div className="row-flex" style={{ marginBottom: 12, justifyContent: "space-between" }}>
              <div className="row-flex">
                <button
                  type="button"
                  className={`btn ${candFilter === "all" ? "btn-primary" : ""}`}
                  onClick={() => setCandFilter("all")}
                >
                  全部 ({candidates.length})
                </button>
                <button
                  type="button"
                  className={`btn ${candFilter === "pending" ? "btn-primary" : ""}`}
                  onClick={() => setCandFilter("pending")}
                >
                  待审核 ({candStats.pending})
                </button>
                <button
                  type="button"
                  className={`btn ${candFilter === "flagged" ? "btn-primary" : ""}`}
                  onClick={() => setCandFilter("flagged")}
                >
                  <AlertTriangle size={13} /> 仅看异常/待复核 ({candStats.flagged})
                </button>
              </div>
              <input
                className="input"
                style={{ width: 260 }}
                placeholder="批次内搜索型号/名称/参数（如 HH-C250）"
                value={candSearch}
                onChange={(e) => setCandSearch(e.target.value)}
              />
            </div>
          )}

          {candidates.length === 0 &&
            (selectedJob && (selectedJob.status === "queued" || selectedJob.status === "processing") ? (
              <div className="muted">正在异步解析中，每 2 秒自动刷新进度...</div>
            ) : (
              <div className="badge-amber" style={{ padding: 10, borderRadius: 6, fontSize: 13 }}>
                该批次已解析完成，但未提取到可读文本或表格（常见于<strong>纯图片/扫描版 PDF 画册</strong>）。
                建议直接把这份 PDF 交给你的 Claude / Codex / Gemini 识图，并通过「检索与 MCP 设置」里的本地 MCP（
                <code>list_fields</code> → <code>push_import_candidates</code>）提取后推入此审核队列。
              </div>
            ))}
          {visibleCandidates.map((c) => {
            const warns = c.review_warnings || [];
            return (
              <div
                key={c.candidate_id}
                style={{
                  border: `1px solid ${warns.length > 0 ? "rgba(245, 158, 11, 0.35)" : "var(--border)"}`,
                  background: warns.length > 0 ? "rgba(245, 158, 11, 0.06)" : "var(--surface-2)",
                  borderRadius: 8,
                  padding: 12,
                  marginBottom: 10,
                }}
              >
                {warns.length > 0 && (
                  <div
                    className="badge-amber"
                    style={{ padding: "6px 10px", borderRadius: 6, marginBottom: 8, fontSize: 12 }}
                  >
                    <AlertTriangle size={13} style={{ verticalAlign: "-2px", marginRight: 4 }} />
                    {warns.map((w) => w.message).join("；")}
                  </div>
                )}
              <div className="card-header" style={{ marginBottom: 6 }}>
                <div>
                  <strong>{c.display_name}</strong>{" "}
                  {c.model_code && <span className="badge">{c.model_code}</span>}{" "}
                  <span className="badge badge-blue">{c.review_status}</span>
                </div>
                <div className="muted">
                  来源定位：{JSON.stringify(c.source_locator)} | 置信度：{c.confidence ?? "-"}
                </div>
              </div>
              <div className="muted" style={{ marginBottom: 8 }}>
                候选字段：
                {c.fields
                  .filter((f) => f.field_key !== "images")
                  .map((f) =>
                    `${f.field_key}=${typeof f.value === "object" ? JSON.stringify(f.value) : String(f.value)}`,
                  )
                  .join("；") || "无"}
              </div>
              {(() => {
                const imgs = extractCandidateImages(c.fields);
                if (imgs.length === 0) return null;
                return (
                  <div className="row-flex" style={{ marginBottom: 10, gap: 10 }}>
                    {imgs.map((img) => (
                      <div
                        key={img.asset_id}
                        style={{
                          border: "1px solid var(--border)",
                          borderRadius: 8,
                          padding: 6,
                          background: "var(--surface)",
                          cursor: "pointer",
                        }}
                        onClick={() => setPreviewImg(img)}
                      >
                        <AuthImage
                          src={img.url}
                          alt={img.caption || c.display_name}
                          style={{
                            width: 84,
                            height: 84,
                            objectFit: "contain",
                            display: "block",
                            background: "rgba(255, 255, 255, 0.94)",
                            borderRadius: 5,
                          }}
                        />
                        <div className="muted" style={{ textAlign: "center", marginTop: 4 }}>
                          {img.role || "product_photo"}
                        </div>
                      </div>
                    ))}
                  </div>
                );
              })()}
              {c.review_status === "pending" && (
                <div>
                  {editingCandId === c.candidate_id && (
                    <div className="row-flex" style={{ marginBottom: 8 }}>
                      <input
                        className="input"
                        style={{ flex: 1, minWidth: 220 }}
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        placeholder="修正产品名称"
                      />
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={!editName.trim() || reviewMutation.isPending}
                        onClick={() =>
                          reviewMutation.mutate({
                            jobId: selectedJobId,
                            candidateId: c.candidate_id,
                            decision: "edit",
                            publishImmediately: true,
                            displayName: editName.trim(),
                          })
                        }
                      >
                        <Check size={14} /> 保存修正并发布
                      </button>
                      <button type="button" className="btn" onClick={() => setEditingCandId(null)}>
                        取消
                      </button>
                    </div>
                  )}
                  <div className="row-flex">
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={reviewMutation.isPending}
                      onClick={() =>
                        reviewMutation.mutate({
                          jobId: selectedJobId,
                          candidateId: c.candidate_id,
                          decision: "approve",
                          publishImmediately: true,
                        })
                      }
                    >
                      <Check size={14} /> 审核通过并发布正式版本
                    </button>
                    {editingCandId !== c.candidate_id && (
                      <button
                        type="button"
                        className="btn"
                        onClick={() => {
                          setEditingCandId(c.candidate_id);
                          setEditName(c.display_name);
                        }}
                      >
                        修改名称并发布
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-danger"
                      disabled={reviewMutation.isPending}
                      onClick={() =>
                        reviewMutation.mutate({
                          jobId: selectedJobId,
                          candidateId: c.candidate_id,
                          decision: "reject",
                          publishImmediately: false,
                        })
                      }
                    >
                      <X size={14} /> 拒绝候选
                    </button>
                  </div>
                </div>
              )}
              </div>
            );
          })}
        </div>
      )}

      {previewImg && (
        <div
          onClick={() => setPreviewImg(null)}
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(15, 23, 42, 0.72)",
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
              border: "1px solid var(--border-strong)",
              borderRadius: 12,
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
              <div>
                <strong>{previewImg.caption || previewImg.filename || previewImg.asset_id}</strong>{" "}
                {previewImg.role && <span className="badge badge-blue">{previewImg.role}</span>}
              </div>
              <button type="button" className="btn" onClick={() => setPreviewImg(null)}>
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
