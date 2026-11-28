import { Component, type ReactNode } from "react";

import { id } from "../i18n/id";
import { useSay } from "../mascot/MascotContext";
import { Button, EmptyState } from "./ui";

interface Props {
  children: ReactNode;
  /** What "reload" does; the page itself by default. */
  onReload?: () => void;
}

/**
 * Catches a screen that could not be loaded or drawn. The usual cause is a tab left
 * open across an update: its lazy chunk no longer exists on the server. A reload
 * fetches the current files, so that is what the message offers.
 */
export class LoadBoundary extends Component<Props, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError(): { failed: boolean } {
    return { failed: true };
  }

  override render(): ReactNode {
    if (!this.state.failed) return this.props.children;
    return <LoadFailed onReload={this.props.onReload ?? (() => window.location.reload())} />;
  }
}

function LoadFailed({ onReload }: { onReload: () => void }) {
  const say = useSay();
  return (
    <div role="alert">
      <EmptyState
        slot="galat"
        message={`${id.nav.loadFailedTitle}. ${say(id.nav.loadFailedBody)}`}
        action={<Button onClick={onReload}>{id.nav.loadFailedCta}</Button>}
      />
    </div>
  );
}
