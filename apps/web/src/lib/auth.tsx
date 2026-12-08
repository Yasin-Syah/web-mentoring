"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AuthUser, fetchMe, fetchWeeks, loginRequest } from "@/lib/api";

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const DEFAULT_WEEK_ID = "44444444-4444-4444-8444-444444444401";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const storedToken = localStorage.getItem("mentoring_token");
    const storedUser = localStorage.getItem("mentoring_user");
    if (!storedToken) {
      setIsLoading(false);
      return;
    }

    setToken(storedToken);
    if (storedUser) {
      try {
        setUser(JSON.parse(storedUser) as AuthUser);
      } catch {
        // ignore invalid json
      }
    }

    fetchMe(storedToken)
      .then((freshUser) => {
        setUser(freshUser);
        localStorage.setItem("mentoring_user", JSON.stringify(freshUser));
      })
      .catch(() => {
        localStorage.removeItem("mentoring_token");
        localStorage.removeItem("mentoring_user");
        setToken(null);
        setUser(null);
      })
      .finally(() => setIsLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const res = await loginRequest(email, password);
    localStorage.setItem("mentoring_token", res.access_token);
    localStorage.setItem("mentoring_user", JSON.stringify(res.user));
    setToken(res.access_token);
    setUser(res.user);

    if (res.user.role === "admin_sekolah") {
      router.push("/admin");
      return;
    }

    try {
      const weeks = await fetchWeeks();
      const targetWeekId = weeks[0]?.id ?? DEFAULT_WEEK_ID;
      router.push(`/mentor/sesi/${targetWeekId}`);
    } catch {
      router.push(`/mentor/sesi/${DEFAULT_WEEK_ID}`);
    }
  };

  const logout = () => {
    localStorage.removeItem("mentoring_token");
    localStorage.removeItem("mentoring_user");
    setToken(null);
    setUser(null);
    router.push("/login");
  };

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
