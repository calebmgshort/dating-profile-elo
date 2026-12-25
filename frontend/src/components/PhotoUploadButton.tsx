import Button, { type ButtonProps } from "@mui/material/Button";
import { useEffect, useRef, useState } from "react";

import { ApiError, type LibraryPhoto, type PhotoCrop, uploadPhoto } from "../api";
import PhotoCropDialog from "./PhotoCropDialog";

interface Props extends Omit<ButtonProps, "onClick" | "onError"> {
  /** Each photo, as it lands in the library. */
  onUploaded?: (photo: LibraryPhoto) => void;
  /** Once every picked file is uploaded or skipped: the photos that made it,
   *  in the order they were picked. */
  onAllUploaded?: (photos: LibraryPhoto[]) => void;
  onError: (message: string) => void;
  /** Keep only this many of the picked files. */
  maxFiles?: number;
}

interface Queued {
  file: File;
  // Its place among the picked files, so photos keep that order however
  // their uploads finish.
  index: number;
}

/** A button that uploads one or more picked files into the photo library.
 *  Each file is cropped first, one at a time, or the rest can go as they are. */
export default function PhotoUploadButton({
  onUploaded,
  onAllUploaded,
  onError,
  maxFiles,
  children,
  disabled,
  ...buttonProps
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [queue, setQueue] = useState<Queued[]>([]);
  const [total, setTotal] = useState(0);
  // Uploads in flight: the next photo can be cropped while one uploads.
  const [uploading, setUploading] = useState(0);
  // This batch: each picked file's photo once uploaded, and how many files
  // are still to be uploaded or skipped.
  const batch = useRef<{ photos: (LibraryPhoto | null)[]; open: number }>({ photos: [], open: 0 });
  // The latest callback: the batch can finish several renders after it began.
  const onAllUploadedRef = useRef(onAllUploaded);
  useEffect(() => {
    onAllUploadedRef.current = onAllUploaded;
  });

  const settle = () => {
    batch.current.open -= 1;
    if (batch.current.open === 0) {
      onAllUploadedRef.current?.(batch.current.photos.filter((p): p is LibraryPhoto => p !== null));
    }
  };

  const handleFiles = (files: FileList | null) => {
    let picked = files ? Array.from(files) : [];
    if (inputRef.current) inputRef.current.value = "";
    if (maxFiles !== undefined && picked.length > maxFiles) {
      onError(`Only the first ${maxFiles} were kept: a profile holds 6 photos.`);
      picked = picked.slice(0, maxFiles);
    }
    if (picked.length === 0) return;
    batch.current = { photos: picked.map(() => null), open: picked.length };
    setQueue(picked.map((file, index) => ({ file, index })));
    setTotal(picked.length);
  };

  const upload = async ({ file, index }: Queued, crop?: PhotoCrop) => {
    setUploading((n) => n + 1);
    try {
      const photo = await uploadPhoto(file, crop);
      batch.current.photos[index] = photo;
      onUploaded?.(photo);
    } catch (err) {
      onError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading((n) => n - 1);
      settle();
    }
  };

  const confirm = (crop: PhotoCrop) => {
    const [first, ...rest] = queue;
    setQueue(rest);
    upload(first, crop);
  };

  const skip = () => {
    setQueue((files) => files.slice(1));
    settle();
  };

  // This one as cropped, the rest uncropped: cards show photos centered in a
  // 3:4 frame, the same as the crop's starting position.
  const useRest = (crop: PhotoCrop) => {
    const [first, ...rest] = queue;
    setQueue([]);
    upload(first, crop);
    rest.forEach((queued) => upload(queued));
  };

  const current = queue[0]?.file ?? null;
  const progress = total > 1 && current ? `Photo ${total - queue.length + 1} of ${total}` : undefined;

  return (
    <>
      <Button {...buttonProps} disabled={disabled || uploading > 0 || queue.length > 0} onClick={() => inputRef.current?.click()}>
        {uploading > 0 ? "Uploading…" : children}
      </Button>
      <input
        ref={inputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        hidden
        onChange={(e) => handleFiles(e.target.files)}
      />
      <PhotoCropDialog
        file={current}
        progress={progress}
        onConfirm={confirm}
        onSkip={skip}
        onUseRest={queue.length > 1 ? useRest : undefined}
      />
    </>
  );
}
