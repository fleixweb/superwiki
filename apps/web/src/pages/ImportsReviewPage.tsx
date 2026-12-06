import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Check,
  ChevronLeft,
  ChevronRight,
  FileStack,
  ListChecks,
  Lock,
  Search,
  Trash2,
  Upload,
  X,
  ZoomIn,
} from "lucide-react";
import { api, type ImageAssetRef } from "../api/client";
import { AuthImage } from "../components/AuthImage";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "../components/ui/dialog";
import { PageActions, PageHeading } from "../components/Workspace";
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
  formatDate,
  statusLabel,
} from "../lib/presentation";

type FieldEdit = { value: string; unit: string };
export function ImportsReviewPage() {
  const queryClient = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);
  const [candidateId, setCandidateId] = useState<string | null>(null);
  const [sourceType, setSourceType] = useState("csv");
  const [file, setFile] = useState<File | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [batchOpen, setBatchOpen] = useState(false);
  const [manageOpen, setManageOpen] = useState(false);
  const [skipFlagged, setSkipFlagged] = useState(true);
  const [preview, setPreview] = useState<ImageAssetRef | null>(null);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("all");
  const [edits, setEdits] = useState<Record<string, Record<string, FieldEdit>>>(
    {},
  );
  const [names, setNames] = useState<Record<string, string>>({});
  const [editingName, setEditingName] = useState<string | null>(null);
  const [formError, setFormError] = useState("");
  const [notice, setNotice] = useState("");
  const jobsQuery = useQuery({
    queryKey: ["imports"],
    queryFn: api.listImports,
    refetchInterval: (query) =>
      (query.state.data || []).some((j) =>
        ["queued", "processing"].includes(j.status),
      )
        ? 2000
        : false,
  });
  const jobs = jobsQuery.data || [];
  const selectedJob = jobs.find((j) => j.import_job_id === jobId) || jobs[0];
  const currentJobId = selectedJob?.import_job_id;
  const processing =
    !!selectedJob && ["queued", "processing"].includes(selectedJob.status);
  const candidatesQuery = useQuery({
    queryKey: ["candidates", currentJobId],
    queryFn: () => api.listCandidates(currentJobId!),
    enabled: !!currentJobId,
    refetchInterval: processing ? 2000 : false,
  });
  const fieldsQuery = useQuery({
    queryKey: ["fields"],
    queryFn: api.listFields,
  });
  const fieldsMap = useMemo(
    () => new Map((fieldsQuery.data || []).map((f) => [f.field_key, f])),
    [fieldsQuery.data],
  );
  const candidates = candidatesQuery.data || [];
  const pending = candidates.filter((c) => c.review_status === "pending");
  const flagged = pending.filter((c) => (c.review_warnings?.length || 0) > 0);
  const clean = pending.filter((c) => !c.review_warnings?.length);
  const visible = candidates.filter(
    (c) =>
      (filter === "all" ||
        (filter === "pending" && c.review_status === "pending") ||
        (filter === "flagged" && !!c.review_warnings?.length)) &&
      `${c.display_name} ${c.model_code || ""} ${JSON.stringify(c.fields)}`
        .toLowerCase()
        .includes(search.toLowerCase().trim()),
  );
  const selected =
    visible.find((c) => c.candidate_id === candidateId) || visible[0];
  const index = selected ? visible.indexOf(selected) : -1;
  const images = extractImages(
    selected?.fields.find((f) => f.field_key === "images")?.value,
  );
  const currentEdits = selected ? edits[selected.candidate_id] || {} : {};
  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["candidates"] });
    void queryClient.invalidateQueries({ queryKey: ["imports"] });
    void queryClient.invalidateQueries({ queryKey: ["products"] });
  };
  const upload = useMutation({
    mutationFn: () => api.uploadImport(file!, sourceType),
    onSuccess: (result) => {
      invalidate();
      setJobId(result.import_job_id);
      setCandidateId(null);
      setFile(null);
      setUploadOpen(false);
    },
  });
  const review = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api.reviewCandidate(currentJobId!, payload),
    onSuccess: () => {
      invalidate();
      setEditingName(null);
      if (selected) {
        setEdits((old) => {
          const next = { ...old };
          delete next[selected.candidate_id];
          return next;
        });
        setNames((old) => {
          const next = { ...old };
          delete next[selected.candidate_id];
          return next;
        });
      }
      setNotice("审核结果已保存。");
    },
  });
  const deleteSource = useMutation({
    mutationFn: (id: string) => api.deleteImportSource(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
      setNotice("原文件清理请求已完成，已入库的结构化字段保留。");
    },
  });
  const batch = useMutation({
    mutationFn: () =>
      api.reviewCandidatesBatch(currentJobId!, {
        publish_immediately: true,
        skip_flagged: skipFlagged,
      }),
    onSuccess: invalidate,
  });
  const reviewSelected = (publish: boolean, reject = false) => {
    if (!selected) return;
    try {
      const editedFields = selected.fields.map((field) => {
        const edit = currentEdits[field.field_key];
        if (!edit) return field;
        let value: unknown = edit.value;
        if (
          typeof field.value === "number" ||
          fieldsMap.get(field.field_key)?.value_type === "number"
        ) {
          value = edit.value.trim() ? Number(edit.value) : null;
          if (value !== null && !Number.isFinite(value))
            throw new Error(`${field.field_key} 需要有效数值`);
        } else if (typeof field.value === "boolean") {
          value = edit.value === "true";
        } else if (typeof field.value === "object" && field.value !== null)
          value = JSON.parse(edit.value);
        return { ...field, value, unit: edit.unit || null };
      });
      setFormError("");
      setNotice("");
      const edited =
        Object.keys(currentEdits).length > 0 ||
        names[selected.candidate_id] !== undefined;
      review.mutate({
        candidate_id: selected.candidate_id,
        decision: reject ? "reject" : edited ? "edit" : "approve",
        publish_immediately: publish,
        ...(!reject && edited
          ? {
              edited_fields: editedFields,
              display_name: (
                names[selected.candidate_id] || selected.display_name
              ).trim(),
            }
          : {}),
      });
    } catch (error) {
      setFormError(`请检查修正内容：${(error as Error).message}`);
    }
  };
  const setField = (key: string, value: FieldEdit) =>
    selected &&
    setEdits((old) => ({
      ...old,
      [selected.candidate_id]: { ...old[selected.candidate_id], [key]: value },
    }));
  const switchJob = (id: string) => {
    setJobId(id);
    setCandidateId(null);
    setNotice("");
    setSearch("");
  };
  const operationPending = review.isPending || batch.isPending;

  return (
    <div className="page-pad review-page">
      <PageActions>
        <button className="btn" onClick={() => setManageOpen(true)}>
          <FileStack size={14} />
          批次管理
        </button>
        <button className="btn" onClick={() => setUploadOpen(true)}>
          <Upload size={14} />
          导入资料
        </button>
      </PageActions>
      <PageHeading
        title="资料审核"
        description={
          selectedJob ? (
            <>
              {selectedJob.source_label} · {statusLabel(selectedJob.status)} ·
              候选 {candidatesQuery.isLoading ? "—" : candidates.length} 条
            </>
          ) : (
            "导入原始资料，对照结构化字段审核"
          )
        }
      />
      <div className="review-toolbar">
        <div className="row-flex">
          <span className="muted">
            待审 {candidatesQuery.isLoading ? "—" : pending.length}
          </span>
          {flagged.length > 0 && (
            <Status tone="warning">待人工确认 {flagged.length}</Status>
          )}
          <span className="muted">
            {selected
              ? `当前候选 ${index + 1} / ${visible.length}${selected.model_code ? ` · ${selected.model_code}` : ""}`
              : "尚未选择候选"}
          </span>
        </div>
        <div className="row-flex">
          <button
            className="btn"
            disabled={!pending.length}
            onClick={() => {
              batch.reset();
              setBatchOpen(true);
            }}
          >
            <ListChecks size={14} />
            批量审核范围
          </button>
          <button
            className="btn previous-candidate"
            disabled={index <= 0}
            onClick={() => setCandidateId(visible[index - 1].candidate_id)}
          >
            <ChevronLeft size={14} />
            上一条
          </button>
          <button
            className="btn"
            disabled={index < 0 || index >= visible.length - 1}
            onClick={() => setCandidateId(visible[index + 1].candidate_id)}
          >
            下一条
            <ChevronRight size={14} />
          </button>
        </div>
      </div>
      <div className="candidate-selector">
        <select
          className="select batch-select"
          aria-label="选择导入批次"
          value={currentJobId || ""}
          onChange={(e) => switchJob(e.target.value)}
        >
          {!jobs.length && <option value="">暂无导入批次</option>}
          {jobs.map((j) => (
            <option key={j.import_job_id} value={j.import_job_id}>
              {j.source_label} · {statusLabel(j.status)}
            </option>
          ))}
        </select>
        <div className="input-icon-wrap grow">
          <Search size={14} />
          <input
            className="input"
            aria-label="搜索候选"
            placeholder="搜索批次内名称、型号或参数"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setCandidateId(null);
            }}
          />
        </div>
        <select
          className="select"
          aria-label="候选状态"
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setCandidateId(null);
          }}
        >
          <option value="all">全部候选</option>
          <option value="pending">待审核</option>
          <option value="flagged">异常 / 待复核</option>
        </select>
        <select
          className="select candidate-select"
          aria-label="选择审核候选"
          value={selected?.candidate_id || ""}
          onChange={(e) => setCandidateId(e.target.value)}
        >
          {!visible.length && <option value="">无候选</option>}
          {visible.map((c) => (
            <option key={c.candidate_id} value={c.candidate_id}>
              {c.display_name}
              {c.model_code ? ` · ${c.model_code}` : ""}
            </option>
          ))}
        </select>
      </div>
      <ErrorNotice
        error={jobsQuery.error || candidatesQuery.error || fieldsQuery.error}
        retry={() => {
          void jobsQuery.refetch();
          if (currentJobId) void candidatesQuery.refetch();
        }}
      />
      <ErrorNotice error={review.error || formError || deleteSource.error} />
      {notice && (
        <div className="notice" role="status">
          {notice}
        </div>
      )}
      {(jobsQuery.isLoading || candidatesQuery.isLoading) && <LoadingRows />}
      {!jobsQuery.isLoading && !jobsQuery.error && !selectedJob && (
        <EmptyState title="还没有导入资料">
          上传 CSV、Excel 或 PDF，或通过外部 AI 工具推入候选。
        </EmptyState>
      )}
      {selectedJob &&
        !candidatesQuery.isLoading &&
        !candidatesQuery.error &&
        !candidates.length && (
          <div className="notice">
            <AlertCircle size={15} />
            <span>
              {processing ? (
                "正在异步解析，每 2 秒自动刷新进度。"
              ) : selectedJob.status === "failed" ? (
                `解析失败：${selectedJob.error_code || "未返回具体原因"}`
              ) : (
                <>
                  此批次未提取到可读文本或表格。若为纯图片 / 扫描版 PDF，请通过
                  Claude、Codex 或 Gemini 识图，再使用 MCP 的 list_fields 与
                  push_import_candidates 推入审核队列。
                </>
              )}
            </span>
          </div>
        )}
      {candidates.length > 0 && !selected && (
        <EmptyState title="没有符合当前筛选的候选">
          调整关键词或状态筛选。
        </EmptyState>
      )}
      {selected && (
        <>
          <div className="review-layout">
            <aside className="source-panel">
              <div className="section-heading">
                <h3>原始资料</h3>
                <div className="row-flex">
                  <span className="muted">
                    <Lock size={12} />
                    仅内部
                  </span>
                  <button
                    className="btn"
                    disabled={!images.length}
                    onClick={() => setPreview(images[0])}
                  >
                    <ZoomIn size={14} />
                    放大
                  </button>
                </div>
              </div>
              <div className="source-paper">
                <div className="paper-label">
                  {selectedJob.source_type.toUpperCase()} ·{" "}
                  {selectedJob.source_label}
                </div>
                {selected.model_code && (
                  <div className="paper-model">{selected.model_code}</div>
                )}
                {images.length ? (
                  <>
                    <button
                      className="source-image"
                      onClick={() => setPreview(images[0])}
                    >
                      <AuthImage
                        src={images[0].url}
                        alt={images[0].caption || selected.display_name}
                      />
                    </button>
                    <div className="image-strip">
                      {images.slice(1).map((img) => (
                        <button
                          className="image-tile"
                          key={img.asset_id}
                          onClick={() => setPreview(img)}
                        >
                          <AuthImage
                            src={img.url}
                            alt={img.caption || selected.display_name}
                          />
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="source-empty">
                    <FileStack size={28} />
                    <span>此候选未附原件图片</span>
                    <p>使用下方来源定位核对。当前接口未提供 PDF 原页读取。</p>
                  </div>
                )}
                <h4>来源定位</h4>
                <dl className="source-locator">
                  {Object.entries(selected.source_locator).map(
                    ([key, value]) => (
                      <div key={key}>
                        <dt>
                          {(
                            {
                              page: "页码",
                              row: "行号",
                              sheet: "工作表",
                              filename: "文件",
                              source: "来源",
                              text: "原文",
                              snippet: "摘录",
                              column: "列",
                              page_number: "页码",
                            } as Record<string, string>
                          )[key] || key}
                        </dt>
                        <dd>{displayValue(value)}</dd>
                      </div>
                    ),
                  )}
                </dl>
                {Object.keys(selected.source_locator).length === 0 && (
                  <p className="muted">— 未提供定位信息</p>
                )}
              </div>
              <div className="source-footer">
                <span>候选置信度</span>
                <strong>
                  {selected.confidence == null
                    ? "— 未提供"
                    : `${Math.round(selected.confidence * 100)}%`}
                </strong>
              </div>
              <p className="muted">
                置信度用于辅助复核，不代表字段事实已核对。
              </p>
            </aside>
            <div className="review-fields">
              <div className="section-heading">
                <div>
                  {editingName === selected.candidate_id ? (
                    <input
                      className="input"
                      aria-label="修正产品名称"
                      value={
                        names[selected.candidate_id] ?? selected.display_name
                      }
                      onChange={(e) =>
                        setNames({
                          ...names,
                          [selected.candidate_id]: e.target.value,
                        })
                      }
                    />
                  ) : (
                    <h2>
                      {names[selected.candidate_id] || selected.display_name}
                    </h2>
                  )}
                </div>
                {selected.model_code && (
                  <span className={/[\u3400-\u9fff]/.test(selected.model_code || "") ? "model-label" : "mono-chip"}>{selected.model_code}</span>
                )}
              </div>
              {selected.review_warnings?.length ? (
                <div className="notice">
                  <AlertCircle size={16} />
                  <span>
                    {selected.review_warnings.map((w) => w.message).join("；")}
                  </span>
                </div>
              ) : (
                <div className="notice">
                  <span>
                    对照资料核对字段、数值与单位。未提供的信息保留未知。
                  </span>
                </div>
              )}
              <div className="table-frame">
                <table className="table review-table">
                  <thead>
                    <tr>
                      <th>字段</th>
                      <th>候选值 / 单位</th>
                      <th>审核状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    {selected.fields
                      .filter((f) => f.field_key !== "images")
                      .map((field) => {
                        const warning = selected.review_warnings?.find(
                          (w) => w.field_key === field.field_key,
                        );
                        const edit = currentEdits[field.field_key] || {
                          value:
                            typeof field.value === "object" &&
                            field.value !== null
                              ? JSON.stringify(field.value)
                              : String(field.value ?? ""),
                          unit: field.unit || "",
                        };
                        return (
                          <tr key={field.field_key}>
                            <td>
                              <strong>
                                {fieldsMap.get(field.field_key)?.label_i18n
                                  .zh || field.field_key}
                              </strong>
                              <div className="field-key">{field.field_key}</div>
                            </td>
                            <td>
                              {selected.review_status === "pending" ? (
                                <div className="value-editor">
                                  {typeof field.value === "boolean" ? (
                                    <select
                                      className="select"
                                      aria-label={`${field.field_key} 值`}
                                      value={edit.value}
                                      onChange={(e) =>
                                        setField(field.field_key, {
                                          ...edit,
                                          value: e.target.value,
                                        })
                                      }
                                    >
                                      <option value="true">是</option>
                                      <option value="false">否</option>
                                    </select>
                                  ) : typeof field.value === "object" &&
                                    field.value !== null ? (
                                    <div className="structured-editor">
                                      <ValueText value={field.value} />
                                      <details>
                                        <summary>修正结构化参数</summary>
                                        <textarea
                                          className="textarea"
                                          aria-label={`${field.field_key} 值`}
                                          value={edit.value}
                                          onChange={(e) =>
                                            setField(field.field_key, {
                                              ...edit,
                                              value: e.target.value,
                                            })
                                          }
                                          rows={5}
                                        />
                                      </details>
                                    </div>
                                  ) : (
                                    <input
                                      className="input"
                                      aria-label={`${field.field_key} 值`}
                                      value={edit.value}
                                      onChange={(e) =>
                                        setField(field.field_key, {
                                          ...edit,
                                          value: e.target.value,
                                        })
                                      }
                                    />
                                  )}{" "}
                                  {(field.unit ||
                                    fieldsMap.get(field.field_key)
                                      ?.standard_unit) && (
                                    <input
                                      className="input unit-input"
                                      aria-label={`${field.field_key} 单位`}
                                      placeholder={
                                        fieldsMap.get(field.field_key)
                                          ?.standard_unit || "单位"
                                      }
                                      value={edit.unit}
                                      onChange={(e) =>
                                        setField(field.field_key, {
                                          ...edit,
                                          unit: e.target.value,
                                        })
                                      }
                                    />
                                  )}
                                </div>
                              ) : (
                                <ValueText
                                  value={field.value}
                                  unit={field.unit}
                                />
                              )}
                            </td>
                            <td>
                              {warning ? (
                                <Status tone="warning">待确认</Status>
                              ) : field.value == null || field.value === "" ? (
                                <span className="muted">— 未提供</span>
                              ) : (
                                <span className="muted">
                                  {selected.review_status === "pending"
                                    ? "待核对"
                                    : statusLabel(selected.review_status)}
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
              <p className="muted">
                字段修正仅在下方提交后生效；本页不把候选置信度标为“已核对”。
              </p>
              {fieldsQuery.data && (
                <details className="missing-checklist">
                  <summary>
                    词典完整性清单 ·{" "}
                    {
                      fieldsQuery.data.filter(
                        (f) =>
                          !selected.fields.some(
                            (v) => v.field_key === f.field_key,
                          ),
                      ).length
                    }{" "}
                    项未提供
                  </summary>
                  <div className="missing-fields">
                    {fieldsQuery.data
                      .filter(
                        (f) =>
                          !selected.fields.some(
                            (v) => v.field_key === f.field_key,
                          ),
                      )
                      .map((f) => (
                        <div key={f.field_key}>
                          {f.label_i18n.zh || f.field_key}
                          <span>— 未提供</span>
                        </div>
                      ))}
                  </div>
                </details>
              )}
            </div>
          </div>
          <footer className="action-footer">
            <span className="muted">
              仅当前候选 · {statusLabel(selected.review_status)}
              {Object.keys(currentEdits).length
                ? ` · ${Object.keys(currentEdits).length} 项修正未提交`
                : ""}
            </span>
            {selected.review_status === "pending" && (
              <div className="row-flex">
                <button
                  className="btn"
                  disabled={operationPending}
                  onClick={() => reviewSelected(false, true)}
                >
                  <X size={14} />
                  拒绝
                </button>
                <button
                  className="btn"
                  onClick={() => {
                    setEditingName(selected.candidate_id);
                    setNames((old) => ({
                      ...old,
                      [selected.candidate_id]:
                        old[selected.candidate_id] || selected.display_name,
                    }));
                  }}
                >
                  修改名称
                </button>
                <button
                  className="btn"
                  disabled={operationPending}
                  onClick={() => reviewSelected(false)}
                >
                  生成产品草稿
                </button>
                <button
                  className={`btn ${batchOpen || uploadOpen ? "" : "btn-primary"}`}
                  disabled={
                    operationPending ||
                    !(
                      names[selected.candidate_id] ?? selected.display_name
                    ).trim()
                  }
                  onClick={() => reviewSelected(true)}
                >
                  <Check size={14} />
                  {review.isPending
                    ? "提交中…"
                    : Object.keys(currentEdits).length ||
                        names[selected.candidate_id] !== undefined
                      ? "保存修正并发布"
                      : "审核通过并发布"}
                </button>
              </div>
            )}
          </footer>
        </>
      )}
      <Dialog open={uploadOpen} onOpenChange={setUploadOpen}>
        <DialogContent>
          <DialogTitle className="dialog-title">导入产品资料</DialogTitle>
          <DialogDescription className="dialog-description">
            CSV、Excel 与可读 PDF 解析后进入候选审核，不会直接发布。
          </DialogDescription>
          <div className="form-stack">
            <label className="form-label">
              资料类型
              <select
                className="select"
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value)}
              >
                <option value="csv">CSV 表格</option>
                <option value="xlsx">Excel (.xlsx)</option>
                <option value="pdf">PDF 目录 / 说明书</option>
              </select>
            </label>
            <label className="upload-dropzone">
              <Upload size={24} />
              <span>{file?.name || "选择本地资料"}</span>
              <input
                type="file"
                accept={
                  sourceType === "xlsx"
                    ? ".xlsx"
                    : sourceType === "pdf"
                      ? ".pdf"
                      : ".csv"
                }
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>
            <ErrorNotice error={upload.error} />
            <div className="dialog-footer">
              <button className="btn" onClick={() => setUploadOpen(false)}>
                取消
              </button>
              <button
                className="btn btn-primary"
                disabled={!file || upload.isPending}
                onClick={() => upload.mutate()}
              >
                {upload.isPending ? "上传中…" : "上传并解析"}
              </button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
      <Dialog open={manageOpen} onOpenChange={setManageOpen}>
        <DialogContent className="wide-dialog">
          <DialogTitle className="dialog-title">
            导入批次与原文件管理
          </DialogTitle>
          <DialogDescription className="dialog-description">
            只有已发布批次可清理原文件，清理不会删除已入库字段。
          </DialogDescription>
          <ErrorNotice error={deleteSource.error} />
          {jobs.map((job) => (
            <div className="batch-management-row" key={job.import_job_id}>
              <div>
                <strong>{job.source_label}</strong>
                <p className="muted">
                  {statusLabel(job.status)} · {formatDate(job.created_at)}
                  {job.error_code ? ` · ${job.error_code}` : ""}
                </p>
              </div>
              <div className="row-flex">
                <button
                  className="btn"
                  onClick={() => {
                    switchJob(job.import_job_id);
                    setManageOpen(false);
                  }}
                >
                  审核候选
                </button>
                {job.status === "published" && (
                  <button
                    className="btn"
                    disabled={deleteSource.isPending}
                    onClick={() => {
                      if (
                        window.confirm(
                          `清理「${job.source_label}」的原文件？已入库字段将保留。`,
                        )
                      )
                        deleteSource.mutate(job.import_job_id);
                    }}
                  >
                    <Trash2 size={13} />
                    清理原文件
                  </button>
                )}
              </div>
            </div>
          ))}
          {!jobs.length && <EmptyState title="暂无批次" />}
        </DialogContent>
      </Dialog>
      <Dialog
        open={batchOpen}
        onOpenChange={(open) => !batch.isPending && setBatchOpen(open)}
      >
        <DialogContent>
          <DialogTitle className="dialog-title">批量发布确认</DialogTitle>
          <DialogDescription className="dialog-description">
            作用于「{selectedJob?.source_label}
            」整个批次的待审候选，不受当前搜索与状态筛选影响。
          </DialogDescription>
          <div className="batch-summary">
            <div>
              <span>待审核</span>
              <strong>{pending.length}</strong>
            </div>
            <div>
              <span>无异常</span>
              <strong>{clean.length}</strong>
            </div>
            <div>
              <span>异常 / 待复核</span>
              <strong>{flagged.length}</strong>
            </div>
          </div>
          <label className="check-row">
            <input
              type="radio"
              name="batch-mode"
              checked={skipFlagged}
              onChange={() => setSkipFlagged(true)}
            />
            跳过异常项，发布 {clean.length} 条
          </label>
          <label className="check-row">
            <input
              type="radio"
              name="batch-mode"
              checked={!skipFlagged}
              onChange={() => setSkipFlagged(false)}
            />
            强制发布全部待审 {pending.length} 条
          </label>
          <p className="muted">
            未提交的本页修正不包含在批量发布中。发布后公开字段可被外部工具检索，内部字段继续隔离。
          </p>
          <ErrorNotice error={batch.error} />
          {batch.data && (
            <div className="notice">
              <div>
                已发布 {batch.data.approved_count} 条 · 跳过{" "}
                {batch.data.skipped_flagged_count} 条 · 失败{" "}
                {batch.data.failed_count || 0} 条 · 剩余待审{" "}
                {batch.data.remaining_pending} 条
                {batch.data.errors?.map((error) => (
                  <p key={error.candidate_id}>
                    {error.display_name}：{error.message}
                  </p>
                ))}
              </div>
            </div>
          )}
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
                disabled={
                  batch.isPending ||
                  !(skipFlagged ? clean.length : pending.length)
                }
                onClick={() => batch.mutate()}
              >
                {batch.isPending
                  ? "发布中…"
                  : `确认发布 ${skipFlagged ? clean.length : pending.length} 条`}
              </button>
            )}
          </div>
        </DialogContent>
      </Dialog>
      <ImageLightbox image={preview} onClose={() => setPreview(null)} />
    </div>
  );
}
