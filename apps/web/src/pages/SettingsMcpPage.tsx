import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Cpu, RefreshCw, Save, Sparkles } from "lucide-react";
import { api, type EmbeddingSettingsView, type RuntimeInfoView } from "../api/client";

type McpClientKey = "claude" | "codex" | "gemini" | "generic";

const CLOUD_PRESETS = [
  {
    label: "硅基流动 SiliconFlow (bge-m3)",
    baseUrl: "https://api.siliconflow.cn/v1",
    model: "BAAI/bge-m3",
    dimensions: 1024,
  },
  {
    label: "阿里云百炼 DashScope (text-embedding-v3)",
    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    model: "text-embedding-v3",
    dimensions: 1024,
  },
  {
    label: "OpenAI (text-embedding-3-small)",
    baseUrl: "https://api.openai.com/v1",
    model: "text-embedding-3-small",
    dimensions: 1536,
  },
];

const MCP_TOOL_LIST = [
  { name: "list_fields", desc: "读取全部 53+ 内置与自定义字段词典，作为 AI 录入防遗漏清单" },
  { name: "create_custom_field", desc: "遇到资料里的品类专属参数（如 OEM 零件号、适配机型）时自动新增自定义字段" },
  { name: "search_products", desc: "按关键词、型号或语义混合检索已发布产品" },
  { name: "compare_products", desc: "对比多个型号规格参数与差异" },
  { name: "match_requirement", desc: "按客户硬性规格要求筛选达标型号" },
  { name: "run_workflow", desc: "生成询盘回复、方案对比表、报价初稿等预设输出" },
  { name: "push_import_candidates", desc: "将 AI 从图文/PDF 提取的产品候选（可附带本地图片）推入待审核队列" },
  { name: "upload_image_asset", desc: "将本机产品图片（PNG/JPEG/WebP，如精修白底图）入库并返回 asset_id" },
  { name: "attach_product_image", desc: "一步把本地图片（支持直接粘贴 Windows 路径）追加到指定型号并生成提案" },
  { name: "create_proposal", desc: "提交结构化修改提案（需人工在界面确认后发布）" },
];

function providerBadge(provider: string): { label: string; className: string } {
  if (provider === "openai_compatible") {
    return { label: "云端高精语义", className: "badge-green" };
  }
  if (provider === "local_onnx") {
    return { label: "本地轻量 ONNX（算完自动释放内存）", className: "badge-blue" };
  }
  return { label: "零配置纯本地检索（结构化 + 分词 + 型号）", className: "badge-amber" };
}

function buildMcpSnippet(
  client: McpClientKey,
  projectPath: string,
  runtimeInfo?: RuntimeInfoView,
): { filename: string; content: string } {
  const cleanPath = projectPath.trim().replace(/\/$/, "");
  const corePath = cleanPath ? `${cleanPath}/services/core` : "services/core";
  const args = ["run", "--project", corePath, "python", "-m", "superwiki_core.api.mcp_server"];
  const env: Record<string, string> = {};
  if (runtimeInfo?.database_url) env.SUPERWIKI_DATABASE_URL = runtimeInfo.database_url;
  if (runtimeInfo?.storage_root) env.SUPERWIKI_STORAGE_ROOT = runtimeInfo.storage_root;

  if (client === "codex") {
    const tomlArgs = args.map((a) => `"${a.replace(/\\/g, "\\\\")}"`).join(", ");
    let toml = `[mcp_servers.superwiki]\ncommand = "uv"\nargs = [${tomlArgs}]\n`;
    if (Object.keys(env).length > 0) {
      toml += `\n[mcp_servers.superwiki.env]\n`;
      for (const [k, v] of Object.entries(env)) {
        toml += `${k} = "${v.replace(/\\/g, "\\\\")}"\n`;
      }
    }
    return {
      filename: "~/.codex/config.toml",
      content: toml,
    };
  }

  const serverEntry: Record<string, unknown> = { command: "uv", args };
  if (Object.keys(env).length > 0) {
    serverEntry.env = env;
  }
  const jsonBody = JSON.stringify(
    {
      mcpServers: {
        superwiki: serverEntry,
      },
    },
    null,
    2,
  );

  if (client === "claude") {
    return {
      filename: "claude_desktop_config.json / .mcp.json",
      content: jsonBody,
    };
  }
  if (client === "gemini") {
    return {
      filename: "~/.gemini/settings.json",
      content: jsonBody,
    };
  }
  return {
    filename: "dsh / Cursor / Windsurf MCP JSON",
    content: jsonBody,
  };
}

