"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

/** Load a path from the API. Ignores an answer that arrives after the path has changed. Pass null to load nothing. */
export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path?: string; data?: T; error?: string }>({});
  const [turn, setTurn] = useState(0);

  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then(
      (data) => live && setState({ path, data }),
      (e: Error) => live && setState({ path, error: e.message }),
    );
    return () => {
      live = false;
    };
  }, [path, turn]);

  const reload = useCallback(() => setTurn((n) => n + 1), []);
  const current = state.path === path ? state : {};
  return { data: current.data, error: current.error, reload };
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · Bantay`;
  }, [title]);
}
