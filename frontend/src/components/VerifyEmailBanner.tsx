import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import { useEffect, useState } from "react";

import { ApiError, resendVerificationEmail } from "../api";
import { useAuth } from "../AuthContext";

/** Shown on every page to a logged-in user who hasn't confirmed their email
 *  address yet, with a way to send the link again. */
export default function VerifyEmailBanner() {
  const { user, refreshUser } = useAuth();
  const [status, setStatus] = useState<{ severity: "success" | "error"; text: string } | null>(null);
  const [sending, setSending] = useState(false);
  const unverified = user !== null && !user.email_verified;

  // The link usually opens in a new tab; when they come back to this one,
  // check whether it worked so the banner goes away.
  useEffect(() => {
    if (!unverified) return;
    const onFocus = () => void refreshUser().catch(() => {});
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [unverified, refreshUser]);

  if (!unverified) return null;

  const resend = async () => {
    setSending(true);
    try {
      await resendVerificationEmail();
      setStatus({ severity: "success", text: `Sent. Check ${user.email}, and your spam folder.` });
    } catch (err) {
      setStatus({ severity: "error", text: err instanceof ApiError ? err.message : "Something went wrong" });
    } finally {
      setSending(false);
    }
  };

  return (
    <Alert
      severity={status?.severity === "error" ? "error" : "info"}
      sx={{ mb: 3 }}
      action={
        <Button color="inherit" size="small" onClick={resend} disabled={sending}>
          Send again
        </Button>
      }
    >
      {status?.text ?? (
        <>
          Confirm your email address: open the link we sent to <strong>{user.email}</strong>. Until then you can prepare
          profiles, but not vote, submit them or give feedback.
        </>
      )}
    </Alert>
  );
}
