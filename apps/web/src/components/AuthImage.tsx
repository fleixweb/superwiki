import { useEffect, useState, type ImgHTMLAttributes } from "react";
import { fetchAssetBlob, getApiConfig } from "../api/client";

type AuthImageProps = Omit<ImgHTMLAttributes<HTMLImageElement>, "src"> & { src: string };

export function AuthImage({ src, ...props }: AuthImageProps) {
  const [objectUrl, setObjectUrl] = useState<string>();
  const { baseUrl, token } = getApiConfig();

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    let allocatedUrl: string | undefined;
    setObjectUrl(undefined);

    if (src) {
      void fetchAssetBlob(src, controller.signal)
        .then((blob) => {
          if (active) {
            allocatedUrl = URL.createObjectURL(blob);
            setObjectUrl(allocatedUrl);
          }
        })
        .catch(() => {
          if (active) setObjectUrl(undefined);
        });
    }

    return () => {
      active = false;
      controller.abort();
      if (allocatedUrl) URL.revokeObjectURL(allocatedUrl);
    };
  }, [src, baseUrl, token]);

  return <img {...props} src={objectUrl} />;
}
