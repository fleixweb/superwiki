import type { ReactNode } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { displayValue, isNumericText } from "../lib/presentation";

export function ErrorNotice({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  if (!error) return null;
  return (
    <div className="notice error-notice" role="alert">
      <AlertCircle size={15} />
      <span>{error instanceof Error ? error.message : String(error)}</span>
      {retry && (
        <button className="btn btn-sm" onClick={retry}>
          <RefreshCw size={13} />
          重试
        </button>
      )}
    </div>
  );
}
export function EmptyState({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}
export function Status({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "warning" | "error" | "success";
}) {
  return (
    <span
      className={`status-label ${tone === "warning" || tone === "error" ? "status-chip" : ""}`}
    >
      {tone !== "neutral" && (
        <span
          className={`dot dot-${tone === "warning" ? "amber" : tone === "error" ? "red" : "green"}`}
        />
      )}
      {children}
    </span>
  );
}
export function ValueText({
  value,
  unit,
}: {
  value: unknown;
  unit?: string | null;
}) {
  if (Array.isArray(value)) {
    return (
      <span className="structured-array">
        {value.length ? (
          value.map((item, index) => (
            <span key={index}>
              <ValueText value={item} />
            </span>
          ))
        ) : (
          <span className="muted">— 未提供</span>
        )}
      </span>
    );
  }
  if (value && typeof value === "object") {
    return (
      <span className="structured-value" role="list">
        {Object.entries(value).map(([key, item]) => (
          <span role="listitem" key={key}>
            <span className="structured-key">{key}</span>
            <span>
              <ValueText value={item} />
            </span>
          </span>
        ))}
      </span>
    );
  }
  const text = displayValue(value, unit);
  return (
    <span
      className={
        isNumericText(text)
          ? "numeric-value"
          : text === "— 未提供"
            ? "muted"
            : "value-text"
      }
    >
      {text}
    </span>
  );
}
export function LoadingRows({ count = 6 }: { count?: number }) {
  return (
    <div className="loading-rows" role="status" aria-label="正在加载">
      {Array.from({ length: count }, (_, i) => (
        <div className="loading-row" key={i}>
          <span className="skeleton-bar" style={{ width: 160 }} />
          <span className="skeleton-bar" style={{ width: 70 }} />
          <span className="skeleton-bar" style={{ width: 110 }} />
        </div>
      ))}
    </div>
  );
}
