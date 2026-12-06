// Copyright (c) 2026 Fleix
// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  FileStack,
  GitPullRequest,
  LayoutDashboard,
  Package,
  Search,
  Settings,
  SlidersHorizontal,
  Command as CommandIcon,
} from "lucide-react";
import {
  api,
  detectDesktopRuntime,
  getApiConfig,
  setApiConfig,
  type UpdateCheckView,
} from "./api/client";
import { UpdateNotice } from "./components/UpdateNotice";
import { FieldCatalogPage } from "./pages/FieldCatalogPage";
import { ImportsReviewPage } from "./pages/ImportsReviewPage";
import { ProductsPage } from "./pages/ProductsPage";
import { ProposalsMcpPage } from "./pages/ProposalsMcpPage";
import { SearchRagAuditPage } from "./pages/SearchRagAuditPage";
import { SettingsMcpPage } from "./pages/SettingsMcpPage";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "./components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "./components/ui/command";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "./components/ui/dialog";
import {
  PAGE_TITLES,
  PageHeading,
  WorkspaceContext,
  type PageKey,
} from "./components/Workspace";
import { ErrorNotice } from "./components/Feedback";

const NAV = [
  { key: "products", icon: Package },
  { key: "imports", icon: FileStack },
  { key: "proposals", icon: GitPullRequest },
  { key: "search", icon: Search },
  { key: "fields", icon: SlidersHorizontal },
] as const;
const PAGE_KEYS = [
  ...NAV.map((n) => n.key),
  "dashboard",
  "settings",
] as PageKey[];
function readRoute(): { page: PageKey; productId?: string } {
  const [page, productId] = window.location.hash.slice(1).split("/");
  return {
    page: PAGE_KEYS.includes(page as PageKey) ? (page as PageKey) : "products",
    productId: productId ? decodeURIComponent(productId) : undefined,
  };
}

