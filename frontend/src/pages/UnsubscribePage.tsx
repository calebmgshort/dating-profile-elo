import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink, useSearchParams } from "react-router-dom";

import { ApiError, unsubscribe } from "../api";

/** /unsubscribe?token=…: the link at the foot of every email to a user.
 *  Turns feedback emails off without logging in. */
export default function UnsubscribePage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [state, setState] = useState<"working" | "done" | string>("working");

  useEffect(() => {
    unsubscribe(token)
      .then(() => setState("done"))
      .catch((err) => setState(err instanceof ApiError ? err.message : "Something went wrong"));
  }, [token]);

  if (state === "working") {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }
  if (state !== "done") return <Alert severity="error">{state}</Alert>;
  return (
    <Box sx={{ maxWidth: 560, mx: "auto", py: 4 }}>
      <Typography variant="h5" gutterBottom>
        You won't get feedback emails any more
      </Typography>
      <Typography color="text.secondary">
        New feedback and replies still show up on the site. You can turn the emails back on from your{" "}
        <Link component={RouterLink} to="/account">
          Account page
        </Link>
        .
      </Typography>
    </Box>
  );
}
