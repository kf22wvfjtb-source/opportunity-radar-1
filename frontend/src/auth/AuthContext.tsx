import {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
  type ReactNode,
} from "react";
import { useTranslation } from "react-i18next";
import type { User } from "../api/types";
import { authApi } from "../api/endpoints";

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    displayName: string,
    language?: string,
    inviteCode?: string
  ) => Promise<void>;
  logout: () => Promise<void>;
  updateUser: (data: Partial<User>) => void;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation();
  const [user, setUser] = useState<User | null>(() => {
    const stored = localStorage.getItem("user");
    return stored ? JSON.parse(stored) : null;
  });
  const [isLoading, setIsLoading] = useState(true);

  // Sync i18n language with user language
  const syncLanguage = useCallback(
    (lang: string) => {
      if (i18n.language !== lang) {
        i18n.changeLanguage(lang);
      }
    },
    [i18n]
  );

  // Verify stored token on mount
  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (token) {
      authApi
        .getMe()
        .then((res) => {
          setUser(res.data);
          localStorage.setItem("user", JSON.stringify(res.data));
          syncLanguage(res.data.language || "en");
        })
        .catch(() => {
          localStorage.removeItem("access_token");
          localStorage.removeItem("user");
          setUser(null);
        })
        .finally(() => setIsLoading(false));
    } else {
      setIsLoading(false);
    }
  }, [syncLanguage]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await authApi.login({ email, password });
      const { user: userData, access_token } = res.data;
      localStorage.setItem("access_token", access_token);
      localStorage.setItem("user", JSON.stringify(userData));
      setUser(userData);
      syncLanguage(userData.language || "en");
    },
    [syncLanguage]
  );

  const register = useCallback(
    async (
      email: string,
      password: string,
      displayName: string,
      language = "zh",
      inviteCode = ""
    ) => {
      const res = await authApi.register({
        email,
        password,
        display_name: displayName,
        language,
        invite_code: inviteCode,
      });
      const { user: userData, access_token } = res.data;
      localStorage.setItem("access_token", access_token);
      localStorage.setItem("user", JSON.stringify(userData));
      setUser(userData);
      syncLanguage(userData.language || "en");
    },
    [syncLanguage]
  );

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // Best effort — server may be unreachable
    }
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
    setUser(null);
    const browserLang = navigator.language || "";
    i18n.changeLanguage(browserLang.startsWith("zh") ? "zh" : "en");
  }, [i18n]);

  const updateUser = useCallback(
    (data: Partial<User>) => {
      setUser((prev) => {
        const updated = prev ? { ...prev, ...data } : (data as User);
        localStorage.setItem("user", JSON.stringify(updated));
        if (data.language) {
          syncLanguage(data.language);
        }
        return updated;
      });
    },
    [syncLanguage]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: !!user,
        isLoading,
        login,
        register,
        logout,
        updateUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
