import { useEffect, useState } from "react";
import { ArrowUpCircle, ExternalLink, RefreshCw } from "lucide-react";
import type { UpdateCheckView } from "../api/client";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "./ui/dialog";

const shownThisSession = new Set<string>();

function noticeWasShown(version: string): boolean {
  if (shownThisSession.has(version)) return true;
  try {
    return sessionStorage.getItem(`superwiki_update_notice:${version}`) === "shown";
  } catch {
    return false;
  }
}

function markNoticeShown(version: string) {
  shownThisSession.add(version);
  try {
    sessionStorage.setItem(`superwiki_update_notice:${version}`, "shown");
  } catch {
    // Keep session behavior when browser storage is unavailable.
  }
}

export function UpdateNotice({
  update,
  onRecheck,
}: {
  update: UpdateCheckView | null;
  onRecheck: () => Promise<UpdateCheckView>;
}) {
  const [openVersion, setOpenVersion] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [recheckMessage, setRecheckMessage] = useState("");
  const available = update?.status === "ok" && update.has_update;
  const forced = !!available && update.force_update;
  const latest = available ? update.latest_version : null;

  useEffect(() => {
    if (latest && !forced && !noticeWasShown(latest)) {
      markNoticeShown(latest);
      setOpenVersion(latest);
    }
  }, [latest, forced]);

  if (!available) return null;
  const versionLabel = (version: string | null) => version?.replace(/^v?/, "v") || "—";
  const notes = update.release_notes
    ?.replace(/<!--\s*(?:force_update|min_required_version):[\s\S]*?-->/gi, "")
    .replaceAll("[FORCE_UPDATE]", "")
    .trim();
  const recheck = async () => {
    setChecking(true);
    setRecheckMessage("");
    try {
      const result = await onRecheck();
      if (result.status === "unavailable") {
        setRecheckMessage("暂时无法连接版本服务，请检查网络后重试。");
      } else if (result.has_update && result.force_update) {
        setRecheckMessage("当前版本仍需更新，请下载并启动最新版本后重新检测。");
      }
    } catch {
      setRecheckMessage("暂时无法连接版本服务，请检查网络后重试。");
    } finally {
      setChecking(false);
    }
  };

  return (
    <>
      <button
        className="nav-btn update-badge"
        title="发现新版本"
        aria-label="发现新版本"
        onClick={() => setOpenVersion(latest)}
      >
        <ArrowUpCircle size={15} />
        <span className="nav-label">发现新版本</span>
      </button>
      <Dialog
        open={forced || (!!latest && openVersion === latest)}
        onOpenChange={(open) => {
          if (!forced) setOpenVersion(open ? latest : null);
        }}
      >
        <DialogContent
          className="update-dialog"
          showCloseButton={!forced}
          onEscapeKeyDown={(event) => { if (forced) event.preventDefault(); }}
          onInteractOutside={(event) => { if (forced) event.preventDefault(); }}
        >
          <DialogTitle className="dialog-title">
            {forced ? "请更新 SuperWiki 后继续使用" : "SuperWiki 有新版本"}
          </DialogTitle>
          <DialogDescription className="dialog-description">
            {forced
              ? "当前版本已低于本次发布的最低要求，请先更新后继续使用。"
              : "新版已发布，可以查看更新内容并下载。"}
          </DialogDescription>
          <div className="update-version-row">
            <span className="version-text">{versionLabel(update.current_version)}</span>
            <span aria-hidden="true">→</span>
            <span className="version-text">{versionLabel(latest)}</span>
            {update.min_required_version && (
              <span className="update-minimum">
                最低要求 <span className="version-text">{versionLabel(update.min_required_version)}</span>
              </span>
            )}
          </div>
          {update.release_name && <h3 className="update-release-name">{update.release_name}</h3>}
          <div className="update-release-notes">{notes || "更新说明请见 GitHub Release。"}</div>
          {recheckMessage && <p className="update-recheck-message" role="status">{recheckMessage}</p>}
          <div className="dialog-footer update-dialog-footer">
            {forced ? (
              <button className="btn" onClick={() => void recheck()} disabled={checking}>
                <RefreshCw size={14} className={checking ? "spin" : ""} />
                {checking ? "检测中…" : "重新检测版本"}
              </button>
            ) : (
              <button className="btn" onClick={() => setOpenVersion(null)}>稍后提醒</button>
            )}
            <a
              className="btn btn-primary"
              href={update.release_url || undefined}
              target="_blank"
              rel="noopener noreferrer"
            >
              <ExternalLink size={14} />
              {forced ? "前往 GitHub 下载最新版本" : "前往 GitHub 下载新版"}
            </a>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
