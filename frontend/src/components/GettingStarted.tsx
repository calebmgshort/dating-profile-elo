import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";
import { Link as RouterLink } from "react-router-dom";

import type { Profile, User } from "../api";

// Per browser: hiding the checklist is a convenience, not account state.
const hiddenKey = (userId: string) => `getting-started-hidden:${userId}`;

export function checklistHidden(userId: string): boolean {
  try {
    return localStorage.getItem(hiddenKey(userId)) === "1";
  } catch {
    return false;
  }
}

function hideChecklist(userId: string) {
  try {
    localStorage.setItem(hiddenKey(userId), "1");
  } catch {
    // Private window or blocked storage: it just comes back next visit.
  }
}

interface Step {
  title: string;
  description: ReactNode;
  done: boolean;
  action?: ReactNode;
}

/** The steps from a new account to a rated profile, worked out from what the
 *  user already has. Null once every step is done. */
export function gettingStartedSteps(props: {
  user: User;
  profiles: Profile[];
  // Has written feedback on someone's profile.
  givenFeedback: boolean;
  onNewProfile: () => void;
  // Opens "Tell us about you" (aboutYou.tsx).
  onAboutYou: () => void;
}): Step[] | null {
  const { user, profiles } = props;
  const drafts = profiles.filter((p) => p.status === "draft");
  const submitted = profiles.filter((p) => p.status !== "draft");

  const steps: Step[] = [
    {
      title: "Confirm your email",
      description: (
        <>
          Open the link we sent to <strong>{user.email}</strong>. You need it to submit a profile, and for your
          votes to count.
        </>
      ),
      done: user.email_verified,
    },
    {
      title: "Tell us about you",
      description: "Your gender and birth date, so we can show how different people vote. Nobody sees your birth date.",
      done: user.gender !== null && user.birth_date !== null,
      action: (
        <Button size="small" variant="outlined" data-track="checklist_about_you" onClick={props.onAboutYou}>
          Tell us about you
        </Button>
      ),
    },
    {
      title: "Build a profile",
      description: "Add your photos, a name and an age. A bio and the rest are optional.",
      done: profiles.length > 0,
      action: (
        <Button size="small" variant="outlined" data-track="checklist_new_profile" onClick={props.onNewProfile}>
          New profile
        </Button>
      ),
    },
    {
      title: "Submit it for rating and feedback",
      description:
        "Voters compare it head-to-head to rate it, and people write feedback on it. It's locked once " +
        "submitted, so everyone judges the same thing. To try a change, duplicate it.",
      done: submitted.length > 0,
      action: drafts[0] && (
        <Button
          size="small"
          variant="outlined"
          component={RouterLink}
          to={`/profiles/${drafts[0].id}`}
          data-track="checklist_submit"
        >
          Open draft
        </Button>
      ),
    },
    {
      title: "Vote or give feedback",
      description:
        "Each vote earns you karma, which you can add to your profile from its page to get it more votes. " +
        "Giving helpful feedback gets your own profiles feedback sooner.",
      done: user.votes_cast > 0 || props.givenFeedback,
      action: (
        <Stack direction="row" spacing={1}>
          <Button size="small" variant="outlined" component={RouterLink} to="/compare" data-track="checklist_vote">
            Vote
          </Button>
          <Button
            size="small"
            variant="outlined"
            component={RouterLink}
            to="/give-feedback"
            data-track="checklist_give_feedback"
          >
            Give feedback
          </Button>
        </Stack>
      ),
    },
  ];
  return steps.every((s) => s.done) ? null : steps;
}

export default function GettingStarted(props: {
  user: User;
  profiles: Profile[];
  givenFeedback: boolean;
  onNewProfile: () => void;
  onAboutYou: () => void;
  onHide: () => void;
}) {
  const steps = gettingStartedSteps(props);
  if (!steps) return null;

  const doneCount = steps.filter((s) => s.done).length;
  // The first step not done yet is the one to do now.
  const next = steps.findIndex((s) => !s.done);
  const isNew = props.profiles.length === 0;

  return (
    <Paper variant="outlined" sx={{ p: { xs: 2, sm: 3 }, mb: 4, maxWidth: isNew ? 640 : undefined, mx: "auto" }}>
      <Stack direction="row" alignItems="flex-start" spacing={2}>
        <Box sx={{ flex: 1 }}>
          <Typography variant={isNew ? "h4" : "h6"}>{isNew ? "Welcome to Profile Lab" : "Getting started"}</Typography>
          <Typography color="text.secondary" sx={{ mt: 0.5 }}>
            Find out which version of your dating profile works best. Real people rate it head-to-head against
            other profiles, and write feedback on it.
          </Typography>
        </Box>
        <Button size="small" color="inherit" data-track="checklist_hide" onClick={() => {
          hideChecklist(props.user.id);
          props.onHide();
        }}>
          Hide
        </Button>
      </Stack>

      <Stack direction="row" alignItems="center" spacing={1.5} sx={{ mt: 2, mb: 1 }}>
        <LinearProgress
          variant="determinate"
          value={(100 * doneCount) / steps.length}
          sx={{ flex: 1, height: 6, borderRadius: 3 }}
        />
        <Typography variant="body2" color="text.secondary">
          {doneCount} of {steps.length}
        </Typography>
      </Stack>

      <Box component="ol" sx={{ listStyle: "none", m: 0, p: 0 }}>
        {steps.map((step, index) => (
          <Stack
            component="li"
            key={step.title}
            direction="row"
            spacing={1.5}
            alignItems="flex-start"
            sx={{ py: 1.25, borderTop: index > 0 ? 1 : 0, borderColor: "divider" }}
          >
            {step.done ? (
              <CheckCircleIcon color="success" sx={{ mt: 0.25 }} />
            ) : (
              <RadioButtonUncheckedIcon color={index === next ? "primary" : "disabled"} sx={{ mt: 0.25 }} />
            )}
            {/* The button sits beside the text, or under it on a phone. */}
            <Stack
              direction={{ xs: "column", sm: "row" }}
              spacing={{ xs: 1, sm: 2 }}
              alignItems={{ xs: "flex-start", sm: "flex-start" }}
              sx={{ flex: 1, minWidth: 0 }}
            >
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Typography
                  fontWeight={index === next ? 600 : 400}
                  color={step.done ? "text.secondary" : "text.primary"}
                  sx={{ textDecoration: step.done ? "line-through" : "none" }}
                >
                  {step.title}
                </Typography>
                {!step.done && (
                  <Typography variant="body2" color="text.secondary">
                    {step.description}
                  </Typography>
                )}
              </Box>
              {!step.done && step.action && <Box sx={{ flexShrink: 0, mt: { sm: 0.25 } }}>{step.action}</Box>}
            </Stack>
          </Stack>
        ))}
      </Box>
    </Paper>
  );
}
