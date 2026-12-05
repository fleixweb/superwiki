import { useEffect, useState, type ImgHTMLAttributes } from "react";
import { fetchAssetBlob, getApiConfig } from "../api/client";

type AuthImageProps = Omit<ImgHTMLAttributes<HTMLImageElement>, "src"> & {
  src: string;
};

export function AuthImage({ src, ...props }: AuthImageProps) {
  const [objectUrl, setObjectUrl] = useState<string>();
  const [failed, setFailed] = useState(false);
  const { baseUrl, token } = getApiConfig();

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    let allocatedUrl: string | undefined;
    setObjectUrl(undefined);
    setFailed(false);

    if (src) {
      void fetchAssetBlob(src, controller.signal)
        .then((blob) => {
          if (active) {
            allocatedUrl = URL.createObjectURL(blob);
            setObjectUrl(allocatedUrl);
          }
        })
        .catch(() => {
          if (active && !controller.signal.aborted) setFailed(true);
        });
    }

    return () => {
      active = false;
      controller.abort();
      if (allocatedUrl) URL.revokeObjectURL(allocatedUrl);
    };
  }, [src, baseUrl, token]);

  if (failed)
    return (
      <span
        role="img"
        aria-label={`${props.alt || "图片"}：文件不可用`}
        className={`auth-image-unavailable ${props.className || ""}`}
        style={props.style}
      >
        图片文件不可用
      </span>
    );
  return (
    <img
      {...props}
      src={objectUrl}
      onError={(event) => {
        setFailed(true);
        props.onError?.(event);
      }}
    />
  );
}
