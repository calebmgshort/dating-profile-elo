import Button, { type ButtonProps } from "@mui/material/Button";
import { useRef, useState } from "react";

import { ApiError, type LibraryPhoto, uploadPhoto } from "../api";

interface Props extends Omit<ButtonProps, "onClick" | "onError"> {
  onUploaded: (photo: LibraryPhoto) => void;
  onError: (message: string) => void;
}

/** A button that uploads one or more picked files into the photo library,
 *  reporting each photo as it lands. */
export default function PhotoUploadButton({ onUploaded, onError, children, disabled, ...buttonProps }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);

  const handleFiles = async (files: FileList | null) => {
    if (!files) return;
    setUploading(true);
    try {
      for (const file of Array.from(files)) {
        onUploaded(await uploadPhoto(file));
      }
    } catch (err) {
      onError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  return (
    <>
      <Button {...buttonProps} disabled={disabled || uploading} onClick={() => inputRef.current?.click()}>
        {uploading ? "Uploading…" : children}
      </Button>
      <input
        ref={inputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        hidden
        onChange={(e) => handleFiles(e.target.files)}
      />
    </>
  );
}
