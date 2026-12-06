import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, RotateCcw } from "lucide-react";
import { api } from "../api/client";
import { Switch } from "./ui/switch";
import { ErrorNotice } from "./Feedback";

export const BUILD_LABELS = {
  official_release: "官方发行版",
  source_build: "源码构建",
  custom_build: "非官方修改版",
};

export function TelemetrySettings() {
  const queryClient = useQueryClient();
  const { data, error, isLoading } = useQuery({
    queryKey: ["telemetry-settings"], queryFn: api.getTelemetrySettings, retry: false,
  });
  const [notice, setNotice] = useState("");
  const save = useMutation({
    mutationFn: api.updateTelemetrySettings,
    onSuccess: (result, payload) => {
      queryClient.setQueryData(["telemetry-settings"], result);
      setNotice(payload.reset_install_id ? "匿名 ID 已重置，后续统计不再沿用旧 ID。" : "统计偏好已保存。");
    },
  });
  const check = useMutation({
    mutationFn: () => api.checkUpdates(true),
    onSuccess: (result) => {
      queryClient.setQueryData(["updates"], result);
      setNotice(result.status === "unavailable" ? "暂时无法检测版本，请稍后再试。"
        : result.status === "disabled" ? "当前配置已关闭版本检测。"
        : result.has_update ? "发现新版本。" : result.status === "no_release" ? "暂无公开发行版本。" : "当前已是最新版本。");
    },
  });
  return (
    <section className="settings-section settings-card telemetry-settings">
      <div className="settings-section-head">
        <h3>版本检测、构建与匿名统计</h3>
      </div>
      <ErrorNotice error={error || save.error || check.error} />
      <div className="settings-row">
        <span>
          <strong>当前构建</strong>
          <small>{data?.build_info.build_type === "official_release" ? "官方签名与核心文件校验通过"
            : data?.build_info.build_type === "custom_build" ? "构建清单、签名或核心文件未通过校验"
            : "未附官方签名清单；本地开发与社区源码构建属于此状态"}</small>
        </span>
        <span className="build-status-label">{data ? BUILD_LABELS[data.build_info.build_type] : isLoading ? "检测中…" : "—"}</span>
      </div>
      <div className="settings-row">
        <span><strong>版本检测</strong><small>优先使用官方版本代理，不可达时自动查询 GitHub。</small></span>
        <button className="btn" onClick={() => { setNotice(""); check.mutate(); }} disabled={check.isPending}>
          <RefreshCw size={14} />{check.isPending ? "检测中…" : "立即检查更新"}
        </button>
      </div>
      {data?.telemetry_supported ? (
        <>
          <div className="settings-row">
            <span><strong id="telemetry-label">匿名使用与环境统计</strong>
              <small>随机安装 ID、版本与脱敏功能事件；硬件环境统计可单独关闭。</small></span>
            <Switch aria-labelledby="telemetry-label" checked={data.telemetry_enabled} disabled={save.isPending}
              onCheckedChange={(checked) => save.mutate({ telemetry_enabled: checked })} />
          </div>
          <div className="settings-row">
            <span><strong id="hardware-telemetry-label">硬件环境统计</strong>
              <small id="hardware-telemetry-description">仅上报系统版本、CPU/GPU 系列、内存容量与磁盘类型（SSD/HDD）用于性能优化，绝不收集主机名、MAC 或硬件序列号。</small>
              {!data.telemetry_enabled && <small>启用匿名使用与环境统计后可设置。</small>}</span>
            <Switch aria-labelledby="hardware-telemetry-label" aria-describedby="hardware-telemetry-description"
              checked={data.hardware_telemetry_enabled} disabled={save.isPending || !data.telemetry_enabled}
              onCheckedChange={(checked) => save.mutate({ hardware_telemetry_enabled: checked })} />
          </div>
          <div className="settings-row">
            <span><strong id="integrity-reporting-label">构建完整性状态上报</strong>
              <small>随匿名统计发送构建类别、构建 ID 和校验状态；关闭匿名统计时也不发送。</small></span>
            <Switch aria-labelledby="integrity-reporting-label" checked={data.integrity_reporting_enabled}
              disabled={save.isPending || !data.telemetry_enabled}
              onCheckedChange={(checked) => save.mutate({ integrity_reporting_enabled: checked })} />
          </div>
          <div className="settings-row">
            <span><strong>匿名安装 ID</strong>
              <small className="anonymous-id">{data.anonymous_install_id || "—"}</small></span>
            <button className="btn" disabled={save.isPending} onClick={() => save.mutate({ reset_install_id: true })}>
              <RotateCcw size={14} />重置匿名 ID
            </button>
          </div>
          <p className="telemetry-privacy">
            不采集业务数据、产品名称或型号、检索词、文件路径、原文、API 密钥、主机名或硬件序列号。
            不保存或关联原始 IP；网络服务商仍会处理连接来源 IP。关闭统计后仅进行不带匿名参数的版本查询。
          </p>
        </>
      ) : data && <p className="telemetry-privacy">自托管模式不创建匿名身份，不发送环境参数或使用事件。</p>}
      {notice && <p className="telemetry-notice" role="status">{notice}</p>}
    </section>
  );
}
