import CloudUploadIcon from "@mui/icons-material/CloudUpload";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardMedia from "@mui/material/CardMedia";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import Radio from "@mui/material/Radio";
import RadioGroup from "@mui/material/RadioGroup";
import Snackbar from "@mui/material/Snackbar";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { type ChangeEvent, useRef, useState } from "react";

import { ApiError, uploadPhoto } from "../api";

type Visibility = "public" | "private";

const DEFAULT_VISIBILITY_KEY = "defaultPhotoVisibility";

function loadDefaultVisibility(): Visibility {
  return localStorage.getItem(DEFAULT_VISIBILITY_KEY) === "private" ? "private" : "public";
}

export default function UploadForm({ onUploaded }: { onUploaded: () => void }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [visibility, setVisibility] = useState<Visibility>(loadDefaultVisibility);
  const [rememberDefault, setRememberDefault] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<{ text: string; severity: "success" | "error" } | null>(
    null,
  );

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0] ?? null;
    setSelectedFile(file);
    setPreviewUrl(file ? URL.createObjectURL(file) : null);
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    try {
      await uploadPhoto(selectedFile, visibility === "public");
      if (rememberDefault) {
        localStorage.setItem(DEFAULT_VISIBILITY_KEY, visibility);
      }
      setMessage({ text: `Uploaded "${selectedFile.name}"`, severity: "success" });
      setSelectedFile(null);
      setPreviewUrl(null);
      if (inputRef.current) inputRef.current.value = "";
      onUploaded();
    } catch (error) {
      const text = error instanceof ApiError ? error.message : "Upload failed";
      setMessage({ text, severity: "error" });
    } finally {
      setUploading(false);
    }
  };

  return (
    <Stack spacing={2}>
      <Typography variant="h6">Upload a photo</Typography>

      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif"
          hidden
          onChange={handleFileChange}
        />
        <Button
          variant="outlined"
          startIcon={<CloudUploadIcon />}
          onClick={() => inputRef.current?.click()}
        >
          Choose photo
        </Button>

        {previewUrl && (
          <Card sx={{ maxWidth: 80 }}>
            <CardMedia component="img" image={previewUrl} alt="Preview" sx={{ maxHeight: 80 }} />
          </Card>
        )}

        <Box>
          <Button variant="contained" disabled={!selectedFile || uploading} onClick={handleUpload}>
            {uploading ? "Uploading..." : "Upload"}
          </Button>
        </Box>
      </Stack>

      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
        <RadioGroup
          row
          value={visibility}
          onChange={(e) => setVisibility(e.target.value as Visibility)}
        >
          <FormControlLabel value="public" control={<Radio />} label="Public" />
          <FormControlLabel value="private" control={<Radio />} label="Private" />
        </RadioGroup>

        <FormControlLabel
          control={
            <Checkbox
              checked={rememberDefault}
              onChange={(e) => setRememberDefault(e.target.checked)}
            />
          }
          label="Set this as my default option"
        />
      </Stack>

      <Snackbar
        open={message !== null}
        autoHideDuration={4000}
        onClose={() => setMessage(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        {message ? (
          <Alert severity={message.severity} onClose={() => setMessage(null)}>
            {message.text}
          </Alert>
        ) : undefined}
      </Snackbar>
    </Stack>
  );
}
