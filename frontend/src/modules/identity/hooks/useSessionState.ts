import { useEffect, useRef, useState } from "react";
import { HttpError, onForbidden, onUnauthorized } from "../../../shared/api/http";
import { useLocation } from "react-router";
import { getSession, login, logout } from "../api";
import type { SessionPhase, SessionState } from "../session-context";
import type { SessionUser } from "../types";

import { selectWorkspace } from "../../../shared/api/workspace";

function bindWorkspace(user?: SessionUser | null) {
  const activeLine = selectWorkspace(user?.accessLines ?? []);
  if (!user) return null;
  return { ...user, activeLine, pages: activeLine ? (user.pagesByLine[activeLine] ?? []) : user.pages };
}

export function useSessionState(): SessionState {
  const [phase, setPhase] = useState<SessionPhase>("loading");
  const [user, setUser] = useState<SessionUser | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const submitting = useRef(false);
  const lastVerifiedAt = useRef<number | null>(null);
  const refreshOnNavigation = useRef<(() => void) | null>(null);
  const { pathname } = useLocation();

  useEffect(() => {
    if (phase !== "ready") return;
    let active = true;
    let refreshing = false;
    async function refresh() {
      if (refreshing || submitting.current) return;
      refreshing = true;
      try {
        const session = await getSession();
        if (active && !submitting.current) {
          lastVerifiedAt.current = Date.now();
          setUser(bindWorkspace(session.user));
        }
      } catch (failure) {
        if (active && failure instanceof HttpError && failure.status === 401) {
          setUser(null);
          setPhase("login");
        }
      } finally {
        refreshing = false;
      }
    }
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) void refresh();
    };
    const unsubscribe = onForbidden(() => void refresh());
    window.addEventListener("focus", refresh);
    window.addEventListener("pageshow", restore);
    refreshOnNavigation.current = () => {
      // 短时间连续切页复用已校验的会话；业务接口始终各自鉴权。
      const verifiedAt = lastVerifiedAt.current;
      if (verifiedAt === null || Date.now() - verifiedAt >= 30_000) void refresh();
    };
    return () => {
      active = false;
      refreshOnNavigation.current = null;
      unsubscribe();
      window.removeEventListener("focus", refresh);
      window.removeEventListener("pageshow", restore);
    };
  }, [phase]);

  useEffect(() => {
    if (phase === "ready") refreshOnNavigation.current?.();
  }, [phase, pathname]);

  useEffect(() => {
    let active = true;
    getSession()
      .then((session) => {
        if (!active) return;
        lastVerifiedAt.current = Date.now();
        setUser(bindWorkspace(session.user));
        setPhase("ready");
      })
      .catch((failure: unknown) => {
        if (!active) return;
        if (failure instanceof HttpError && failure.status === 401) setPhase("login");
        else {
          setError(failure instanceof Error ? failure.message : "无法检查会话");
          setPhase("error");
        }
      });
    return () => {
      active = false;
    };
  }, [attempt]);

  useEffect(() => {
    if (phase !== "ready") return;
    return onUnauthorized(() => {
      setUser(null);
      setError("登录已失效或账号已切换，请重新登录。");
      setPhase("login");
    });
  }, [phase]);

  async function signIn(username: string, password: string, newPassword?: string, confirmation?: string) {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      await login(username, password, newPassword, confirmation);
      const session = await getSession();
      lastVerifiedAt.current = Date.now();
      setUser(bindWorkspace(session.user));
      setPhase("ready");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "登录失败");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  async function signOut() {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      await logout();
      setUser(null);
      setPhase("login");
    } catch (failure) {
      if (failure instanceof HttpError && failure.status === 401) setPhase("login");
      else setError(failure instanceof Error ? failure.message : "退出失败，请重试");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  function retry() {
    setPhase("loading");
    setError("");
    setAttempt((value) => value + 1);
  }

  return { phase, user, error, busy, signIn, signOut, retry };
}
