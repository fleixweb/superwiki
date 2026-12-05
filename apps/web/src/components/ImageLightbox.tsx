import type { ImageAssetRef } from "../api/client";
import { AuthImage } from "./AuthImage";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "./ui/dialog";

export function ImageLightbox({
  image,
  onClose,
}: {
  image: ImageAssetRef | null;
  onClose: () => void;
}) {
  return (
    <Dialog open={!!image} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="image-lightbox">
        <DialogTitle className="dialog-title">
          {image?.caption || image?.filename || "图片预览"}
        </DialogTitle>
        <DialogDescription className="dialog-description">
          {image?.role === "catalog_card"
            ? "原始资料图 · 仅内部可见"
            : "产品图片"}
        </DialogDescription>
        {image && (
          <AuthImage src={image.url} alt={image.caption || "产品图片"} />
        )}
      </DialogContent>
    </Dialog>
  );
}
