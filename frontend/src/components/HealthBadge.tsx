import { useEffect, useState } from "react";

import { getHealth, type Health } from "../api/health";
import { id } from "../i18n/id";

type State = { kind: "loading" } | { kind: "ok"; health: Health } | { kind: "error" };

const TONE: Record<State["kind"], string> = {
  loading: "bg-sage text-muted",
  ok: "bg-mint text-green",
  error: "bg-rose text-coral",
};

export function HealthBadge() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => setState({ kind: "ok", health }))
      .catch(() => {
        if (!controller.signal.aborted) setState({ kind: "error" });
      });
    return () => controller.abort();
  }, []);

  const text =
    state.kind === "loading"
      ? id.health.loading
      : state.kind === "ok"
        ? `${id.health.ok} · ${id.health.version} ${state.health.version}`
        : id.health.error;

  return (
    <p
      role="status"
      aria-label={id.health.label}
      className={`inline-flex items-center rounded-full px-3 py-1 text-[11px] font-extrabold ${TONE[state.kind]}`}
    >
      {text}
    </p>
  );
}
