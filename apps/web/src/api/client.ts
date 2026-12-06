export interface ReadinessView {
  status: string;
  db: string;
  version: string;
}

export interface TelemetrySettingsView {
  runtime_mode: "desktop" | "self_hosted";
  telemetry_supported: boolean;
  telemetry_enabled: boolean;
  hardware_telemetry_enabled: boolean;
  integrity_reporting_enabled: boolean;
  anonymous_install_id: string | null;
  build_info: {
    build_type: "official_release" | "source_build" | "custom_build";
    build_id: string | null;
    integrity_status: "verified" | "unsigned_source" | "modified";
  };
}

export interface UpdateCheckView {
  status: "ok" | "no_release" | "unavailable" | "disabled";
  current_version: string;
  latest_version: string | null;
  has_update: boolean;
  force_update: boolean;
  release_name: string | null;
  release_notes: string | null;
  release_url: string | null;
  published_at: string | null;
  min_required_version?: string | null;
}

export interface FieldDefinitionItem {
  id: string;
  field_key: string;
  definition_version: number;
  group_key: string;
  value_type: string;
  lifecycle: string;
  label_i18n: Record<string, string>;
  standard_unit: string | null;
  capabilities: Record<string, unknown>;
  sort_order: number;
}

export interface ImageAssetRef {
  asset_id: string;
  url: string;
  role?: string;
  filename?: string | null;
  mime_type?: string;
  byte_size?: number;
  sha256?: string;
  caption?: string | null;
}

export interface ProductListItem {
  product_id: string;
  product_code: string | null;
  current_published_version_id: string | null;
  latest_version_id: string | null;
  latest_version_number: number;
  latest_status: string | null;
  display_name: string;
  model_code: string | null;
  images?: ImageAssetRef[];
  updated_at: string;
}

export interface ProductDetailFieldValue {
  value: unknown;
  unit?: string | null;
  value_type?: string | null;
  confidence?: number | null;
}

export interface ProductDetailResponse {
  product_id: string;
  product_code: string | null;
  version_id: string;
  version_number: number;
  status: string;
  display_name: string;
  model_code: string | null;
  audience: "internal" | "external";
  published_at: string | null;
  fields: Record<string, ProductDetailFieldValue>;
  schema_snapshot?: {
    fields?: Record<
      string,
      {
        group_key?: string;
        value_type?: string;
        label_i18n?: Record<string, string>;
        standard_unit?: string | null;
      }
    >;
  };
  internal_only_keys: string[];
  versions: Array<{
    version_id: string;
    version_number: number;
    status: string;
    published_at: string | null;
  }>;
}

export interface ImportJobItem {
  import_job_id: string;
  source_type: string;
  source_label: string;
  status: string;
  parser_version: string;
  retry_count: number;
  error_code: string | null;
  created_at: string;
}

export interface CandidateReviewWarning {
  code: string;
  message: string;
  field_key?: string;
}

export interface ImportCandidateItem {
  candidate_id: string;
  display_name: string;
  model_code: string | null;
  fields: Array<{
    field_key: string;
    value: unknown;
    unit?: string | null;
    confidence?: number;
  }>;
  source_locator: Record<string, unknown>;
  confidence: number | null;
  review_status: string;
  review_warnings?: CandidateReviewWarning[];
  target_product_id: string | null;
  target_version_id: string | null;
}

export interface ProposalItem {
  proposal_id: string;
  product_id: string;
  base_version_id: string;
  summary: string;
  status: string;
  content_hash: string;
  diff_preview: Array<{
    field_key: string;
    change_type: string;
    before: unknown;
    after: unknown;
    unit?: string | null;
  }>;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  occurred_at: string;
  actor_type: string;
  resource_type: string;
  resource_id: string | null;
  action: string;
  outcome: string;
  error_code: string | null;
}

export interface SearchMatchedField {
  field_key: string;
  label?: string;
  value: unknown;
  unit?: string | null;
  status?: string;
}

export interface EvidenceGap {
  reason: string;
  field_key?: string;
  product_id?: string;
  product_version_id?: string;
  version_number?: number;
}

export interface SearchResponse {
  items: Array<{
    product_id: string;
    product_version_id: string;
    version_number: number;
    display_name: string;
    model_code: string | null;
    is_published: boolean;
    score: number;
    matched_blocks: Array<{
      block_type: string;
      snippet: string;
      source: string;
      score: number;
    }>;
    matched_fields?: SearchMatchedField[];
    evidence_gaps?: EvidenceGap[];
    filter_evaluation?: {
      matched?: Array<{
        field_key: string;
        operator?: string;
        expected?: unknown;
        actual?: unknown;
      }>;
      unknown?: Array<{ field_key: string; reason?: string }>;
      unmatched?: Array<{
        field_key: string;
        expected?: unknown;
        actual?: unknown;
      }>;
    };
    matched_relations: Array<{
      subject_id: string;
      predicate: string;
      object_id: string;
    }>;
  }>;
  total: number;
  strategy_used: string;
}

