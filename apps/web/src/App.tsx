import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  FileUp,
  LayoutDashboard,
  Link2,
  Package,
  Search,
  Settings,
  SlidersHorizontal,
} from "lucide-react";
import { api, detectDesktopRuntime, getApiConfig, setApiConfig } from "./api/client";
import { FieldCatalogPage } from "./pages/FieldCatalogPage";
import { ImportsReviewPage } from "./pages/ImportsReviewPage";
import { ProductsPage } from "./pages/ProductsPage";
import { ProposalsMcpPage } from "./pages/ProposalsMcpPage";
import { SearchRagAuditPage } from "./pages/SearchRagAuditPage";
import { SettingsMcpPage } from "./pages/SettingsMcpPage";

type TabKey = "dashboard" | "products" | "fields" | "imports" | "proposals" | "search" | "settings";

const PAGE_META: Record<TabKey, { title: string; subtitle: string }> = {
  dashboard: { title: "总览工作台", subtitle: "本地外贸产品知识库运行状态" },
  products: { title: "产品知识库", subtitle: "点击任意产品查看完整属性表与防跳单视角预览" },
  fields: { title: "字段词典", subtitle: "AI 提取防遗漏清单 · 支持自由扩展与防跳单隔离" },
  imports: { title: "资料导入与审核", subtitle: "原件解析、批量异常体检与人工发布确认" },
  proposals: { title: "Agent 提案 & MCP", subtitle: "结构化 Diff 审核与外部 AI 终端安全接入" },
  search: { title: "检索 / 问答 / 审计", subtitle: "混合检索字段证据、未知项保留与引用溯源" },
  settings: { title: "检索与 MCP 设置", subtitle: "云端/本地 ONNX 向量切换与多端 MCP 配置" },
};

