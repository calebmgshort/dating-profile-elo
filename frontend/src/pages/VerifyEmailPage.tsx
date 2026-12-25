import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError, getAuthToken, verifyEmail } from "../api";
import { useAuth } from "../AuthContext";
import { announceHeldVotes } from "../heldVotes";

/** /verify-email?token=…: the link in the verification email. Works
 *  without logging in, and in a different browser from the one they signed
 *  up in. */
export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { refreshUser } = useAuth();
  const navigate = useNavigate();
  const [state, setState] = useState<"working" | "done" | string>("working");

  useEffect(() => {
    verifyEmail(token)
      .then(async (verified) => {
        announceHeldVotes(verified);
        // Logged in here (the user may not have loaded yet): re-read it so the
        // banner and checklist step clear, then go Home, which says it worked.
        if (getAuthToken()) {
          try {
            await refreshUser();
            navigate("/", { replace: true, state: { emailConfirmed: true } });
            return;
          } catch {
            // A stale login: fall through to the page below.
          }
        }
        setState("done");
      })
      .catch((err) => setState(err instanceof ApiError ? err.message : "Something went wrong"));
    // Only once per link; the user loading in doesn't make it a new one.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  if (state === "working") {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }
  if (state !== "done") return <Alert severity="error">{state}</Alert>;
  // Only reached when not logged in in this browser.
  return (
    <Box sx={{ maxWidth: 560, mx: "auto", py: 4 }}>
      <Typography variant="h5" gutterBottom>
        Your email address is confirmed
      </Typography>
      <Typography color="text.secondary" sx={{ mb: 3 }}>
        You can now vote, submit profiles for rating, give feedback and reply to it.
      </Typography>
      <Button variant="contained" component={RouterLink} to="/login">
        Log in
      </Button>
    </Box>
  );
}