export function SettingsMcpPage() {
  const queryClient = useQueryClient();
  const { data: settings, isLoading, error } = useQuery({
    queryKey: ["embedding-settings"],
    queryFn: api.getEmbeddingSettings,
    retry: false,
  });
  const { data: runtimeInfo } = useQuery({
    queryKey: ["runtime-info"],
    queryFn: api.getRuntimeInfo,
    retry: false,
  });

  const [mode, setMode] = useState<EmbeddingSettingsView["embedding_mode"]>("auto");
  const [apiBase, setApiBase] = useState("");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [clearApiKey, setClearApiKey] = useState(false);
  const [cloudModel, setCloudModel] = useState("BAAI/bge-m3");
  const [cloudDims, setCloudDims] = useState("1024");

  const [localEnabled, setLocalEnabled] = useState(false);
  const [localModel, setLocalModel] = useState("intfloat/multilingual-e5-small");
  const [localDims, setLocalDims] = useState("384");
  const [hfEndpoint, setHfEndpoint] = useState("");
  const [idleTtl, setIdleTtl] = useState("180");

  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [mcpClient, setMcpClient] = useState<McpClientKey>("claude");
  const [projectPath, setProjectPath] = useState("");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    if (!settings) return;
    setMode(settings.embedding_mode);
    setApiBase(settings.embedding_api_base || "");
    setApiKeyInput("");
    setClearApiKey(false);
    setCloudModel(settings.embedding_model || "BAAI/bge-m3");
    setCloudDims(String(settings.embedding_dimensions || 1024));
    setLocalEnabled(settings.local_embedding_enabled);
    setLocalModel(settings.local_embedding_model || "intfloat/multilingual-e5-small");
    setLocalDims(String(settings.local_embedding_dimensions || 384));
    setHfEndpoint(settings.local_embedding_hf_endpoint || "");
    setIdleTtl(String(settings.local_embedding_idle_ttl_seconds || 180));
  }, [settings]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateEmbeddingSettings({
        embedding_mode: mode,
        embedding_api_base: apiBase.trim() || null,
        ...(apiKeyInput.trim() ? { embedding_api_key: apiKeyInput.trim() } : {}),
        clear_embedding_api_key: clearApiKey,
        embedding_model: cloudModel.trim() || "BAAI/bge-m3",
        embedding_dimensions: Number(cloudDims) || 1024,
        local_embedding_enabled: localEnabled,
        local_embedding_model: localModel.trim() || "intfloat/multilingual-e5-small",
        local_embedding_dimensions: Number(localDims) || 384,
        local_embedding_hf_endpoint: hfEndpoint.trim() || null,
        local_embedding_idle_ttl_seconds: Number(idleTtl) || 180,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["embedding-settings"], updated);
      setApiKeyInput("");
      setClearApiKey(false);
      setSaveNotice("设置已保存并立即生效。如切换了语义模型或维度，请点击上方「一键重建索引」。");
    },
  });

  const rebuildMutation = useMutation({
    mutationFn: () => api.rebuildIndexes(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["embedding-settings"] });
    },
  });

  const mcpSnippet = useMemo(
    () => buildMcpSnippet(mcpClient, projectPath, runtimeInfo),
    [mcpClient, projectPath, runtimeInfo],
  );

  const copyText = (key: string, text: string) => {
    navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const activeBadge = providerBadge(settings?.active_provider || "none");

  return (
    <div>
      {/* 顶部实时状态 + 一键重建索引 */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">当前检索与向量索引状态</h3>
            <div className="muted">
              支持「云端高精语义 + 本地轻量 ONNX 兜底 + 零配置纯本地检索」三档切换，低配办公电脑也能流畅运行。
            </div>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            disabled={rebuildMutation.isPending || isLoading}
            onClick={() => rebuildMutation.mutate()}
          >
            <RefreshCw size={14} /> {rebuildMutation.isPending ? "正在重建索引..." : "一键重建索引"}
          </button>
        </div>

        {error && (
          <div className="badge-red" style={{ padding: 10, borderRadius: 6, marginBottom: 10 }}>
            无法读取后端设置：{(error as Error).message}
          </div>
        )}

        <div className="stats-grid" style={{ marginBottom: 8 }}>
          <div className="stat-card">
            <div className="stat-label">当前生效引擎</div>
            <div style={{ marginTop: 8 }}>
              <span className={`badge ${activeBadge.className}`}>{activeBadge.label}</span>
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-label">生效模型 / 维度</div>
            <div style={{ fontSize: 15, fontWeight: 600, marginTop: 6 }}>
              {settings?.active_model ? `${settings.active_model} (${settings.active_dimensions}d)` : "未启用向量（纯关键词/结构化）"}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-label">本地 ONNX 运行时</div>
            <div style={{ fontSize: 14, fontWeight: 600, marginTop: 6 }}>
              {settings?.local_onnx_package_installed
                ? settings.local_onnx_loaded
                  ? "已安装 · 内存中（空闲后自动释放）"
                  : "已安装 · 未驻留内存（0 MB 占用）"
                : "未安装可选依赖 fastembed"}
            </div>
          </div>
        </div>

        {rebuildMutation.isError && (
          <div className="badge-red" style={{ padding: 8, borderRadius: 6, marginTop: 8 }}>
            重建索引失败：{(rebuildMutation.error as Error).message}
          </div>
        )}
        {rebuildMutation.isSuccess && (
          <div className="badge-green" style={{ padding: 8, borderRadius: 6, marginTop: 8 }}>
            索引重建完成：已处理 <strong>{rebuildMutation.data.rebuilt_products}</strong> 个已发布产品（引擎：
            {rebuildMutation.data.embedding_provider}
            {rebuildMutation.data.embedding_model ? ` / ${rebuildMutation.data.embedding_model}` : ""}）。
          </div>
        )}
      </div>

      {/* Embedding 双保险设置表单 */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Embedding 检索模式设置</h3>
            <div className="muted">
              无需配置也能用结构化参数 + 中文分词 + 型号检索；需要跨语言模糊语义检索时，按需开启云端或本地轻量 ONNX。
            </div>
          </div>
        </div>

        <div style={{ marginBottom: 14 }}>
          <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>运行策略</label>
          <select
            className="select"
            style={{ width: "100%", maxWidth: 520 }}
            value={mode}
            onChange={(e) => setMode(e.target.value as EmbeddingSettingsView["embedding_mode"])}
          >
            <option value="auto">auto（推荐：双保险 — 有云端 Key 走云端，否则走本地 ONNX，否则纯本地关键词）</option>
            <option value="cloud">cloud（仅使用云端 OpenAI 兼容 Embedding API）</option>
            <option value="local_onnx">local_onnx（仅使用本地轻量 INT8 ONNX，离线零成本，算完自动释放内存）</option>
            <option value="none">none（纯本地零配置：结构化 + jieba 分词 + 型号匹配，0 额外内存）</option>
          </select>
        </div>

        {(mode === "auto" || mode === "cloud") && (
          <div
            style={{
              border: "1px solid var(--border)",
              borderRadius: 8,
              padding: 14,
              marginBottom: 14,
              background: "#f8fafc",
            }}
          >
            <div className="row-flex" style={{ justifyContent: "space-between", marginBottom: 10 }}>
              <strong>
                <Sparkles size={14} style={{ verticalAlign: "-2px" }} /> 云端高精语义（OpenAI 兼容接口，可选）
              </strong>
              <div className="row-flex">
                {CLOUD_PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    className="btn"
                    style={{ fontSize: 12, padding: "4px 8px" }}
                    onClick={() => {
                      setApiBase(preset.baseUrl);
                      setCloudModel(preset.model);
                      setCloudDims(String(preset.dimensions));
                    }}
                  >
                    填入 {preset.label.split(" ")[0]}
                  </button>
                ))}
              </div>
            </div>

            <div className="field-grid" style={{ marginTop: 6 }}>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  API Base URL
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  placeholder="例如 https://api.siliconflow.cn/v1"
                  value={apiBase}
                  onChange={(e) => setApiBase(e.target.value)}
                />
              </div>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  API Key{" "}
                  {settings?.has_embedding_api_key && (
                    <span className="badge badge-green">已保存：{settings.embedding_api_key_masked}</span>
                  )}
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  type="password"
                  placeholder={settings?.has_embedding_api_key ? "留空则保持已保存的 Key 不变" : "输入 sk-..."}
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                />
                {settings?.has_embedding_api_key && (
                  <label className="muted" style={{ display: "inline-flex", alignItems: "center", gap: 6, marginTop: 4 }}>
                    <input
                      type="checkbox"
                      checked={clearApiKey}
                      onChange={(e) => setClearApiKey(e.target.checked)}
                    />
                    清空已保存的 API Key
                  </label>
                )}
              </div>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  Embedding 模型名
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  value={cloudModel}
                  onChange={(e) => setCloudModel(e.target.value)}
                />
              </div>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  向量维度
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  type="number"
                  min={32}
                  max={4096}
                  value={cloudDims}
                  onChange={(e) => setCloudDims(e.target.value)}
                />
              </div>
            </div>
          </div>
        )}

        {(mode === "auto" || mode === "local_onnx") && (
          <div
            style={{
              border: "1px solid var(--border)",
              borderRadius: 8,
              padding: 14,
              marginBottom: 14,
              background: "#f8fafc",
            }}
          >
            <div className="row-flex" style={{ justifyContent: "space-between", marginBottom: 10 }}>
              <strong>
                <Cpu size={14} style={{ verticalAlign: "-2px" }} /> 本地轻量 ONNX 兜底（离线、零费用、算完释放内存）
              </strong>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 500 }}>
                <input
                  type="checkbox"
                  checked={localEnabled}
                  onChange={(e) => setLocalEnabled(e.target.checked)}
                />
                在 auto 模式下启用本地 ONNX 兜底
              </label>
            </div>

            {!settings?.local_onnx_package_installed && (
              <div className="badge-amber" style={{ padding: 8, borderRadius: 6, marginBottom: 10, fontSize: 12 }}>
                当前环境尚未安装可选依赖 <code>fastembed</code>（Apache-2.0）。如需启用本地 ONNX，请先执行：
                <code> uv pip install --project services/core fastembed</code>
              </div>
            )}

            <div className="field-grid" style={{ marginTop: 6 }}>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  本地多语言 ONNX 模型（默认约 120MB INT8）
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  value={localModel}
                  onChange={(e) => setLocalModel(e.target.value)}
                />
              </div>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  向量维度
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  type="number"
                  min={32}
                  max={4096}
                  value={localDims}
                  onChange={(e) => setLocalDims(e.target.value)}
                />
              </div>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  模型下载镜像（HF_ENDPOINT，可选）
                </div>
                <div className="row-flex">
                  <input
                    className="input"
                    style={{ flex: 1 }}
                    placeholder="国内建议 https://hf-mirror.com"
                    value={hfEndpoint}
                    onChange={(e) => setHfEndpoint(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn"
                    style={{ fontSize: 12 }}
                    onClick={() => setHfEndpoint("https://hf-mirror.com")}
                  >
                    填入国内镜像
                  </button>
                </div>
              </div>
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>
                  空闲自动释放内存时间（秒，默认 180）
                </div>
                <input
                  className="input"
                  style={{ width: "100%" }}
                  type="number"
                  min={10}
                  max={86400}
                  value={idleTtl}
                  onChange={(e) => setIdleTtl(e.target.value)}
                />
              </div>
            </div>
          </div>
        )}

        <div className="row-flex">
          <button
            type="button"
            className="btn btn-primary"
            disabled={saveMutation.isPending}
            onClick={() => {
              setSaveNotice(null);
              saveMutation.mutate();
            }}
          >
            <Save size={14} /> {saveMutation.isPending ? "保存中..." : "保存检索设置"}
          </button>
          {saveNotice && <span className="badge badge-green">{saveNotice}</span>}
          {saveMutation.isError && (
            <span className="badge badge-red">{(saveMutation.error as Error).message}</span>
          )}
        </div>
      </div>

      {/* MCP 一键复制配置 */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">AI 工具本地 MCP 一键配置</h3>
            <div className="muted">
              把 SuperWiki 接到你平时用的 Claude / Codex / Gemini / dsh，AI 既能精准查你家产品，也能把产品手册直接解析后推入审核队列。
            </div>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => copyText("mcp", mcpSnippet.content)}
          >
            {copiedKey === "mcp" ? <Check size={14} /> : <Copy size={14} />}
            {copiedKey === "mcp" ? "已复制配置" : "一键复制配置"}
          </button>
        </div>

        <div className="row-flex" style={{ marginBottom: 12 }}>
          {(
            [
              ["claude", "Claude Desktop / Code"],
              ["codex", "Codex CLI"],
              ["gemini", "Gemini CLI"],
              ["generic", "dsh / Cursor / 通用 JSON"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`btn ${mcpClient === key ? "btn-primary" : ""}`}
              onClick={() => setMcpClient(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="row-flex" style={{ marginBottom: 10 }}>
          <span className="muted">SuperWiki 本地目录（可选，填入绝对路径更稳妥）：</span>
          <input
            className="input"
            style={{ flex: 1, minWidth: 260 }}
            placeholder="例如 /home/you/superwiki 或 C:/Users/you/superwiki"
            value={projectPath}
            onChange={(e) => setProjectPath(e.target.value)}
          />
          <span className="badge">{mcpSnippet.filename}</span>
        </div>

        <pre className="pre-box">{mcpSnippet.content}</pre>

        <div style={{ marginTop: 14 }}>
          <div style={{ fontWeight: 600, marginBottom: 6 }}>已暴露的本地 MCP 工具</div>
          <table className="table">
            <thead>
              <tr>
                <th style={{ width: 220 }}>Tool 名称</th>
                <th>用途说明</th>
              </tr>
            </thead>
            <tbody>
              {MCP_TOOL_LIST.map((tool) => (
                <tr key={tool.name}>
                  <td>
                    <code>{tool.name}</code>
                  </td>
                  <td>{tool.desc}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
