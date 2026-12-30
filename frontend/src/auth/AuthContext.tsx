import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, clearToken, type User } from "../api";
import { AuthContext } from "./authContextDef";

function clearOfflineApiCache(): void {
  if ("serviceWorker" in navigator && navigator.serviceWorker.controller) {
    navigator.serviceWorker.controller.postMessage({ type: "CLEAR_API_CACHE" });
  }
  if ("caches" in window) {
    void window.caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith("motorly-api-"))
            .map((key) => window.caches.delete(key)),
        ),
      )
      .catch(() => undefined);
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    clearToken(); // Remove any legacy localStorage JWT once cookie auth takes over.
    void api<User>("/auth/me")
      .then((profile) => {
        if (!cancelled) setUser(profile);
      })
      .catch(() => {
        if (!cancelled) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    const handleUnauthorized = () => {
      clearOfflineApiCache();
      setUser(null);
      setLoading(false);
    };
    window.addEventListener("motorly:unauthorized", handleUnauthorized);
    return () => {
      cancelled = true;
      window.removeEventListener("motorly:unauthorized", handleUnauthorized);
    };
  }, []);

  const signIn = useCallback(async (email: string, password: string) => {
    const token = await api<{ access_token: string; user?: User | null }>(
      "/auth/login",
      {
        method: "POST",
        body: new URLSearchParams({ username: email, password }),
      },
    );
    clearToken();
    setUser(token.user ?? (await api<User>("/auth/me")));
  }, []);

  const signUp = useCallback(
    async (email: string, password: string) => {
      await api<User>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      await signIn(email, password);
    },
    [signIn],
  );

  const signInWithGoogle = useCallback(async (credential: string) => {
    const token = await api<{ access_token: string; user?: User | null }>(
      "/auth/google",
      {
        method: "POST",
        body: JSON.stringify({ credential }),
      },
    );
    clearToken();
    setUser(token.user ?? (await api<User>("/auth/me")));
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api<void>("/auth/logout", { method: "POST" });
    } catch {
      // Clear local state even if network fails during sign-out.
    } finally {
      clearToken();
      clearOfflineApiCache();
      setUser(null);
    }
  }, []);

  const deleteAccount = useCallback(
    async (confirmEmail: string, password?: string) => {
      await api<void>("/auth/me", {
        method: "DELETE",
        body: JSON.stringify({
          confirm_email: confirmEmail.trim(),
          password: password || undefined,
        }),
      });
      clearToken();
      clearOfflineApiCache();
      window.localStorage.removeItem("motorly_vehicle_id");
      setUser(null);
    },
    [],
  );

  const updateUser = useCallback((nextUser: User) => {
    setUser(nextUser);
  }, []);

  const value = useMemo(
    () => ({
      user,
      loading,
      signIn,
      signUp,
      signInWithGoogle,
      signOut,
      deleteAccount,
      updateUser,
    }),
    [user, loading, signIn, signUp, signInWithGoogle, signOut, deleteAccount, updateUser],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
