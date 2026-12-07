import { type ReactNode, createContext, useCallback, useContext, useEffect, useState } from "react";

import { useAuth } from "./AuthContext";
import { type NotificationsState, getNotifications } from "./api";

// How often to check for new notifications while the site is open.
const POLL_MS = 60_000;

interface NotificationsContextValue {
  state: NotificationsState | null;
  // Check now, e.g. after marking some read.
  refresh: () => void;
}

const NotificationsContext = createContext<NotificationsContextValue>({ state: null, refresh: () => {} });

/** The logged-in user's notifications, for the bell and the Feedback badge:
 *  checked on load, every minute, and whenever the tab comes back into view. */
export function NotificationsProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [state, setState] = useState<NotificationsState | null>(null);

  const refresh = useCallback(() => {
    if (!user) {
      setState(null);
      return;
    }
    getNotifications()
      .then(setState)
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    refresh();
    if (!user) return;
    const timer = window.setInterval(refresh, POLL_MS);
    const onVisible = () => document.visibilityState === "visible" && refresh();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [user, refresh]);

  return <NotificationsContext.Provider value={{ state, refresh }}>{children}</NotificationsContext.Provider>;
}

export function useNotifications(): NotificationsContextValue {
  return useContext(NotificationsContext);
}