export function App() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<TabKey>("products");
  const initialCfg = getApiConfig();
  const [baseUrl, setBaseUrl] = useState(initialCfg.baseUrl);
  const [token, setToken] = useState(initialCfg.token);
  const [connOpen, setConnOpen] = useState(false);

  useEffect(() => {
    void detectDesktopRuntime().then((info) => {
      if (info) {
        setBaseUrl(info.api_base_url);
        setToken(info.local_admin_token);
        queryClient.invalidateQueries();
      }
    });
  }, [queryClient]);

  const health = useQuery({ queryKey: ["healthz"], queryFn: api.healthz, retry: false });
  const products = useQuery({ queryKey: ["products"], queryFn: api.listProducts, retry: false });
  const imports = useQuery({ queryKey: ["imports"], queryFn: api.listImports, retry: false });
  const proposals = useQuery({ queryKey: ["proposals"], queryFn: api.listProposals, retry: false });

  const pendingImports = imports.data?.filter((j) => j.status === "review_required").length ?? 0;
  const pendingProposals = proposals.data?.filter((p) => p.status === "pending_review").length ?? 0;

  const saveConnection = () => {
    setApiConfig(baseUrl, token);
    queryClient.invalidateQueries();
    setConnOpen(false);
  };

  const meta = PAGE_META[tab];

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
              <path
                d="M3 4.5L8 2L13 4.5V11.5L8 14L3 11.5V4.5Z"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinejoin="round"
              />
              <path
                d="M8 2V14M3 4.5L13 11.5"
                stroke="currentColor"
                strokeWidth="1.2"
                strokeOpacity="0.65"
              />
            </svg>
          </div>
          <div>
            <h1>SuperWiki</h1>
            <span>外贸产品知识库</span>
          </div>
        </div>

        <div className="nav-section-label">工作空间</div>
        <button
          type="button"
          className={`nav-btn ${tab === "products" ? "active" : ""}`}
          onClick={() => setTab("products")}
        >
          <Package size={15} /> 产品知识库
          {products.data && <span className="nav-count">{products.data.length}</span>}
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "imports" ? "active" : ""}`}
          onClick={() => setTab("imports")}
        >
          <FileUp size={15} /> 资料导入与审核
          {pendingImports > 0 && <span className="nav-count">{pendingImports}</span>}
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "proposals" ? "active" : ""}`}
          onClick={() => setTab("proposals")}
        >
          <Bot size={15} /> Agent 提案
          {pendingProposals > 0 && <span className="nav-count">{pendingProposals}</span>}
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "search" ? "active" : ""}`}
          onClick={() => setTab("search")}
        >
          <Search size={15} /> 检索与问答
        </button>

        <div className="nav-section-label">配置与治理</div>
        <button
          type="button"
          className={`nav-btn ${tab === "fields" ? "active" : ""}`}
          onClick={() => setTab("fields")}
        >
          <SlidersHorizontal size={15} /> 字段词典
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "dashboard" ? "active" : ""}`}
          onClick={() => setTab("dashboard")}
        >
          <LayoutDashboard size={15} /> 总览工作台
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "settings" ? "active" : ""}`}
          onClick={() => setTab("settings")}
        >
          <Settings size={15} /> 检索与 MCP 设置
        </button>

        <div className="sidebar-footer">
          <div className="health-chip" title={health.isSuccess ? "核心服务运行正常" : "无法连接本地核心服务"}>
            <span className={`dot ${health.isSuccess ? "dot-green" : "dot-red"}`} />
            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {health.isSuccess ? `本地核心 · v${health.data.version}` : "核心服务未连接"}
            </span>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-title-group">
            <h2 className="topbar-title">{meta.title}</h2>
            <span className="topbar-subtitle">{meta.subtitle}</span>
          </div>

          <div className="popover-anchor">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setConnOpen((v) => !v)}
            >
              <Link2 size={13} /> 连接设置
            </button>
            {connOpen && (
              <div className="popover-panel">
                <div style={{ fontWeight: 600, fontSize: 13 }}>核心服务连接</div>
                <div>
                  <div className="muted" style={{ marginBottom: 4 }}>
                    API 地址（留空默认同源代理）
                  </div>
                  <input
                    className="input"
                    style={{ width: "100%" }}
                    name="superwiki_api_base"
                    autoComplete="off"
                    placeholder="http://127.0.0.1:8000"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                  />
                </div>
                <div>
                  <div className="muted" style={{ marginBottom: 4 }}>
                    本地令牌或 Admin Bearer Key
                  </div>
                  <input
                    className="input"
                    style={{ width: "100%" }}
                    type="password"
                    name="superwiki_local_token"
                    autoComplete="new-password"
                    placeholder="superwiki-local-dev"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                  />
                </div>
                <div className="row-flex" style={{ justifyContent: "flex-end", marginTop: 4 }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => setConnOpen(false)}
                  >
                    取消
                  </button>
                  <button type="button" className="btn btn-sm btn-primary" onClick={saveConnection}>
                    保存并重连
                  </button>
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="content">
          {tab === "dashboard" && (
            <div>
              <div className="stats-grid">
                <div className="stat-card">
                  <div className="stat-label">产品总数</div>
                  <div className="stat-value">{products.data?.length ?? "-"}</div>
                </div>
                <div className="stat-card">
                  <div className="stat-label">已发布正式版</div>
                  <div className="stat-value">
                    {products.data?.filter((p) => p.latest_status === "published").length ?? "-"}
                  </div>
                </div>
                <div className="stat-card">
                  <div className="stat-label">待审核导入批次</div>
                  <div className="stat-value">{imports.data ? pendingImports : "-"}</div>
                </div>
                <div className="stat-card">
                  <div className="stat-label">待确认 Agent 提案</div>
                  <div className="stat-value">{proposals.data ? pendingProposals : "-"}</div>
                </div>
              </div>
              <div className="card">
                <h3 className="card-title" style={{ marginBottom: 8 }}>
                  工作流指引
                </h3>
                <p className="muted" style={{ margin: 0, lineHeight: 1.75 }}>
                  1. 在「资料导入与审核」上传 CSV / XLSX / PDF 或通过 MCP 推送图册候选 →
                  2. 批量体检并人工发布正式版本 →
                  3. 在「产品知识库」点击任意产品切换「内部视角 / 客户视角」检查防跳单字段 →
                  4. 在「检索与 MCP 设置」一键接入 Claude / Codex / Gemini。
                </p>
              </div>
            </div>
          )}
          {tab === "products" && <ProductsPage />}
          {tab === "fields" && <FieldCatalogPage />}
          {tab === "imports" && <ImportsReviewPage />}
          {tab === "proposals" && <ProposalsMcpPage />}
          {tab === "search" && <SearchRagAuditPage />}
          {tab === "settings" && <SettingsMcpPage />}
        </main>
      </div>
    </div>
  );
}
