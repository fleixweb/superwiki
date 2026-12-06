import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Cpu, RefreshCw, Save, Sparkles } from "lucide-react";
import {
  api,
  type EmbeddingSettingsView,
} from "../api/client";
import { PageActions } from "../components/Workspace";
import { TelemetrySettings } from "../components/TelemetrySettings";
import { buildMcpSnippet, type McpClientKey } from "../lib/mcp-config";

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
  {
    name: "list_fields",
    desc: "读取全部 53+ 内置与自定义字段词典，作为 AI 录入防遗漏清单",
  },
  {
    name: "create_custom_field",
    desc: "遇到资料里的品类专属参数（如 OEM 零件号、适配机型）时自动新增自定义字段",
  },
  { name: "search_products", desc: "按关键词、型号或语义混合检索已发布产品" },
  { name: "get_product", desc: "读取产品详情与当前正式版本" },
  { name: "compare_products", desc: "对比多个型号规格参数与差异" },
  { name: "match_requirements", desc: "按客户硬性规格要求筛选达标型号" },
  {
    name: "run_workflow",
    desc: "生成询盘回复、方案对比表、报价初稿等预设输出",
  },
  {
    name: "push_import_candidates",
    desc: "将 AI 从图文/PDF 提取的产品候选（可附带本地图片）推入待审核队列",
  },
  {
    name: "upload_image_asset",
    desc: "将本机产品图片（PNG/JPEG/WebP，如精修白底图）入库并返回 asset_id",
  },
  {
    name: "attach_product_image",
    desc: "一步把本地图片（支持直接粘贴 Windows 路径）追加到指定型号并生成提案",
  },
  {
    name: "create_proposal",
    desc: "提交结构化修改提案（需人工在界面确认后发布）",
  },
];

function providerBadge(provider: string): { label: string; className: string } {
  if (provider === "openai_compatible") {
    return { label: "云端高精语义", className: "badge-green" };
  }
  if (provider === "local_onnx") {
    return {
      label: "本地轻量 ONNX（算完自动释放内存）",
      className: "badge-blue",
    };
  }
  return {
    label: "纯本地关键词检索",
    className: "badge-amber",
  };
}

