import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";

import {
  type User,
  getAuthToken,
  getCurrentUser,
  login as apiLogin,
  setAuthToken,
  signup as apiSignup,
} from "./api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (email: string, password: string) => Promise<void>;
  logout: () => void;
  // Re-reads the user (e.g. their karma, which other people's votes spend).
  refreshUser: () => Promise<void>;
  setKarma: (karma: number) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!getAuthToken()) {
      setLoading(false);
      return;
    }
    getCurrentUser()
      .then(setUser)
      .catch(() => setAuthToken(null))
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const response = await apiLogin(email, password);
    setAuthToken(response.access_token);
    setUser(response.user);
  };

  const signup = async (email: string, password: string) => {
    const response = await apiSignup(email, password);
    setAuthToken(response.access_token);
    setUser(response.user);
  };

  const logout = () => {
    setAuthToken(null);
    setUser(null);
  };

  const refreshUser = useCallback(async () => {
    setUser(await getCurrentUser());
  }, []);

  const setKarma = useCallback((karma: number) => {
    setUser((current) => (current ? { ...current, karma } : current));
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, signup, logout, refreshUser, setKarma }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within an AuthProvider");
  return context;
}
