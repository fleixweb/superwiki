import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ImagePlus, Plus, X } from "lucide-react";
import { api, type ImageAssetRef } from "../api/client";
import { AuthImage } from "../components/AuthImage";

export function ProductsPage() {
  const queryClient = useQueryClient();
  const { data: products = [], isLoading, error } = useQuery({
    queryKey: ["products"],
    queryFn: api.listProducts,
  });

  const [displayName, setDisplayName] = useState("");
  const [modelCode, setModelCode] = useState("");
  const [material, setMaterial] = useState("");
  const [weight, setWeight] = useState("");
  const [weightUnit, setWeightUnit] = useState("kg");
  const [previewImg, setPreviewImg] = useState<ImageAssetRef | null>(null);

  const createMutation = useMutation({
    mutationFn: api.createProduct,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["products"] });
      setDisplayName("");
      setModelCode("");
      setMaterial("");
      setWeight("");
    },
  });

  const publishMutation = useMutation({
    mutationFn: ({ pid, vid }: { pid: string; vid: string }) => api.publishVersion(pid, vid),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["products"] }),
  });

  const uploadImgMutation = useMutation({
    mutationFn: ({ pid, file }: { pid: string; file: File }) => api.uploadProductImage(pid, file),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["products"] }),
  });

  const handleCreate = () => {
    const fields: Array<Record<string, unknown>> = [];
    if (material.trim()) fields.push({ field_key: "material", value: material.trim() });
    if (weight.trim()) {
      fields.push({ field_key: "weight", value: Number(weight), unit: weightUnit });
    }
    createMutation.mutate({
      display_name: displayName.trim(),
      model_code: modelCode.trim() || null,
      fields,
    });
  };

  return (
    <div>
      <div className="card">
        <h3 className="card-title" style={{ marginBottom: 12 }}>
          快速新建产品草稿
        </h3>
        <div className="row-flex" style={{ marginBottom: 10 }}>
          <input
            className="input"
            placeholder="产品名称（必填）"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
          <input
            className="input"
            placeholder="型号（如 SW-3000X）"
            value={modelCode}
            onChange={(e) => setModelCode(e.target.value)}
          />
          <input
            className="input"
            placeholder="材质（如 304不锈钢）"
            value={material}
            onChange={(e) => setMaterial(e.target.value)}
          />
          <input
            className="input"
            style={{ width: 110 }}
            type="number"
            placeholder="重量"
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
          />
          <select className="select" value={weightUnit} onChange={(e) => setWeightUnit(e.target.value)}>
            <option value="kg">kg</option>
            <option value="g">g</option>
            <option value="lb">lb</option>
          </select>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!displayName.trim() || createMutation.isPending}
            onClick={handleCreate}
          >
            <Plus size={14} /> 创建草稿
          </button>
        </div>
        {createMutation.isError && (
          <div className="badge-red" style={{ padding: 8 }}>
            {(createMutation.error as Error).message}
          </div>
        )}
      </div>

      <div className="card">
        <h3 className="card-title" style={{ marginBottom: 12 }}>
          产品知识库（草稿与已发布版本严格隔离）
        </h3>
        {isLoading && <div className="muted">加载中...</div>}
        {error && <div className="badge-red">{(error as Error).message}</div>}
        {uploadImgMutation.isError && (
          <div className="badge-red" style={{ padding: 8, marginBottom: 10 }}>
            上传图片失败：{(uploadImgMutation.error as Error).message}
          </div>
        )}
        <table className="table">
          <thead>
            <tr>
              <th style={{ width: 140 }}>产品图片</th>
              <th>产品名称</th>
              <th>型号</th>
              <th>最新版本</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {products.map((p) => {
              const imgs = p.images || [];
              return (
                <tr key={p.product_id}>
                  <td>
                    <div className="row-flex" style={{ gap: 6 }}>
                      {imgs.slice(0, 2).map((img) => (
                        <AuthImage
                          key={img.asset_id}
                          src={img.url}
                          alt={img.caption || p.display_name}
                          title={`${img.role || "product_photo"}（点击查看大图）`}
                          onClick={() => setPreviewImg(img)}
                          style={{
                            width: 52,
                            height: 52,
                            objectFit: "contain",
                            background: "#fff",
                            border: "1px solid var(--border)",
                            borderRadius: 6,
                            cursor: "pointer",
                          }}
                        />
                      ))}
                      {imgs.length > 2 && <span className="badge">+{imgs.length - 2}</span>}
                      {imgs.length === 0 && <span className="muted">暂无图片</span>}
                    </div>
                  </td>
                  <td>
                    <strong>{p.display_name}</strong>
                    <div className="muted">{p.product_id}</div>
                  </td>
                  <td>{p.model_code || "-"}</td>
                  <td>v{p.latest_version_number}</td>
                  <td>
                    <span
                      className={`badge ${
                        p.latest_status === "published" ? "badge-green" : "badge-amber"
                      }`}
                    >
                      {p.latest_status || "unknown"}
                    </span>
                  </td>
                  <td>
                    <div className="row-flex">
                      {p.latest_status === "draft" && p.latest_version_id && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={publishMutation.isPending}
                          onClick={() =>
                            publishMutation.mutate({ pid: p.product_id, vid: p.latest_version_id! })
                          }
                        >
                          <CheckCircle2 size={14} /> 确认发布正式版本
                        </button>
                      )}
                      <label className="btn" style={{ cursor: "pointer" }}>
                        <ImagePlus size={14} /> 传图
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp,image/gif"
                          style={{ display: "none" }}
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) uploadImgMutation.mutate({ pid: p.product_id, file: f });
                            e.currentTarget.value = "";
                          }}
                        />
                      </label>
                    </div>
                  </td>
                </tr>
              );
            })}
            {!isLoading && products.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  暂无产品，请新建草稿或从资料导入审核生成。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {previewImg && (
        <div
          onClick={() => setPreviewImg(null)}
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(15, 23, 42, 0.72)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: 24,
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              background: "#fff",
              borderRadius: 12,
              padding: 16,
              maxWidth: "85vw",
              maxHeight: "88vh",
              display: "flex",
              flexDirection: "column",
              gap: 10,
            }}
          >
            <div className="row-flex" style={{ justifyContent: "space-between" }}>
              <div>
                <strong>{previewImg.caption || previewImg.filename || previewImg.asset_id}</strong>{" "}
                {previewImg.role && <span className="badge badge-blue">{previewImg.role}</span>}
              </div>
              <button type="button" className="btn" onClick={() => setPreviewImg(null)}>
                <X size={14} /> 关闭
              </button>
            </div>
            <AuthImage
              src={previewImg.url}
              alt={previewImg.caption || "preview"}
              style={{ maxWidth: "80vw", maxHeight: "75vh", objectFit: "contain", borderRadius: 6 }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
