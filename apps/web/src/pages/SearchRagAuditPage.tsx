import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Eye,
  FileSearch,
  Lock,
  Play,
  Search,
} from "lucide-react";
import { api, type SearchResponse } from "../api/client";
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
import { displayValue, formatDate } from "../lib/presentation";

type Hit = SearchResponse["items"][number];
const WORKFLOWS = [
  ["product_qa", "产品问答"],
  ["product_description_draft", "产品描述草稿"],
  ["customer_reply_draft", "客户回复草稿"],
  ["quotation_prep", "报价前资料整理"],
] as const;
export function SearchRagAuditPage() {
  const { navigate } = useWorkspace();
  const [query, setQuery] = useState("");
  const [workflowKey, setWorkflowKey] = useState("product_qa");
  const [tab, setTab] = useState("results");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedBlock, setSelectedBlock] = useState(0);
  const search = useMutation({
    mutationFn: () => api.search(query.trim()),
    onSuccess: () => {
      setTab("results");
      setSelectedId(null);
      setSelectedBlock(0);
    },
  });
  const workflow = useMutation({
    mutationFn: () => api.runWorkflow(workflowKey, query.trim()),
    onSuccess: () => setTab("workflow"),
  });
  const audits = useQuery({
    queryKey: ["audit-logs"],
    queryFn: api.listAuditLogs,
    enabled: tab === "audit",
  });
  const fields = useQuery({ queryKey: ["fields"], queryFn: api.listFields });
  const label = (key: string) =>
    fields.data?.find((f) => f.field_key === key)?.label_i18n.zh || key;
  const items = search.data?.items || [];
  const selected =
    items.find((item) => item.product_version_id === selectedId) || items[0];
  const block =
    selected?.matched_blocks[selectedBlock] || selected?.matched_blocks[0];
  const counts = items.reduce(
    (acc, item) => ({
      matched: acc.matched + (item.filter_evaluation?.matched?.length || 0),
      unknown: acc.unknown + (item.filter_evaluation?.unknown?.length || 0),
      unmatched:
        acc.unmatched + (item.filter_evaluation?.unmatched?.length || 0),
    }),
    { matched: 0, unknown: 0, unmatched: 0 },
  );
  const runSearch = () => {
    if (query.trim()) search.mutate();
  };
  const evaluationRows = (hit: Hit) => {
    const evaluation = hit.filter_evaluation;
    return (
      <>
        {evaluation?.matched?.map((value, i) => (
          <tr key={`match-${i}`}>
            <td>{label(value.field_key)}</td>
            <td>
              <ValueText value={value.actual} />
              <span className="muted">
                {value.expected !== undefined
                  ? ` ${value.operator || "="} ${displayValue(value.expected)}`
                  : ""}
              </span>
            </td>
            <td className="muted">符合</td>
          </tr>
        ))}
        {evaluation?.unknown?.map((value, i) => (
          <tr key={`unknown-${i}`}>
            <td>{label(value.field_key)}</td>
            <td className="muted">{value.reason || "— 未提供"}</td>
            <td>
              <Status tone="warning">待确认</Status>
            </td>
          </tr>
        ))}
        {evaluation?.unmatched?.map((value, i) => (
          <tr key={`unmatched-${i}`}>
            <td>{label(value.field_key)}</td>
            <td>
              <ValueText value={value.actual} />
              <span className="muted">
                {" "}
                / 要求 {displayValue(value.expected)}
              </span>
            </td>
            <td>
              <Status tone="error">明确不满足</Status>
            </td>
          </tr>
        ))}
      </>
    );
  };

  return (
    <div className="page-pad search-page">
      <PageActions>
        <button
          className="btn"
          disabled={!query.trim() || search.isPending}
          onClick={runSearch}
        >
          <Search size={14} />
          检索
        </button>
      </PageActions>
      <PageHeading
        title="检索与证据"
        description="当前正式版本 · 参数筛选与引用证据"
      />
      <form
        className="search-toolbar"
        onSubmit={(e) => {
          e.preventDefault();
          runSearch();
        }}
      >
        <div className="input-icon-wrap grow">
          <Search size={16} />
          <input
            className="input"
            aria-label="检索问题"
            placeholder="搜索产品、型号，或输入客户参数要求"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <button
          className="btn btn-primary"
          disabled={!query.trim() || search.isPending}
        >
          <Search size={14} />
          {search.isPending ? "检索中…" : "检索"}
        </button>
        <span className="audience-label">
          <Lock size={14} />
          内部视角
        </span>
      </form>
      <div className="search-summary">
        <span>
          {search.data
            ? `命中 ${search.data.total} 个产品`
            : "仅检索已发布正式版本"}
        </span>
        {search.data && (
          <>
            <span>
              {counts.matched} 项符合 · {counts.unknown} 项待确认 ·{" "}
              {counts.unmatched} 项不满足
            </span>
            <span>策略 {search.data.strategy_used}</span>
          </>
        )}
      </div>
      <div className="workflow-toolbar">
        <span className="muted">预设工作流</span>
        <select
          className="select"
          aria-label="RAG 工作流"
          value={workflowKey}
          onChange={(e) => setWorkflowKey(e.target.value)}
        >
          {WORKFLOWS.map(([key, title]) => (
            <option key={key} value={key}>
              {title}
            </option>
          ))}
        </select>
        <button
          className="btn"
          disabled={!query.trim() || workflow.isPending}
          onClick={() => workflow.mutate()}
        >
          <Play size={13} />
          {workflow.isPending ? "运行中…" : "运行工作流"}
        </button>
      </div>
      <ErrorNotice error={search.error || workflow.error || fields.error} />
      <div
        className="text-tabs search-tabs"
        role="tablist"
        aria-label="检索与审计视图"
      >
        {[
          ["results", "匹配结果"],
          ["workflow", "工作流输出"],
          ["audit", "操作审计时间线"],
        ].map(([key, title]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            className={tab === key ? "active" : ""}
            onClick={() => setTab(key)}
          >
            {title}
          </button>
        ))}
      </div>
      {tab === "results" && (
        <>
          {search.isPending && <LoadingRows />}
          {!search.data && !search.isPending && (
            <EmptyState title="输入产品需求，查看正式事实与引用证据">
              支持名称、公开型号、关键词及参数条件。未知项会保留为待确认。
            </EmptyState>
          )}
          {search.data && items.length === 0 && (
            <EmptyState title="未找到匹配产品">
              调整关键词或参数要求。无命中不能推断产品明确不满足。
            </EmptyState>
          )}
          {items.length > 0 && (
            <div className="search-layout">
              <div className="search-results">
                <div className="section-heading">
                  <h2>匹配结果</h2>
                  <span className="muted">按条件与命中依据排序</span>
                </div>
                {items.map((item) => {
                  const hasEvaluation = !!(
                    item.filter_evaluation?.matched?.length ||
                    item.filter_evaluation?.unknown?.length ||
                    item.filter_evaluation?.unmatched?.length
                  );
                  return (
                    <article
                      className={`result-card ${selected?.product_version_id === item.product_version_id ? "is-selected" : ""}`}
                      key={item.product_version_id}
                    >
                      <div className="section-heading">
                        <div>
                          <h2>{item.display_name}</h2>
                          <p className="muted">
                            {item.model_code && (
                              <span className={/[\u3400-\u9fff]/.test(item.model_code) ? "model-label" : "model-text"}>
                                {item.model_code}
                              </span>
                            )}{" "}
                            · 正式{" "}
                            <span className="version-text">
                              v{item.version_number}
                            </span>
                          </p>
                        </div>
                        {item.filter_evaluation?.unmatched?.length ? (
                          <Status tone="error">明确不满足</Status>
                        ) : item.filter_evaluation?.unknown?.length ? (
                          <Status tone="warning">部分待确认</Status>
                        ) : (
                          <Status>已发布</Status>
                        )}
                      </div>
                      <div className="matched-field-tags">
                        <span className="muted">命中字段</span>
                        {item.matched_fields?.length ? (
                          item.matched_fields.map((field, i) => (
                            <span
                              className="badge"
                              key={`${field.field_key}-${i}`}
                            >
                              {field.label || label(field.field_key)}
                            </span>
                          ))
                        ) : (
                          <span className="muted">— 未返回字段命中信息</span>
                        )}
                      </div>
                      {(hasEvaluation || !!item.matched_fields?.length) && (
                        <div className="table-frame">
                          <table className="table result-table">
                            <thead>
                              <tr>
                                <th>{hasEvaluation ? "条件" : "字段"}</th>
                                <th>正式事实</th>
                                <th>{hasEvaluation ? "判定" : "范围"}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {hasEvaluation
                                ? evaluationRows(item)
                                : item.matched_fields?.map((field, index) => (
                                    <tr key={`${field.field_key}-${index}`}>
                                      <td>
                                        {field.label || label(field.field_key)}
                                      </td>
                                      <td>
                                        <ValueText
                                          value={field.value}
                                          unit={field.unit}
                                        />
                                      </td>
                                      <td className="muted">正式值</td>
                                    </tr>
                                  ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                      {item.matched_blocks.map((value, i) => (
                        <button
                          className="result-snippet"
                          key={`${value.source}-${i}`}
                          onClick={() => {
                            setSelectedId(item.product_version_id);
                            setSelectedBlock(i);
                          }}
                        >
                          <span>{value.snippet}</span>
                          <small>{value.source || value.block_type}</small>
                        </button>
                      ))}
                      {item.matched_relations.length > 0 && (
                        <details className="result-relations">
                          <summary>
                            关联依据 · {item.matched_relations.length}
                          </summary>
                          {item.matched_relations.map((relation, i) => (
                            <p key={i}>
                              {relation.subject_id} → {relation.predicate} →{" "}
                              {relation.object_id}
                            </p>
                          ))}
                        </details>
                      )}
                      <div className="result-actions">
                        <button
                          className="btn"
                          onClick={() => navigate("products", item.product_id)}
                        >
                          <ArrowUpRight size={14} />
                          查看完整产品
                        </button>
                        <button
                          className="btn"
                          onClick={() => {
                            setSelectedId(item.product_version_id);
                            setSelectedBlock(0);
                          }}
                        >
                          <FileSearch size={14} />
                          查看引用证据
                        </button>
                        <span className="muted">
                          排序分值 {item.score.toFixed(3)}
                        </span>
                      </div>
                    </article>
                  );
                })}
              </div>
              <aside className="info-sidebar search-evidence">
                <section>
                  <h3>
                    引用证据
                    {selected ? ` [${items.indexOf(selected) + 1}]` : ""}
                  </h3>
                  <strong>{selected?.display_name}</strong>
                  {selected?.model_code && (
                    <p>
                      <span className={/[\u3400-\u9fff]/.test(selected.model_code) ? "model-label" : "mono-chip"}>{selected.model_code}</span>
                    </p>
                  )}
                  {block ? (
                    <>
                      <p className="evidence-source">
                        {block.source || "— 未提供来源名称"}
                      </p>
                      <p className="evidence-excerpt">{block.snippet}</p>
                      <span className="muted">{block.block_type}</span>
                    </>
                  ) : (
                    <p className="muted">未返回可引用的原文片段。</p>
                  )}
                  <p className="sidebar-note">
                    <Lock size={13} />
                    当前检索为内部受众
                  </p>
                </section>
                <section>
                  <h3>待确认信息</h3>
                  {(selected?.evidence_gaps?.length
                    ? selected.evidence_gaps
                    : selected?.filter_evaluation?.unknown || []
                  ).map((value, index) => (
                    <div
                      className="unknown-item"
                      key={`${value.field_key}-${index}`}
                    >
                      <Status tone="warning">
                        {value.field_key ? label(value.field_key) : "待确认"}
                      </Status>
                      <p className="muted">
                        {value.reason || "— 未提供事实依据"}
                      </p>
                    </div>
                  ))}
                  {!selected?.evidence_gaps?.length &&
                    !selected?.filter_evaluation?.unknown?.length && (
                      <p className="muted">本次结果未返回待确认项。</p>
                    )}
                  <p className="muted">未知不等于不满足，需补充依据后判断。</p>
                </section>
                <section>
                  <p className="muted">
                    客户视角仅显示公开正式事实。当前搜索接口固定为内部受众。
                  </p>
                  {selected && (
                    <button
                      className="btn"
                      onClick={() => navigate("products", selected.product_id)}
                    >
                      <Eye size={14} />
                      打开产品切换客户视角
                    </button>
                  )}
                </section>
              </aside>
            </div>
          )}
        </>
      )}
      {tab === "workflow" && (
        <>
          {!workflow.data && !workflow.isPending && (
            <EmptyState title="选择工作流后运行">
              使用上方问题生成产品问答、描述、客户回复或报价前资料整理。
            </EmptyState>
          )}
          {workflow.isPending && <LoadingRows />}
          {workflow.data && (
            <div className="search-layout">
              <div className="workflow-result">
                <div className="section-heading">
                  <h2>
                    {WORKFLOWS.find(
                      ([key]) => key === workflow.data.workflow_key,
                    )?.[1] || workflow.data.workflow_key}
                  </h2>
                  {workflow.data.is_draft && (
                    <Status tone="warning">草稿 · 未改动正式产品</Status>
                  )}
                </div>
                <p className="muted">
                  {workflow.data.answer_type} · {workflow.data.output_mode}
                </p>
                <div className="workflow-answer">{workflow.data.content}</div>
              </div>
              <aside className="info-sidebar">
                <section>
                  <h3>证据缺口</h3>
                  {workflow.data.evidence_gaps?.length ? (
                    workflow.data.evidence_gaps.map((gap, i) => (
                      <div className="unknown-item" key={i}>
                        <Status tone="warning">
                          {gap.field_key ? label(gap.field_key) : "待核实"}
                        </Status>
                        <p>{gap.reason}</p>
                        {gap.version_number && (
                          <p className="muted">版本 v{gap.version_number}</p>
                        )}
                      </div>
                    ))
                  ) : (
                    <p className="muted">本次工作流未返回证据缺口。</p>
                  )}
                </section>
                <section>
                  <h3>引用来源 · {workflow.data.citations.length}</h3>
                  {workflow.data.citations.map((citation, i) => (
                    <div
                      className="citation"
                      key={`${citation.product_version_id}-${i}`}
                    >
                      <button
                        className="text-link"
                        onClick={() =>
                          navigate("products", citation.product_id)
                        }
                      >
                        {citation.product_name}
                      </button>
                      <p className="muted">
                        {citation.model_code || "— 未提供型号"}
                        {citation.version_number
                          ? ` · v${citation.version_number}`
                          : ""}
                      </p>
                      {citation.matched_fields?.map((field, j) => (
                        <p key={`${field.field_key}-${j}`}>
                          {field.label || label(field.field_key)}：
                          <ValueText value={field.value} unit={field.unit} />
                        </p>
                      ))}
                    </div>
                  ))}
                </section>
              </aside>
            </div>
          )}
        </>
      )}
      {tab === "audit" && (
        <>
          <ErrorNotice
            error={audits.error}
            retry={() => void audits.refetch()}
          />
          {audits.isLoading ? (
            <LoadingRows />
          ) : (
            <div className="table-frame">
              <table className="table audit-table">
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
                  {audits.data?.map((log) => (
                    <tr key={log.id}>
                      <td className="muted">
                        {formatDate(log.occurred_at, true)}
                      </td>
                      <td>{log.actor_type}</td>
                      <td>
                        <code>{log.action}</code>
                      </td>
                      <td>
                        <span>{log.resource_type}</span>
                        {log.resource_id && (
                          <div className="muted" title={log.resource_id}>
                            {log.resource_id.slice(0, 12)}…
                          </div>
                        )}
                      </td>
                      <td>
                        <Status
                          tone={log.outcome === "success" ? "success" : "error"}
                        >
                          {log.outcome === "success" ? "成功" : log.outcome}
                        </Status>
                        {log.error_code && (
                          <div className="muted">{log.error_code}</div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {audits.isSuccess && !audits.data.length && (
                <EmptyState title="暂无审计记录" />
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
