import type { ImageAssetRef } from "../api/client";

export const FIELD_GROUPS = [
  ["identity", "产品身份"],
  ["attributes", "产品属性"],
  ["specs_performance", "参数与性能"],
  ["commercial", "商务条件"],
  ["compliance_market", "合规与市场"],
  ["packaging_logistics", "包装与物流"],
  ["sales_knowledge", "销售知识"],
] as const;
export function displayValue(value: unknown, unit?: string | null): string {
  if (value === null || value === undefined || value === "") return "— 未提供";
  const text =
    typeof value === "boolean"
      ? value
        ? "是"
        : "否"
      : typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
  return `${text}${unit ? ` ${unit}` : ""}`;
}
export function isNumericText(value: string) {
  return !/[\u3400-\u9fff]/.test(value) && /^[+\-−≤≥]?\s*\d/.test(value);
}
export function extractImages(value: unknown): ImageAssetRef[] {
  if (!value || typeof value !== "object") return [];
  const raw = value as Record<string, unknown>;
  const items = Array.isArray(raw.items) ? raw.items : [raw];
  return items.filter(
    (item): item is ImageAssetRef =>
      !!item &&
      typeof item === "object" &&
      typeof item.url === "string" &&
      typeof item.asset_id === "string",
  );
}
export function formatDate(value?: string | null, withTime = false) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
  }).format(date);
}
export function statusLabel(status?: string | null) {
  const labels: Record<string, string> = {
    published: "已发布",
    draft: "草稿",
    pending: "待审核",
    pending_review: "待人工审核",
    confirmed: "已确认",
    approved: "已通过",
    rejected: "已拒绝",
    queued: "排队中",
    processing: "解析中",
    review_required: "待审核",
    failed: "失败",
    completed: "已完成",
    superseded: "历史版本",
  };
  return status ? labels[status] || status : "— 未提供";
}
