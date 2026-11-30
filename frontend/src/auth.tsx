import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, SessionChangedError, errorMessage, markSessionChanged, noContent, withSessionLock } from "@/lib/http";
import { authSchema, type User } from "@/lib/workspace-contracts";

interface AuthContext {
  user: User | null;
  ready: boolean;
  bootError: string | null;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  forget: () => void;
}
const Context = createContext<AuthContext | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const currentUser = useRef<User | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  function applyUser(value: User | null) {
    currentUser.current = value;
    setUser(value);
  }
  useEffect(() => {
    let controller = new AbortController();
    function clear() {
      markSessionChanged();
      controller.abort();
      applyUser(null); setReady(true); setBootError(null);
    }
    function load(retry: boolean) {
      const current = controller;
      const read = () => api("/auth/me", authSchema, { signal: current.signal }, retry);
      void (retry ? read() : withSessionLock(read))
        .then(data => { if (!current.signal.aborted) applyUser(data.user); })
        .catch(error => {
          if (!current.signal.aborted && !(error instanceof SessionChangedError) &&
              !(error instanceof ApiError && error.status === 401)) {
            setBootError(errorMessage(error));
          }
        })
        .finally(() => { if (!current.signal.aborted) setReady(true); });
    }
    const expired = () => {
      const hadUser = currentUser.current !== null;
      clear();
      // Anonymous boot-time 401s must not cancel a login happening in another tab.
      if (hadUser) channel.current?.postMessage("session-changed");
    };
    window.addEventListener("session-expired", expired);
    if (typeof BroadcastChannel !== "undefined") {
      channel.current = new BroadcastChannel("document-assistant-session");
      channel.current.onmessage = event => {
        if (event.data === "session-changed") {
          clear();
          controller = new AbortController();
          setReady(false);
          load(false);
        }
      };
    }
    load(true);
    return () => {
      controller.abort();
      markSessionChanged();
      channel.current?.close();
      channel.current = null;
      window.removeEventListener("session-expired", expired);
    };
  }, []);
  const value: AuthContext = {
    user, ready, bootError,
    login: async (username, password) => {
      markSessionChanged();
      const data = await api("/auth/login", authSchema, {
        method: "POST", body: JSON.stringify({ username, password })
      }, false);
      applyUser(data.user);
      setBootError(null);
      channel.current?.postMessage("session-changed");
    },
    logout: async () => {
      markSessionChanged();
      // Do not claim successful logout until the backend has revoked the session.
      try {
        await api("/auth/logout", noContent, { method: "POST" }, false);
      } catch (error) {
        // A 401 means the session is already invalid, not a failed DB revocation.
        if (!(error instanceof ApiError && error.status === 401)) throw error;
      }
      applyUser(null);
      markSessionChanged();
      channel.current?.postMessage("session-changed");
    },
    forget: () => {
      markSessionChanged(); applyUser(null);
      channel.current?.postMessage("session-changed");
    }
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useAuth() {
  const context = useContext(Context);
  if (!context) throw new Error("AuthProvider is missing");
  return context;
}
