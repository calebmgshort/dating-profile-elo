import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";

import {
  type AuthResponse,
  type SignupDetails,
  type User,
  changePassword as apiChangePassword,
  deleteAccount as apiDeleteAccount,
  getAuthToken,
  getCurrentUser,
  login as apiLogin,
  resetPassword as apiResetPassword,
  setAuthToken,
  signup as apiSignup,
} from "./api";
import { announceHeldVotes } from "./heldVotes";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (details: SignupDetails) => Promise<void>;
  logout: () => void;
  // Both log in with the new password; every other session is logged out.
  resetPassword: (token: string, password: string) => Promise<void>;
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
  // Deletes the account for good, then logs out.
  deleteAccount: (password: string) => Promise<void>;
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

  const loggedIn = (response: AuthResponse) => {
    setAuthToken(response.access_token);
    setUser(response.user);
    // Votes held before this account could vote may count now.
    announceHeldVotes(response.user);
  };

  const login = async (email: string, password: string) => loggedIn(await apiLogin(email, password));

  const signup = async (details: SignupDetails) => loggedIn(await apiSignup(details));

  const resetPassword = async (token: string, password: string) =>
    loggedIn(await apiResetPassword(token, password));

  const changePassword = async (currentPassword: string, newPassword: string) =>
    loggedIn(await apiChangePassword(currentPassword, newPassword));

  const logout = () => {
    setAuthToken(null);
    setUser(null);
  };

  const deleteAccount = async (password: string) => {
    await apiDeleteAccount(password);
    logout();
  };

  const refreshUser = useCallback(async () => {
    setUser(await getCurrentUser());
  }, []);

  const setKarma = useCallback((karma: number) => {
    setUser((current) => (current ? { ...current, karma } : current));
  }, []);

  return (
    <AuthContext.Provider value={{
        user,
        loading,
        login,
        signup,
        logout,
        resetPassword,
        changePassword,
        deleteAccount,
        refreshUser,
        setKarma,
      }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within an AuthProvider");
  return context;
}
