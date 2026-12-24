"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AuthUser,
  InstitutionBrief,
  fetchMe,
  fetchWeeks,
  getStoredActiveInstitution,
  loginRequest,
  setStoredActiveInstitution,
} from "@/lib/api";

interface AuthContextValue {
  user: AuthUser | null;
  token: string | null;
  activeInstitution: InstitutionBrief | null;
  selectInstitution: (inst: InstitutionBrief | null) => void;
  updateActiveInstitution: (patch: Partial<InstitutionBrief>) => void;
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
  const [activeInstitution, setActiveInstitution] = useState<InstitutionBrief | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const selectInstitution = (inst: InstitutionBrief | null) => {
    setStoredActiveInstitution(inst);
    setActiveInstitution(inst);
  };

  const updateActiveInstitution = (patch: Partial<InstitutionBrief>) => {
    setActiveInstitution((prev) => {
      if (!prev) return prev;
      const updated = { ...prev, ...patch };
      setStoredActiveInstitution(updated);
      return updated;
    });
    setUser((prev) => {
      if (!prev || !prev.institution) return prev;
      const updatedUser = { ...prev, institution: { ...prev.institution, ...patch } };
      localStorage.setItem("mentoring_user", JSON.stringify(updatedUser));
      return updatedUser;
    });
  };

  useEffect(() => {
    const storedToken = localStorage.getItem("mentoring_token");
    const storedUser = localStorage.getItem("mentoring_user");
    const storedInst = getStoredActiveInstitution();
    if (!storedToken) {
      setIsLoading(false);
      return;
    }

    setToken(storedToken);
    if (storedUser) {
      try {
        const parsed = JSON.parse(storedUser) as AuthUser;
        setUser(parsed);
        if (parsed.role === "master_admin") {
          setActiveInstitution(storedInst);
        } else {
          setActiveInstitution(parsed.institution ?? null);
          setStoredActiveInstitution(parsed.institution ?? null);
        }
      } catch {
        // ignore invalid json
      }
    }

    fetchMe(storedToken)
      .then((freshUser) => {
        setUser(freshUser);
        localStorage.setItem("mentoring_user", JSON.stringify(freshUser));
        if (freshUser.role === "master_admin") {
          setActiveInstitution(getStoredActiveInstitution());
        } else {
          setActiveInstitution(freshUser.institution ?? null);
          setStoredActiveInstitution(freshUser.institution ?? null);
        }
      })
      .catch(() => {
        localStorage.removeItem("mentoring_token");
        localStorage.removeItem("mentoring_user");
        setStoredActiveInstitution(null);
        setToken(null);
        setUser(null);
        setActiveInstitution(null);
      })
      .finally(() => setIsLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    setStoredActiveInstitution(null);
    setActiveInstitution(null);
    const res = await loginRequest(email, password);
    localStorage.setItem("mentoring_token", res.access_token);
    localStorage.setItem("mentoring_user", JSON.stringify(res.user));
    setToken(res.access_token);
    setUser(res.user);

    if (res.user.role === "master_admin") {
      setStoredActiveInstitution(null);
      setActiveInstitution(null);
      router.push("/master");
      return;
    }

    const userInst = res.user.institution ?? null;
    setStoredActiveInstitution(userInst);
    setActiveInstitution(userInst);

    if (res.user.role === "admin_sekolah") {
      router.push("/admin");
      return;
    }

    if (res.user.role === "wali_siswa") {
      router.push("/mutabaah");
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
    setStoredActiveInstitution(null);
    setToken(null);
    setUser(null);
    setActiveInstitution(null);
    router.push("/login");
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        activeInstitution,
        selectInstitution,
        updateActiveInstitution,
        isLoading,
        login,
        logout,
      }}
    >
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
