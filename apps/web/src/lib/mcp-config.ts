import type { RuntimeInfoView } from "../api/client";

export type McpClientKey = "claude" | "codex" | "gemini" | "generic";

function tomlBasicString(value: string): string {
  // JSON string escapes are valid TOML; DEL also needs escaping in TOML.
  return JSON.stringify(value).replace(/\u007f/g, "\\u007f");
}

export function buildMcpSnippet(
  client: McpClientKey,
  projectPath: string,
  runtimeInfo?: RuntimeInfoView,
): { filename: string; content: string } {
  const cleanPath = projectPath.trim().replace(/\/$/, "");
  const corePath = cleanPath ? `${cleanPath}/services/core` : "services/core";
  const args = [
    "run",
    "--project",
    corePath,
    "python",
    "-m",
    "superwiki_core.api.mcp_server",
  ];
  const env: Record<string, string> = {};
  if (runtimeInfo?.database_url)
    env.SUPERWIKI_DATABASE_URL = runtimeInfo.database_url;
  if (runtimeInfo?.storage_root)
    env.SUPERWIKI_STORAGE_ROOT = runtimeInfo.storage_root;

  if (client === "codex") {
    const tomlArgs = args.map(tomlBasicString).join(", ");
    let toml = `[mcp_servers.superwiki]\ncommand = "uv"\nargs = [${tomlArgs}]\n`;
    if (Object.keys(env).length > 0) {
      toml += `\n[mcp_servers.superwiki.env]\n`;
      for (const [k, v] of Object.entries(env)) {
        toml += `${k} = ${tomlBasicString(v)}\n`;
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
