import { Component, type ReactNode } from "react";

import { id } from "../i18n/id";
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
    const reload = this.props.onReload ?? (() => window.location.reload());
    return (
      <div role="alert">
        <EmptyState
          slot="galat"
          message={`${id.nav.loadFailedTitle}. ${id.nav.loadFailedBody}`}
          action={<Button onClick={reload}>{id.nav.loadFailedCta}</Button>}
        />
      </div>
    );
  }
}
