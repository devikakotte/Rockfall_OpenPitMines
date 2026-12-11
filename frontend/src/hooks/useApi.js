import { useCallback, useEffect, useRef, useState } from "react";
import { apiError } from "../services/api";

/** Run an API call on mount / when deps change. Returns { data, error, loading, reload }. Ignores results after unmount. */
export function useApi(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const alive = useRef(true); const seq = useRef(0);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const run = useCallback(async () => {
    const id = ++seq.current; setState((s) => ({ ...s, loading: true, error: null }));
    try { const data = await fn(); if (alive.current && id === seq.current) setState({ data, error: null, loading: false }); }
    catch (e) { if (alive.current && id === seq.current) setState({ data: null, error: apiError(e), loading: false }); }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { run(); }, [run]);
  return { ...state, reload: run };
}

/** For button-triggered actions: { run, loading, error, data, reset }. */
export function useAction(fn) {
  const [state, setState] = useState({ data: null, error: null, loading: false });
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const run = useCallback(async (...args) => {
    setState({ data: null, error: null, loading: true });
    try { const data = await fn(...args); if (alive.current) setState({ data, error: null, loading: false }); return data; }
    catch (e) { if (alive.current) setState({ data: null, error: apiError(e), loading: false }); return null; }
  }, [fn]);
  return { ...state, run, reset: () => setState({ data: null, error: null, loading: false }) };
}
