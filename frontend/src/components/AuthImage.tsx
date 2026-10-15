import Box from "@mui/material/Box";
import Skeleton from "@mui/material/Skeleton";
import { type SxProps, type Theme } from "@mui/material/styles";
import { useEffect, useState } from "react";

import { fetchPhotoObjectUrl } from "../api";

// Small in-memory cache so switching between the editor and the preview, or
// re-rendering a photo grid, doesn't refetch bytes we already have.
const cache = new Map<string, string>();
const inFlight = new Map<string, Promise<string>>();

function load(photoId: string): Promise<string> {
  let pending = inFlight.get(photoId);
  if (!pending) {
    pending = fetchPhotoObjectUrl(photoId).then((objectUrl) => {
      cache.set(photoId, objectUrl);
      return objectUrl;
    });
    pending.catch(() => inFlight.delete(photoId));
    inFlight.set(photoId, pending);
  }
  return pending;
}

/** Fetch photos ahead of time, so paging through a card's album doesn't
 *  flash a placeholder on every photo after the first. */
export function preloadPhotos(photoIds: string[]): void {
  for (const photoId of photoIds) {
    if (!cache.has(photoId)) load(photoId).catch(() => {});
  }
}

interface Props {
  photoId: string;
  alt?: string;
  sx?: SxProps<Theme>;
}

export default function AuthImage({ photoId, alt = "", sx }: Props) {
  const [url, setUrl] = useState<string | null>(cache.get(photoId) ?? null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (cache.has(photoId)) {
      setUrl(cache.get(photoId)!);
      return;
    }
    let cancelled = false;
    load(photoId)
      .then((objectUrl) => {
        if (!cancelled) setUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [photoId]);

  if (failed) {
    return (
      <Box
        sx={{
          bgcolor: "grey.200",
          color: "text.secondary",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: 14,
          ...sx,
        }}
      >
        image unavailable
      </Box>
    );
  }

  if (!url) {
    return <Skeleton variant="rectangular" sx={sx} />;
  }

  return (
    <Box
      component="img"
      src={url}
      alt={alt}
      sx={{ objectFit: "cover", display: "block", ...sx }}
    />
  );
}