export interface WorkflowResponse {
  workflow_key: string;
  output_mode: string;
  is_draft: boolean;
  answer_type: string;
  content: string;
  evidence_gaps?: EvidenceGap[];
  citations: Array<{
    product_id: string;
    product_version_id: string;
    version_number?: number;
    product_name: string;
    model_code: string | null;
    matched_fields?: SearchMatchedField[];
  }>;
}

export interface EmbeddingSettingsView {
  embedding_mode: "auto" | "cloud" | "local_onnx" | "none";
  embedding_api_base: string | null;
  has_embedding_api_key: boolean;
  embedding_api_key_masked: string | null;
  embedding_model: string;
  embedding_dimensions: number;
  local_embedding_enabled: boolean;
  local_embedding_model: string;
  local_embedding_dimensions: number;
  local_embedding_cache_dir: string | null;
  local_embedding_hf_endpoint: string | null;
  local_embedding_idle_ttl_seconds: number;
  active_provider: "openai_compatible" | "local_onnx" | "none";
  active_model: string | null;
  active_dimensions: number | null;
  active_profile_key: string | null;
  local_onnx_package_installed: boolean;
  local_onnx_loaded: boolean;
}

export interface RuntimeInfoView {
  runtime_mode: string;
  database_url: string;
  storage_root: string;
}

export interface RebuildIndexesResponse {
  rebuilt_products: number;
  embedding_provider: string;
  embedding_model: string | null;
}

const TOKEN_STORAGE_KEY = "superwiki_admin_token";
const BASE_URL_STORAGE_KEY = "superwiki_api_base_url";

function sanitizeBaseUrl(raw: string): string {
  const trimmed = raw.trim().replace(/\/$/, "");
  if (!trimmed) return "";
  if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
    return trimmed;
  }
  return "";
}

export function getApiConfig(): { baseUrl: string; token: string } {
  return {
    baseUrl: sanitizeBaseUrl(localStorage.getItem(BASE_URL_STORAGE_KEY) || ""),
    token: localStorage.getItem(TOKEN_STORAGE_KEY) || "",
  };
}

export function setApiConfig(baseUrl: string, token: string): void {
  localStorage.setItem(BASE_URL_STORAGE_KEY, sanitizeBaseUrl(baseUrl));
  localStorage.setItem(TOKEN_STORAGE_KEY, token.trim());
}

export function resolveAssetUrl(url: string): string {
  if (!url) return "";
  if (url.startsWith("http://") || url.startsWith("https://")) return url;
  const { baseUrl } = getApiConfig();
  return `${baseUrl}${url}`;
}

export function getAdminHeaders(initial?: HeadersInit): Headers {
  const { token } = getApiConfig();
  const headers = new Headers(initial);
  if (token) {
    if (token.startsWith("sw_adm_")) {
      headers.set("Authorization", `Bearer ${token}`);
    } else {
      headers.set("X-Local-Admin-Token", token);
    }
  }
  return headers;
}

export async function fetchAssetBlob(
  url: string,
  signal: AbortSignal,
): Promise<Blob> {
  const target = new URL(resolveAssetUrl(url), window.location.href);
  const { baseUrl } = getApiConfig();
  const apiOrigin = new URL(baseUrl || window.location.href).origin;
  const headers =
    target.origin === apiOrigin ? getAdminHeaders() : new Headers();
  const response = await fetch(target.href, {
    headers,
    signal,
    redirect: "error",
  });
  if (!response.ok) {
    throw new Error(`Image request failed: HTTP ${response.status}`);
  }
  return response.blob();
}

export interface DesktopRuntimeInfo {
  api_base_url: string;
  local_admin_token: string;
  pg_port: number;
  api_port: number;
  data_dir: string;
  managed_pg_started: boolean;
  managed_api_started: boolean;
  status_note: string;
}

