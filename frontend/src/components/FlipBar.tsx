import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import GlobalStyles from "@mui/material/GlobalStyles";
import Paper from "@mui/material/Paper";

import { type ProfileCardData } from "../api";
import { flipLabel } from "../flip";
import AuthImage from "./AuthImage";

const HEIGHT = "calc(80px + env(safe-area-inset-bottom, 0px))";

// Leaves room under the page for the bar, and lifts the analytics banner
// above it.
const room = <GlobalStyles styles={{ ":root": { "--bottom-bar-height": HEIGHT }, body: { paddingBottom: HEIGHT } }} />;

/** The voting page's buttons on a phone, where only one of the two profiles
 *  shows at a time: flip to the other, or pick the one showing. */
export default function FlipBar({
  shown,
  other,
  side,
  seenBoth,
  submitting,
  onFlip,
  onPick,
}: {
  shown: ProfileCardData;
  other: ProfileCardData;
  /** Which of the pair is showing. */
  side: "first" | "second";
  /** Picking waits until both profiles have been seen. */
  seenBoth: boolean;
  submitting: boolean;
  onFlip: () => void;
  onPick: () => void;
}) {
  const cover = other.photos[0];
  const button = { flex: "1 1 0", minWidth: 0, height: 56, px: 1, lineHeight: 1.2, textTransform: "none" } as const;

  return (
    <>
      {room}
      <Paper
        square
        elevation={8}
        role="region"
        aria-label="Vote"
        sx={{
          position: "fixed",
          left: 0,
          right: 0,
          bottom: 0,
          height: HEIGHT,
          zIndex: "appBar",
          display: "flex",
          alignItems: "flex-start",
          gap: 1,
          p: 1.5,
        }}
      >
        <Button
          variant={seenBoth ? "outlined" : "contained"}
          disabled={submitting}
          data-track="compare_flip"
          onClick={onFlip}
          sx={{ ...button, justifyContent: "flex-start", gap: 1 }}
        >
          {cover && (
            <AuthImage photoId={cover.photo_id} sx={{ width: 33, height: 44, flexShrink: 0, borderRadius: 0.5 }} />
          )}
          <Box component="span" sx={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {flipLabel(shown, other)}
          </Box>
        </Button>
        <Button
          variant="contained"
          disabled={submitting || !seenBoth}
          data-track="vote_pick"
          data-track-side={side}
          onClick={onPick}
          sx={button}
        >
          {seenBoth ? "Pick this profile" : "See both to vote"}
        </Button>
      </Paper>
    </>
  );
}
