import { useCallback, useEffect, useRef, useState } from "react";

import { errorText } from "./client";

export interface Loaded<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  /** Fetch again and keep showing the current data meanwhile. */
  reload: () => void;
  /** Replace the data by hand, after a write that already returned the new state. */
  setData: (data: T) => void;
}

/**
 * Loads data when the component mounts and whenever `key` changes.
 * `loader` may be a new function on every render; only `key` triggers a reload.
 */
export function useLoad<T>(loader: () => Promise<T>, key: string = ""): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  const loaderRef = useRef(loader);

  useEffect(() => {
    loaderRef.current = loader;
  });

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    loaderRef
      .current()
      .then((result) => {
        if (cancelled) return;
        setData(result);
        setError(null);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(errorText(reason));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [key, tick]);

  const reload = useCallback(() => setTick((value) => value + 1), []);
  return { data, error, loading, reload, setData };
}