export async function detectDesktopRuntime(): Promise<DesktopRuntimeInfo | null> {
  const win = window as unknown as {
    __TAURI_INTERNALS__?: {
      invoke: (
        cmd: string,
        args?: Record<string, unknown>,
      ) => Promise<DesktopRuntimeInfo>;
    };
  };
  if (!win.__TAURI_INTERNALS__?.invoke) {
    return null;
  }
  try {
    const info = await win.__TAURI_INTERNALS__.invoke("get_local_runtime_info");
    setApiConfig(info.api_base_url, info.local_admin_token);
    return info;
  } catch {
    return null;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { baseUrl } = getApiConfig();
  const headers = getAdminHeaders(init.headers);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${baseUrl}${path}`, { ...init, headers });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const err = (await res.json()) as { code?: string; message?: string };
      message = err.code
        ? `[${err.code}] ${err.message || message}`
        : err.message || message;
    } catch {
      // ignore non-json error body
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const api = {
  getTelemetrySettings: () => request<TelemetrySettingsView>("/api/v1/admin/settings/telemetry"),
  updateTelemetrySettings: (payload: { telemetry_enabled?: boolean; hardware_telemetry_enabled?: boolean; integrity_reporting_enabled?: boolean; reset_install_id?: boolean }) =>
    request<TelemetrySettingsView>("/api/v1/admin/settings/telemetry", { method: "PUT", body: JSON.stringify(payload) }),
  healthz: () => request<{ status: string; version: string }>("/healthz"),
  readyz: () => request<ReadinessView>("/readyz"),
  checkUpdates: (forceRefresh = false) => request<UpdateCheckView>(
    `/api/v1/admin/updates/check${forceRefresh ? "?force_refresh=true" : ""}`,
  ),
  listFields: () => request<FieldDefinitionItem[]>("/api/v1/admin/fields"),
  createField: (payload: Record<string, unknown>) =>
    request<FieldDefinitionItem>("/api/v1/admin/fields", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchField: (fieldKey: string, payload: Record<string, unknown>) =>
    request<FieldDefinitionItem>(
      `/api/v1/admin/fields/${encodeURIComponent(fieldKey)}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
    ),
  listProducts: () => request<ProductListItem[]>("/api/v1/admin/products"),
  getProductDetail: async (
    productId: string,
    audience: "internal" | "external" = "internal",
  ): Promise<ProductDetailResponse> => {
    const detail = await request<
      Omit<ProductDetailResponse, "fields"> & {
        fields: Record<string, unknown>;
      }
    >(
      `/api/v1/admin/products/${productId}?audience=${encodeURIComponent(audience)}`,
    );
    // The admin endpoint returns display values, with type and unit metadata in the snapshot.
    const fields = Object.fromEntries(
      Object.entries(detail.fields).map(([key, value]) => {
        const schema = detail.schema_snapshot?.fields?.[key];
        return [
          key,
          {
            value,
            value_type: schema?.value_type,
            unit: typeof value === "number" ? schema?.standard_unit : undefined,
          },
        ];
      }),
    );
    return { ...detail, fields };
  },
  createProduct: (payload: Record<string, unknown>) =>
    request<{ product_id: string; version_id: string }>(
      "/api/v1/admin/products",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),
  publishVersion: (productId: string, versionId: string) =>
    request(
      `/api/v1/admin/products/${productId}/versions/${versionId}/publish`,
      {
        method: "POST",
      },
    ),
  uploadProductImage: (
    productId: string,
    file: File,
    role = "product_photo",
  ) => {
    const form = new FormData();
    form.append("file", file);
    return request<{
      product_id: string;
      image: ImageAssetRef;
      images: ImageAssetRef[];
    }>(
      `/api/v1/admin/products/${productId}/images?role=${encodeURIComponent(role)}`,
      { method: "POST", body: form },
    );
  },
  listImports: () => request<ImportJobItem[]>("/api/v1/admin/imports"),
  uploadImport: (file: File, sourceType: string) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ import_job_id: string; task_id: string }>(
      `/api/v1/admin/imports?source_type=${encodeURIComponent(sourceType)}`,
      { method: "POST", body: form },
    );
  },
  listCandidates: (jobId: string) =>
    request<ImportCandidateItem[]>(`/api/v1/admin/imports/${jobId}/candidates`),
  reviewCandidate: (jobId: string, payload: Record<string, unknown>) =>
    request(`/api/v1/admin/imports/${jobId}/review`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reviewCandidatesBatch: (
    jobId: string,
    payload: { publish_immediately?: boolean; skip_flagged?: boolean },
  ) =>
    request<{
      import_job_id: string;
      approved_count: number;
      skipped_flagged_count: number;
      failed_count?: number;
      errors?: Array<{
        candidate_id: string;
        display_name: string;
        code: string;
        message: string;
      }>;
      remaining_pending: number;
      job_status: string;
    }>(`/api/v1/admin/imports/${jobId}/review-batch`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteImportSource: (jobId: string) =>
    request(`/api/v1/admin/imports/${jobId}/source`, { method: "DELETE" }),
  listProposals: () => request<ProposalItem[]>("/api/v1/admin/proposals"),
  confirmProposal: (proposalId: string) =>
    request(`/api/v1/admin/proposals/${proposalId}/confirm`, {
      method: "POST",
    }),
  search: (query: string) =>
    request<SearchResponse>("/api/v1/admin/search", {
      method: "POST",
      body: JSON.stringify({ query, strategy: "hybrid_default", top_k: 10 }),
    }),
  runWorkflow: (workflowKey: string, query: string) =>
    request<WorkflowResponse>(`/api/v1/admin/workflows/${workflowKey}/run`, {
      method: "POST",
      body: JSON.stringify({ query, top_k: 5 }),
    }),
  listAuditLogs: () => request<AuditLogItem[]>("/api/v1/admin/audit-logs"),
  getRuntimeInfo: () =>
    request<RuntimeInfoView>("/api/v1/admin/settings/runtime-info"),
  getEmbeddingSettings: () =>
    request<EmbeddingSettingsView>("/api/v1/admin/settings/embedding"),
  updateEmbeddingSettings: (payload: Record<string, unknown>) =>
    request<EmbeddingSettingsView>("/api/v1/admin/settings/embedding", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  rebuildIndexes: () =>
    request<RebuildIndexesResponse>("/api/v1/admin/indexes/rebuild", {
      method: "POST",
    }),
};
