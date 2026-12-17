import Button, { type ButtonProps } from "@mui/material/Button";
import { useRef, useState } from "react";

import { ApiError, type LibraryPhoto, type PhotoCrop, uploadPhoto } from "../api";
import PhotoCropDialog from "./PhotoCropDialog";

interface Props extends Omit<ButtonProps, "onClick" | "onError"> {
  onUploaded: (photo: LibraryPhoto) => void;
  onError: (message: string) => void;
}

/** A button that uploads one or more picked files into the photo library.
 *  Each file is cropped first, one at a time, and reported as it lands. */
export default function PhotoUploadButton({ onUploaded, onError, children, disabled, ...buttonProps }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [queue, setQueue] = useState<File[]>([]);
  const [total, setTotal] = useState(0);
  // Uploads in flight: the next photo can be cropped while one uploads.
  const [uploading, setUploading] = useState(0);

  const handleFiles = (files: FileList | null) => {
    const picked = files ? Array.from(files) : [];
    setQueue(picked);
    setTotal(picked.length);
    if (inputRef.current) inputRef.current.value = "";
  };

  const next = () => setQueue((files) => files.slice(1));

  const upload = async (crop: PhotoCrop) => {
    const file = queue[0];
    next();
    setUploading((n) => n + 1);
    try {
      onUploaded(await uploadPhoto(file, crop));
    } catch (err) {
      onError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading((n) => n - 1);
    }
  };

  const current = queue[0] ?? null;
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
      <PhotoCropDialog file={current} progress={progress} onConfirm={upload} onSkip={next} />
    </>
  );
}
