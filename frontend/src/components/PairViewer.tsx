import CloseIcon from "@mui/icons-material/Close";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import ButtonBase from "@mui/material/ButtonBase";
import Dialog from "@mui/material/Dialog";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import type { ReactNode } from "react";

import type { ProfileCardData } from "../api";
import { LETTERS, SIDE_COLORS } from "../pairLabels";
import ProfileCard from "./ProfileCard";

const SIDES = [0, 1] as const;

/** The whole of one of the pair, filling a phone's screen, with a switch to
 *  the other. Both stay mounted in one scroller, so switching keeps your
 *  place on the page and in each album. */
export default function PairViewer({
  profiles,
  shown,
  disabled,
  reportable,
  onShow,
  onClose,
  onVote,
  onReported,
  footer,
}: {
  profiles: readonly [ProfileCardData, ProfileCardData];
  /** The one showing, or null when closed. */
  shown: 0 | 1 | null;
  disabled: boolean;
  reportable: boolean;
  onShow: (index: 0 | 1) => void;
  onClose: () => void;
  onVote: (index: 0 | 1) => void;
  onReported: () => void;
  /** Under each profile. */
  footer: (index: 0 | 1) => ReactNode;
}) {
  if (shown === null) return null;
  const side = shown === 0 ? "first" : "second";

  return (
    <Dialog fullScreen open onClose={onClose} aria-label={`Profile ${LETTERS[shown]}`} PaperProps={{ sx: { borderRadius: 0 } }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ px: 1.5, py: 0.75, flexShrink: 0 }}>
        <Stack direction="row" sx={{ p: 0.5, borderRadius: 999, bgcolor: "action.selected" }}>
          {SIDES.map((index) => (
            <ButtonBase
              key={index}
              aria-pressed={index === shown}
              data-track="compare_flip"
              data-track-side={index === 0 ? "first" : "second"}
              onClick={() => onShow(index)}
              sx={{
                height: 44,
                px: 2,
                borderRadius: 999,
                typography: "button",
                bgcolor: index === shown ? `${SIDE_COLORS[index]}.main` : "transparent",
                color: index === shown ? "common.white" : "text.primary",
              }}
            >
              Profile {LETTERS[index]}
            </ButtonBase>
          ))}
        </Stack>
        <IconButton aria-label="Close and see both" data-track="compare_close" onClick={onClose} sx={{ width: 48, height: 48, bgcolor: "action.selected", color: "text.primary" }}>
          <CloseIcon />
        </IconButton>
      </Stack>
      <Box sx={{ flex: 1, minHeight: 0, overflowY: "auto" }}>
        {SIDES.map((index) => (
          <Box key={profiles[index].id} sx={{ display: index === shown ? "block" : "none" }}>
            <ProfileCard profile={profiles[index]} fill reportable={reportable} onReported={onReported} />
            <Box sx={{ px: 2, pb: 3 }}>{footer(index)}</Box>
          </Box>
        ))}
      </Box>
      <Box sx={{ px: 1.5, pt: 1.5, pb: "max(12px, env(safe-area-inset-bottom))", borderTop: 1, borderColor: "divider", flexShrink: 0 }}>
        <Button
          variant="contained"
          color={SIDE_COLORS[shown]}
          fullWidth
          disabled={disabled}
          data-track="vote_pick"
          data-track-side={side}
          data-track-via="viewer"
          onClick={() => onVote(shown)}
          sx={{ height: 52, fontSize: "1.05rem" }}
        >
          Vote for {LETTERS[shown]}
        </Button>
      </Box>
    </Dialog>
  );
}
