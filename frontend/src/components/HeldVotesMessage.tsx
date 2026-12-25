import Alert from "@mui/material/Alert";
import Snackbar from "@mui/material/Snackbar";
import { useEffect, useState } from "react";

import { heldVotesMessage, onHeldVotesCounted } from "../heldVotes";

/** "Your 12 votes now count, and you've earned 12 karma." Shown once, when a
 *  response says held votes were just counted (heldVotes.ts). */
export default function HeldVotesMessage() {
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => onHeldVotesCounted((counts) => setMessage(heldVotesMessage(counts))), []);

  return (
    <Snackbar
      open={message !== null}
      autoHideDuration={8000}
      onClose={(_, reason) => reason !== "clickaway" && setMessage(null)}
      anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
    >
      <Alert severity="success" variant="filled" onClose={() => setMessage(null)} sx={{ width: "100%" }}>
        {message}
      </Alert>
    </Snackbar>
  );
}
