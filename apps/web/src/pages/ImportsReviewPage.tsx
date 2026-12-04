import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Trash2, Upload, X } from "lucide-react";
import { api, resolveAssetUrl, type ImageAssetRef } from "../api/client";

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
    }: {
      jobId: string;
      candidateId: string;
      decision: string;
      publishImmediately: boolean;
    }) =>
      api.reviewCandidate(jobId, {
        candidate_id: candidateId,
        decision,
        publish_immediately: publishImmediately,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["candidates", selectedJobId] });
      queryClient.invalidateQueries({ queryKey: ["imports"] });
      queryClient.invalidateQueries({ queryKey: ["products"] });
    },
  });

  const deleteSourceMutation = useMutation({
    mutationFn: (jobId: string) => api.deleteImportSource(jobId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["imports"] }),
  });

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
          <h3 className="card-title" style={{ marginBottom: 10 }}>
            候选审核工作台（批次：{selectedJobId}）
          </h3>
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
          {candidates.map((c) => (
            <div
              key={c.candidate_id}
              style={{
                border: "1px solid var(--border)",
                borderRadius: 8,
                padding: 12,
                marginBottom: 10,
              }}
            >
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
                          background: "#fff",
                          cursor: "pointer",
                        }}
                        onClick={() => setPreviewImg(img)}
                      >
                        <img
                          src={resolveAssetUrl(img.url)}
                          alt={img.caption || c.display_name}
                          style={{ width: 84, height: 84, objectFit: "contain", display: "block" }}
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
              )}
            </div>
          ))}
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
              background: "#fff",
              borderRadius: 12,
              padding: 16,
              maxWidth: "85vw",
              maxHeight: "88vh",
              display: "flex",
              flexDirection: "column",
              gap: 10,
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
            <img
              src={resolveAssetUrl(previewImg.url)}
              alt={previewImg.caption || "preview"}
              style={{ maxWidth: "80vw", maxHeight: "75vh", objectFit: "contain", borderRadius: 6 }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
