import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";

import { useAuth } from "./AuthContext";
import { type AboutYouWhere, setAboutYouNeededHandler, type User } from "./api";
import AboutYouDialog from "./components/AboutYouDialog";

// Gender and birth date are asked after signup, the first time something
// needs them: voting, feedback, a new profile (docs/design/lighter-signup.md).

export function hasDetails(user: User | null): boolean {
  return user !== null && user.gender !== null && user.birth_date !== null;
}

interface AboutYouContextValue {
  /** Resolves true once the user has both, asking first if needed; false if
   *  they closed the dialog without saving. */
  askAboutYou: (where: AboutYouWhere) => Promise<boolean>;
}

const AboutYouContext = createContext<AboutYouContextValue | null>(null);

export function AboutYouProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [where, setWhere] = useState<AboutYouWhere | null>(null);
  // The promise the open dialog will settle.
  const pending = useRef<((saved: boolean) => void) | null>(null);

  const settle = (saved: boolean) => {
    pending.current?.(saved);
    pending.current = null;
    setWhere(null);
  };

  const askAboutYou = useCallback(
    (asked: AboutYouWhere) => {
      if (hasDetails(user)) return Promise.resolve(true);
      // Asked again while open (say, a 409 behind a page's own ask): one
      // dialog, and the earlier caller hears no.
      pending.current?.(false);
      setWhere(asked);
      return new Promise<boolean>((resolve) => {
        pending.current = resolve;
      });
    },
    [user],
  );

  // A request the page didn't think to ask before: the server said they're
  // needed (api.ts). The request has already failed, so this only asks.
  useEffect(() => {
    setAboutYouNeededHandler(() => {
      void askAboutYou("api");
    });
    return () => setAboutYouNeededHandler(null);
  }, [askAboutYou]);

  return (
    <AboutYouContext.Provider value={{ askAboutYou }}>
      {children}
      {user && (
        <AboutYouDialog
          open={where !== null}
          where={where ?? "api"}
          onSaved={() => settle(true)}
          onCancel={() => settle(false)}
        />
      )}
    </AboutYouContext.Provider>
  );
}

export function useAboutYou(): AboutYouContextValue {
  const value = useContext(AboutYouContext);
  if (!value) throw new Error("useAboutYou must be used inside AboutYouProvider");
  return value;
}

/** For a page that needs the details before it loads anything (voting,
 *  giving feedback): asks on arrival, and until they're in, shows a short
 *  note with a button to ask again instead of the page. */
export function AboutYouGate(props: { where: AboutYouWhere; doing: string; children: ReactNode }) {
  const { user } = useAuth();
  const { askAboutYou } = useAboutYou();
  const ready = hasDetails(user);
  const asked = useRef(false);

  useEffect(() => {
    if (ready || asked.current) return;
    asked.current = true;
    void askAboutYou(props.where);
  }, [ready, askAboutYou, props.where]);

  if (ready) return <>{props.children}</>;
  return (
    <Paper variant="outlined" sx={{ p: 3, maxWidth: 560, mx: "auto", textAlign: "center" }}>
      <Typography variant="h6" gutterBottom>
        One quick thing first
      </Typography>
      <Typography color="text.secondary" sx={{ mb: 2 }}>
        Before you {props.doing}, tell us your gender and birth date. It takes a few seconds.
      </Typography>
      <Button variant="contained" data-track={`about_you_gate_${props.where}`} onClick={() => askAboutYou(props.where)}>
        Tell us about you
      </Button>
    </Paper>
  );
}