export function SettingsMcpPage() {
  const queryClient = useQueryClient();
  const {
    data: settings,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["embedding-settings"],
    queryFn: api.getEmbeddingSettings,
    retry: false,
  });
  const { data: runtimeInfo } = useQuery({
    queryKey: ["runtime-info"],
    queryFn: api.getRuntimeInfo,
    retry: false,
  });

  const [mode, setMode] =
    useState<EmbeddingSettingsView["embedding_mode"]>("auto");
  const [apiBase, setApiBase] = useState("");
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [clearApiKey, setClearApiKey] = useState(false);
  const [cloudModel, setCloudModel] = useState("BAAI/bge-m3");
  const [cloudDims, setCloudDims] = useState("1024");

  const [localEnabled, setLocalEnabled] = useState(false);
  const [localModel, setLocalModel] = useState(
    "intfloat/multilingual-e5-small",
  );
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
    setLocalModel(
      settings.local_embedding_model || "intfloat/multilingual-e5-small",
    );
    setLocalDims(String(settings.local_embedding_dimensions || 384));
    setHfEndpoint(settings.local_embedding_hf_endpoint || "");
    setIdleTtl(String(settings.local_embedding_idle_ttl_seconds || 180));
  }, [settings]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.updateEmbeddingSettings({
        embedding_mode: mode,
        embedding_api_base: apiBase.trim() || null,
        ...(apiKeyInput.trim()
          ? { embedding_api_key: apiKeyInput.trim() }
          : {}),
        clear_embedding_api_key: clearApiKey,
        embedding_model: cloudModel.trim() || "BAAI/bge-m3",
        embedding_dimensions: Number(cloudDims) || 1024,
        local_embedding_enabled: localEnabled,
        local_embedding_model:
          localModel.trim() || "intfloat/multilingual-e5-small",
        local_embedding_dimensions: Number(localDims) || 384,
        local_embedding_hf_endpoint: hfEndpoint.trim() || null,
        local_embedding_idle_ttl_seconds: Number(idleTtl) || 180,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["embedding-settings"], updated);
      setApiKeyInput("");
      setClearApiKey(false);
      setSaveNotice(
        "设置已保存并立即生效。如切换了语义模型或维度，请点击上方「一键重建索引」。",
      );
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
    <div className="settings-page">
      <PageActions>
        <button
          type="button"
          className="btn btn-primary"
          disabled={rebuildMutation.isPending || isLoading}
          onClick={() => rebuildMutation.mutate()}
        >
          <RefreshCw size={14} />
          {rebuildMutation.isPending ? "重建中..." : "重建索引"}
        </button>
      </PageActions>
      <header className="settings-heading">
        <h2>检索与 MCP 设置</h2>
      </header>
      <div className="settings-status">
        <div>
          <span>当前引擎</span>
          <strong className={`badge ${activeBadge.className}`}>
            {activeBadge.label}
          </strong>
          {settings?.active_provider === "none" && (
            <small className="settings-status-detail">结构化 · 中文分词 · 型号匹配</small>
          )}
        </div>
        <div>
          <span>生效模型</span>
          <strong>
            {settings?.active_model
              ? `${settings.active_model} · ${settings.active_dimensions}d`
              : "未启用向量"}
          </strong>
        </div>
        <div>
          <span>本地 ONNX</span>
          <strong>
            {settings?.local_onnx_package_installed
              ? settings.local_onnx_loaded
                ? "已加载"
                : "已安装 · 空闲"
              : "未安装 fastembed"}
          </strong>
        </div>
      </div>
      {(error || rebuildMutation.isError) && (
        <div className="settings-message error">
          {error
            ? `无法读取后端设置：${(error as Error).message}`
            : `重建索引失败：${(rebuildMutation.error as Error).message}`}
        </div>
      )}
      {rebuildMutation.isSuccess && (
        <div className="settings-message success">
          已重建 {rebuildMutation.data.rebuilt_products} 个已发布产品 ·{" "}
          {rebuildMutation.data.embedding_provider}
          {rebuildMutation.data.embedding_model
            ? ` / ${rebuildMutation.data.embedding_model}`
            : ""}
        </div>
      )}

      <TelemetrySettings />
      <section className="settings-section settings-card">
        <div className="settings-section-head">
          <h3>Embedding 检索</h3>
          <p>选择语义检索的运行方式。关键词、型号和结构化检索始终可用。</p>
        </div>
        <div className="settings-row">
          <div>
            <strong>运行策略</strong>
            <small>自动选择可用的语义引擎</small>
          </div>
          <select
            className="select settings-control"
            value={mode}
            onChange={(e) =>
              setMode(e.target.value as EmbeddingSettingsView["embedding_mode"])
            }
          >
            <option value="auto">自动（云端 → 本地 → 关键词）</option>
            <option value="cloud">云端 API</option>
            <option value="local_onnx">本地 ONNX</option>
            <option value="none">关键词与结构化</option>
          </select>
        </div>
        {(mode === "auto" || mode === "cloud") && (
          <div className="settings-subsection">
            <div className="settings-subhead">
              <div>
                <strong>
                  <Sparkles size={14} /> 云端 Embedding
                </strong>
                {settings?.has_embedding_api_key && (
                  <small>已保存密钥：{settings.embedding_api_key_masked}</small>
                )}
              </div>
              <div className="row-flex">
                {CLOUD_PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    className="btn btn-sm"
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
            <label className="settings-row">
              <span>
                <strong>API Base URL</strong>
                <small>OpenAI 兼容服务地址</small>
              </span>
              <input
                className="input settings-control"
                name="embedding_api_base"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="https://api.siliconflow.cn/v1"
                value={apiBase}
                onChange={(e) => setApiBase(e.target.value)}
              />
            </label>
            <label className="settings-row">
              <span>
                <strong>API Key</strong>
                <small>
                  {settings?.has_embedding_api_key
                    ? "留空则保留当前密钥"
                    : "密钥仅保存在本地服务"}
                </small>
              </span>
              <input
                className="input settings-control"
                type="password"
                name="embedding_secret_key"
                autoComplete="new-password"
                data-lpignore="true"
                placeholder={
                  settings?.has_embedding_api_key
                    ? "留空保持不变"
                    : "输入 API Key"
                }
                value={apiKeyInput}
                onChange={(e) => setApiKeyInput(e.target.value)}
              />
            </label>
            {settings?.has_embedding_api_key && (
              <label className="settings-row">
                <span>
                  <strong>清除已保存的密钥</strong>
                </span>
                <input
                  type="checkbox"
                  checked={clearApiKey}
                  onChange={(e) => setClearApiKey(e.target.checked)}
                />
              </label>
            )}
            <details className="settings-advanced">
              <summary>模型与向量参数</summary>
              <div className="settings-row">
                <span>
                  <strong>模型名称</strong>
                </span>
                <input
                  className="input settings-control"
                  value={cloudModel}
                  onChange={(e) => setCloudModel(e.target.value)}
                />
              </div>
              <div className="settings-row">
                <span>
                  <strong>向量维度</strong>
                </span>
                <input
                  className="input settings-control"
                  type="number"
                  min={32}
                  max={4096}
                  value={cloudDims}
                  onChange={(e) => setCloudDims(e.target.value)}
                />
              </div>
            </details>
          </div>
        )}
        {(mode === "auto" || mode === "local_onnx") && (
          <div className="settings-subsection">
            <div className="settings-subhead">
              <div>
                <strong>
                  <Cpu size={14} /> 本地 ONNX
                </strong>
                <small>离线运行，空闲后释放模型内存</small>
              </div>
              <label className="settings-check">
                <input
                  type="checkbox"
                  checked={localEnabled}
                  onChange={(e) => setLocalEnabled(e.target.checked)}
                />{" "}
                自动模式下启用
              </label>
            </div>
            {!settings?.local_onnx_package_installed && (
              <div className="settings-message">
                未安装可选依赖 fastembed（Apache-2.0）· `uv pip install
                --project services/core fastembed`
              </div>
            )}
            <details className="settings-advanced">
              <summary>本地模型参数</summary>
              <div className="settings-row">
                <span>
                  <strong>模型名称</strong>
                </span>
                <input
                  className="input settings-control"
                  value={localModel}
                  onChange={(e) => setLocalModel(e.target.value)}
                />
              </div>
              <div className="settings-row">
                <span>
                  <strong>向量维度</strong>
                </span>
                <input
                  className="input settings-control"
                  type="number"
                  min={32}
                  max={4096}
                  value={localDims}
                  onChange={(e) => setLocalDims(e.target.value)}
                />
              </div>
              <div className="settings-row">
                <span>
                  <strong>模型镜像</strong>
                  <small>HF_ENDPOINT，可选</small>
                </span>
                <div className="row-flex settings-control">
                  <input
                    className="input"
                    value={hfEndpoint}
                    placeholder="https://hf-mirror.com"
                    onChange={(e) => setHfEndpoint(e.target.value)}
                  />
                  <button
                    className="btn btn-sm"
                    onClick={() => setHfEndpoint("https://hf-mirror.com")}
                  >
                    填入镜像
                  </button>
                </div>
              </div>
              <div className="settings-row">
                <span>
                  <strong>空闲释放时间</strong>
                  <small>秒</small>
                </span>
                <input
                  className="input settings-control"
                  type="number"
                  min={10}
                  max={86400}
                  value={idleTtl}
                  onChange={(e) => setIdleTtl(e.target.value)}
                />
              </div>
            </details>
          </div>
        )}
        <div className="settings-save">
          <span>
            {saveNotice ||
              (saveMutation.isError
                ? (saveMutation.error as Error).message
                : "更改仅在保存后生效")}
          </span>
          <button
            type="button"
            className="btn"
            disabled={saveMutation.isPending}
            onClick={() => {
              setSaveNotice(null);
              saveMutation.mutate();
            }}
          >
            <Save size={14} />
            {saveMutation.isPending ? "保存中..." : "保存更改"}
          </button>
        </div>
      </section>

      <section className="settings-section settings-card">
        <div className="settings-section-head">
          <h3>AI 工具连接</h3>
          <p>为桌面 AI 客户端生成本地 MCP 配置。</p>
        </div>
        <div className="settings-row">
          <div>
            <strong>客户端</strong>
            <small>{mcpSnippet.filename}</small>
          </div>
          <div className="client-select">
            {(
              [
                ["claude", "Claude"],
                ["codex", "Codex"],
                ["gemini", "Gemini"],
                ["generic", "通用 JSON"],
              ] as const
            ).map(([key, label]) => (
              <button
                className={mcpClient === key ? "active" : ""}
                key={key}
                onClick={() => setMcpClient(key)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="settings-row">
          <div>
            <strong>项目目录</strong>
            <small>可选，填写后生成绝对路径配置</small>
          </div>
          <input
            className="input settings-control"
            name="superwiki_project_path"
            autoComplete="off"
            placeholder="/home/you/superwiki"
            value={projectPath}
            onChange={(e) => setProjectPath(e.target.value)}
          />
        </div>
        <div className="settings-code-head">
          <span>配置预览</span>
          <button
            className="btn btn-sm"
            onClick={() => copyText("mcp", mcpSnippet.content)}
          >
            {copiedKey === "mcp" ? <Check size={13} /> : <Copy size={13} />}
            {copiedKey === "mcp" ? "已复制" : "复制配置"}
          </button>
        </div>
        <pre className="pre-box">{mcpSnippet.content}</pre>
        <details className="settings-advanced">
          <summary>可用 MCP 工具（{MCP_TOOL_LIST.length}）</summary>
          {MCP_TOOL_LIST.map((tool) => (
            <div className="tool-row" key={tool.name}>
              <code>{tool.name}</code>
              <span>{tool.desc}</span>
            </div>
          ))}
        </details>
      </section>
    </div>
  );
}
