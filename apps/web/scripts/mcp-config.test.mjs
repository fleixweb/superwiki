import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/lib/mcp-config.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
});
const { buildMcpSnippet } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);
const coreProject = fileURLToPath(new URL("../../../services/core", import.meta.url));

function parseToml(content) {
  return JSON.parse(execFileSync("uv", [
    "run", "--project", coreProject, "python", "-c",
    "import json, sys, tomllib; json.dump(tomllib.loads(sys.stdin.read()), sys.stdout)",
  ], { input: content, encoding: "utf8" }));
}

test("Codex TOML round-trips quotes, backslashes and control characters", () => {
  const projectPath = '/home/demo/project"archive\\line1\nline2';
  const storageRoot = '/home/demo/storage"archive\\line1\nline2';
  const controls = Array.from({ length: 32 }, (_, index) => String.fromCharCode(index)).join("");
  const databaseUrl = `postgresql://demo/fixture"\\\r\t${controls}\x7f`;
  const snippet = buildMcpSnippet("codex", projectPath, {
    runtime_mode: "web",
    database_url: databaseUrl,
    storage_root: storageRoot,
  });
  const server = parseToml(snippet.content).mcp_servers.superwiki;

  assert.equal(snippet.filename, "~/.codex/config.toml");
  assert.equal(server.command, "uv");
  assert.deepEqual(server.args, [
    "run", "--project", `${projectPath}/services/core`,
    "python", "-m", "superwiki_core.api.mcp_server",
  ]);
  assert.deepEqual(server.env, {
    SUPERWIKI_DATABASE_URL: databaseUrl,
    SUPERWIKI_STORAGE_ROOT: storageRoot,
  });
});

test("Codex TOML retains Windows paths and works without runtime settings", () => {
  const projectPath = "C:\\demo\\superwiki";
  const storageRoot = "C:\\demo\\storage";
  const server = parseToml(buildMcpSnippet("codex", projectPath, {
    runtime_mode: "desktop",
    database_url: "",
    storage_root: storageRoot,
  }).content).mcp_servers.superwiki;
  assert.equal(server.args[2], `${projectPath}/services/core`);
  assert.deepEqual(server.env, { SUPERWIKI_STORAGE_ROOT: storageRoot });

  const fallback = parseToml(buildMcpSnippet("codex", "").content).mcp_servers.superwiki;
  assert.equal(fallback.args[2], "services/core");
  assert.equal(fallback.env, undefined);
});

for (const client of ["claude", "gemini", "generic"]) {
  test(`${client} JSON keeps runtime paths intact`, () => {
    const runtimeInfo = {
      runtime_mode: "web",
      database_url: "postgresql://demo/test",
      storage_root: '/home/demo/storage"archive\\line1\nline2',
    };
    const snippet = buildMcpSnippet(client, "/demo/project/", runtimeInfo);
    const server = JSON.parse(snippet.content).mcpServers.superwiki;
    assert.equal(server.command, "uv");
    assert.equal(server.args[2], "/demo/project/services/core");
    assert.deepEqual(server.env, {
      SUPERWIKI_DATABASE_URL: runtimeInfo.database_url,
      SUPERWIKI_STORAGE_ROOT: runtimeInfo.storage_root,
    });
  });
}
