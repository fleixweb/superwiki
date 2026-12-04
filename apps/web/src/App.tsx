import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  FileUp,
  LayoutDashboard,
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

export function App() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<TabKey>("products");
  const initialCfg = getApiConfig();
  const [baseUrl, setBaseUrl] = useState(initialCfg.baseUrl);
  const [token, setToken] = useState(initialCfg.token);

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

  const saveConnection = () => {
    setApiConfig(baseUrl, token);
    queryClient.invalidateQueries();
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <h1>SuperWiki</h1>
          <span>外贸产品知识库 · v0.1</span>
        </div>

        <button
          type="button"
          className={`nav-btn ${tab === "dashboard" ? "active" : ""}`}
          onClick={() => setTab("dashboard")}
        >
          <LayoutDashboard size={16} /> 总览工作台
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "products" ? "active" : ""}`}
          onClick={() => setTab("products")}
        >
          <Package size={16} /> 产品知识库
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "fields" ? "active" : ""}`}
          onClick={() => setTab("fields")}
        >
          <SlidersHorizontal size={16} /> 字段词典 (53+)
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "imports" ? "active" : ""}`}
          onClick={() => setTab("imports")}
        >
          <FileUp size={16} /> 资料导入与审核
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "proposals" ? "active" : ""}`}
          onClick={() => setTab("proposals")}
        >
          <Bot size={16} /> Agent 提案 & MCP
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "search" ? "active" : ""}`}
          onClick={() => setTab("search")}
        >
          <Search size={16} /> 检索 / 问答 / 审计
        </button>
        <button
          type="button"
          className={`nav-btn ${tab === "settings" ? "active" : ""}`}
          onClick={() => setTab("settings")}
        >
          <Settings size={16} /> 检索与 MCP 设置
        </button>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="row-flex">
            <span className={`badge ${health.isSuccess ? "badge-green" : "badge-red"}`}>
              {health.isSuccess ? `核心服务已连接 (${health.data.version})` : "未连接本地核心服务"}
            </span>
          </div>
          <div className="row-flex">
            <input
              className="input"
              style={{ width: 190 }}
              name="superwiki_api_base"
              autoComplete="off"
              placeholder="API 地址（默认同源代理）"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
            />
            <input
              className="input"
              style={{ width: 220 }}
              type="password"
              name="superwiki_local_token"
              autoComplete="new-password"
              placeholder="本地令牌或 Admin Bearer Key"
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
            <button type="button" className="btn" onClick={saveConnection}>
              保存连接
            </button>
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
                  <div className="stat-label">待审核导入批次</div>
                  <div className="stat-value">
                    {imports.data?.filter((j) => j.status === "review_required").length ?? "-"}
                  </div>
                </div>
                <div className="stat-card">
                  <div className="stat-label">待确认 Agent 提案</div>
                  <div className="stat-value">
                    {proposals.data?.filter((p) => p.status === "pending_review").length ?? "-"}
                  </div>
                </div>
              </div>
              <div className="card">
                <h3 className="card-title">快速开始</h3>
                <p className="muted">
                  1. 在「七组字段目录」勾选或新增品类专属字段 → 2. 在「资料导入与审核」上传 CSV/XLSX/PDF 或用
                  Codex/dsh 识图推送候选 → 3. 审核并发布产品正式版本 → 4. 通过「Agent 提案 & MCP」连接你的 AI 终端。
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