export function App() {
  const queryClient = useQueryClient();
  const [route, setRoute] = useState(readRoute);
  const [openProductId, setOpenProductId] = useState(
    () => readRoute().productId,
  );
  const [visited, setVisited] = useState<Set<PageKey>>(
    () => new Set([readRoute().page]),
  );
  const [actions, setActions] = useState<HTMLDivElement | null>(null);
  const initialCfg = getApiConfig();
  const [baseUrl, setBaseUrl] = useState(initialCfg.baseUrl);
  const [token, setToken] = useState(initialCfg.token);
  const [connOpen, setConnOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [connectionError, setConnectionError] = useState("");
  const [productLabel, setProductLabel] = useState<{ productId?: string; label: string } | null>(null);
  const [updateInfo, setUpdateInfo] = useState<UpdateCheckView | null>(null);
  const updates = useQuery({
    queryKey: ["updates"],
    queryFn: () => api.checkUpdates(),
    retry: false,
    staleTime: 3600000,
    refetchOnWindowFocus: false,
  });
  const buildSettings = useQuery({
    queryKey: ["telemetry-settings"], queryFn: api.getTelemetrySettings,
    retry: false, staleTime: 60000,
  });
  const forcedUpdate = !!updateInfo?.has_update && updateInfo.force_update;
  useEffect(() => {
    // Keep an established gate during a transient network failure on recheck.
    if (updates.data && updates.data.status !== "unavailable") setUpdateInfo(updates.data);
  }, [updates.data]);
  useEffect(() => {
    if (forcedUpdate) {
      setCommandOpen(false);
      setConnOpen(false);
    }
  }, [forcedUpdate]);
  const navigate = (page: PageKey, productId?: string) => {
    const targetProduct =
      productId ?? (page === "products" ? openProductId : undefined);
    window.location.hash = `${page}${targetProduct ? `/${encodeURIComponent(targetProduct)}` : ""}`;
  };
  useEffect(() => {
    const sync = () => {
      const next = readRoute();
      setRoute(next);
      if (next.page === "products") setOpenProductId(next.productId);
      setVisited((old) => new Set([...old, next.page]));
    };
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (!forcedUpdate) setCommandOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [forcedUpdate]);
  useEffect(() => {
    void detectDesktopRuntime().then((info) => {
      if (info) {
        setBaseUrl(info.api_base_url);
        setToken(info.local_admin_token);
        void queryClient.invalidateQueries();
      }
    });
  }, [queryClient]);

  const health = useQuery({
    queryKey: ["healthz"],
    queryFn: api.healthz,
    retry: false,
    refetchInterval: 30000,
  });
  const readiness = useQuery({
    queryKey: ["readyz"],
    queryFn: api.readyz,
    retry: false,
    refetchInterval: 30000,
  });
  const dbConnected = readiness.isSuccess && readiness.data.status === "ready" &&
    readiness.data.db === "connected";
  const currentVersion = health.data?.version || readiness.data?.version || updateInfo?.current_version;
  const products = useQuery({
    queryKey: ["products"],
    queryFn: api.listProducts,
    retry: false,
  });
  const imports = useQuery({
    queryKey: ["imports"],
    queryFn: api.listImports,
    retry: false,
  });
  const proposals = useQuery({
    queryKey: ["proposals"],
    queryFn: api.listProposals,
    retry: false,
  });
  const pendingImports = imports.data?.filter(
    (j) => j.status === "review_required",
  ).length;
  const pendingProposals = proposals.data?.filter(
    (p) => p.status === "pending_review",
  ).length;
  const saveConnection = () => {
    if (baseUrl.trim() && !/^https?:\/\/[^\s]+$/.test(baseUrl.trim())) {
      setConnectionError(
        "请输入有效的 http:// 或 https:// 地址，或留空使用同源代理。",
      );
      return;
    }
    setConnectionError("");
    setApiConfig(baseUrl, token);
    queryClient.removeQueries();
    void queryClient.invalidateQueries();
    setConnOpen(false);
  };
  const counts: Partial<Record<PageKey, number | undefined>> = {
    products: products.data?.length,
    imports: pendingImports,
    proposals: pendingProposals,
  };

  return (
    <div className="layout">
      <a className="skip-link" href="#workspace-main">
        跳到主内容
      </a>
      <aside className="sidebar" aria-label="主导航">
        <div className="brand">
          <div className="brand-line">
            <div className="brand-mark">
              <Box size={15} />
            </div>
            <div className="brand-copy">
              <strong>SuperWiki</strong>
              <span className="compact-brand">SW</span>
              <span className="brand-version">
                {currentVersion ? `v${currentVersion.replace(/^v/, "")}` : "—"}
              </span>
            </div>
          </div>
        </div>
        <button
          className="command-trigger"
          onClick={() => setCommandOpen(true)}
          title="快速跳转（Ctrl+K / ⌘K）"
        >
          <Search size={15} />
          <span>搜索与快速跳转</span>
          <kbd>{navigator.platform.includes("Mac") ? "⌘K" : "⌃K"}</kbd>
        </button>
        <nav className="primary-nav">
          {NAV.map(({ key, icon: Icon }) => (
            <button
              key={key}
              className={`nav-btn ${route.page === key ? "active" : ""}`}
              aria-current={route.page === key ? "page" : undefined}
              aria-label={PAGE_TITLES[key]}
              title={PAGE_TITLES[key]}
              onClick={() => navigate(key)}
            >
              <Icon size={15} />
              <span className="nav-label">{PAGE_TITLES[key]}</span>
              {!!counts[key] && (
                <span className="nav-count">{counts[key]}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          <UpdateNotice
            update={updateInfo}
            onRecheck={async () => {
              const result = await api.checkUpdates(true);
              queryClient.setQueryData(["updates"], result);
              return result;
            }}
          />
          <button
            className={`nav-btn ${route.page === "dashboard" ? "active" : ""}`}
            title="总览工作台"
            aria-label="总览工作台"
            onClick={() => navigate("dashboard")}
          >
            <LayoutDashboard size={15} />
            <span className="nav-label">总览工作台</span>
          </button>
          <button
            className={`nav-btn ${route.page === "settings" ? "active" : ""}`}
            title="设置"
            aria-label="设置"
            onClick={() => navigate("settings")}
          >
            <Settings size={15} />
            <span className="nav-label">设置</span>
          </button>
          <Popover open={connOpen} onOpenChange={setConnOpen}>
            <PopoverTrigger asChild>
              <button
                className="core-status"
                title={`${dbConnected ? "向量数据库已连接" : "向量数据库未连接"} · 核心服务连接设置`}
                aria-label="核心服务连接设置"
              >
                <span
                  className={`dot ${dbConnected ? "dot-green" : "dot-red"}`}
                />
                <span>
                  {dbConnected ? "向量数据库已连接" : "向量数据库未连接"}
                </span>
              </button>
            </PopoverTrigger>
            <PopoverContent
              side="top"
              align="start"
              className="connection-popover"
            >
              <h3>核心服务连接</h3>
              <p className="muted">
                {products.isSuccess
                  ? "管理接口已认证"
                  : "服务可达不代表已通过管理认证"}
              </p>
              <label className="form-label">
                API 地址
                <input
                  className="input"
                  name="superwiki_api_base"
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder="留空使用同源代理"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                />
              </label>
              <label className="form-label">
                本地令牌 / Admin Bearer Key
                <input
                  className="input"
                  type="password"
                  name="superwiki_local_token"
                  autoComplete="new-password"
                  data-lpignore="true"
                  placeholder="输入本地令牌"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
              </label>
              {connectionError && <ErrorNotice error={connectionError} />}
              <div className="row-flex justify-end">
                <button className="btn" onClick={() => setConnOpen(false)}>
                  取消
                </button>
                <button className="btn" onClick={saveConnection}>
                  保存并重连
                </button>
              </div>
            </PopoverContent>
          </Popover>
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <div className="breadcrumb">
            {route.page === "products" && openProductId ? (
              <>
                <button className="breadcrumb-link" onClick={() => navigate("products", "")}>产品知识库</button>
                <span>/</span>
                {productLabel?.productId === openProductId ? productLabel.label : "产品详情"}
              </>
            ) : PAGE_TITLES[route.page]}
          </div>
          <div className="topbar-actions" ref={setActions} />
        </header>
        {buildSettings.data?.build_info.build_type === "custom_build" && (
          <div className="integrity-notice" role="status">
            检测到非官方修改版本，请注意数据安全。SuperWiki 个人桌面版官方免费获取：
            <a href="https://github.com/fleixweb/superwiki" target="_blank" rel="noopener noreferrer">github.com/fleixweb/superwiki</a>
          </div>
        )}
        <main id="workspace-main" className="content" tabIndex={-1}>
          {PAGE_KEYS.filter((key) => visited.has(key)).map((key) => (
            <WorkspaceContext.Provider
              key={key}
              value={{ active: route.page === key, actions, navigate }}
            >
              <div
                className="page-panel"
                hidden={route.page !== key}
                data-page={key}
              >
                {key === "products" && (
                  <ProductsPage
                    productId={openProductId}
                    onProductLabelChange={setProductLabel}
                    onProductChange={(id) => {
                      setOpenProductId(id);
                      window.location.hash = `products${id ? `/${encodeURIComponent(id)}` : ""}`;
                    }}
                  />
                )}
                {key === "imports" && <ImportsReviewPage />}
                {key === "proposals" && <ProposalsMcpPage />}
                {key === "search" && <SearchRagAuditPage />}
                {key === "fields" && <FieldCatalogPage />}
                {key === "settings" && <SettingsMcpPage />}
                {key === "dashboard" && (
                  <div className="page-pad">
                    <PageHeading
                      title="总览工作台"
                      description="产品、原始资料与修改审核的当前状态"
                    />
                    <ErrorNotice
                      error={products.error || imports.error || proposals.error}
                    />
                    <div className="stats-grid">
                      {[
                        ["产品总数", products.data?.length],
                        [
                          "含正式版本",
                          products.data?.filter(
                            (p) => p.current_published_version_id,
                          ).length,
                        ],
                        ["待审导入批次", pendingImports],
                        ["待审修改提案", pendingProposals],
                      ].map(([label, count]) => (
                        <div className="stat-card" key={String(label)}>
                          <div className="stat-label">{label}</div>
                          <div className="stat-value">{count ?? "—"}</div>
                        </div>
                      ))}
                    </div>
                    <section className="workflow-guide">
                      <h3>工作流指引</h3>
                      <p>
                        导入资料并审核候选，确认后发布正式版本。在产品详情切换内部与客户视角，核对公开范围；外部
                        AI 工具通过 MCP 使用正式产品知识。
                      </p>
                      <div className="row-flex">
                        <button
                          className="btn"
                          onClick={() => navigate("imports")}
                        >
                          审核资料
                        </button>
                        <button
                          className="btn"
                          onClick={() => navigate("proposals")}
                        >
                          审核修改
                        </button>
                        <button
                          className="btn"
                          onClick={() => navigate("settings")}
                        >
                          连接 AI 工具
                        </button>
                      </div>
                    </section>
                  </div>
                )}
              </div>
            </WorkspaceContext.Provider>
          ))}
        </main>
      </div>
      <Dialog open={commandOpen} onOpenChange={setCommandOpen}>
        <DialogContent className="command-dialog">
          <DialogTitle className="sr-only">快速跳转</DialogTitle>
          <DialogDescription className="sr-only">
            按页面名称、产品名称或型号查找并打开。
          </DialogDescription>
          <Command>
            <CommandInput placeholder="搜索页面、产品名称或型号…" autoFocus />
            <CommandList>
              <CommandEmpty>没有匹配项</CommandEmpty>
              <CommandGroup heading="工作空间">
                {PAGE_KEYS.map((key) => (
                  <CommandItem
                    key={key}
                    value={`page ${PAGE_TITLES[key]}`}
                    onSelect={() => {
                      navigate(key);
                      setCommandOpen(false);
                    }}
                  >
                    <CommandIcon size={14} />
                    {PAGE_TITLES[key]}
                  </CommandItem>
                ))}
              </CommandGroup>
              <CommandGroup heading="产品">
                {products.data?.map((p) => (
                  <CommandItem
                    key={p.product_id}
                    value={`${p.display_name} ${p.model_code || ""} ${p.product_code || ""}`}
                    onSelect={() => {
                      navigate("products", p.product_id);
                      setCommandOpen(false);
                    }}
                  >
                    <Package size={14} />
                    <span className="truncate">{p.display_name}</span>
                    {p.model_code && (
                      <span className={/[\u3400-\u9fff]/.test(p.model_code) ? "model-label" : "mono-chip"}>{p.model_code}</span>
                    )}
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </DialogContent>
      </Dialog>
    </div>
  );
}
