/* eslint-disable react-refresh/only-export-components */
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import { api } from "../api/endpoints";
import type { MascotSlot } from "../api/types";
import { useLoad } from "../api/useLoad";
import { id } from "../i18n/id";
import { withCharacterName } from "./name";

export interface MascotInfo {
  /** Name of the active pack's mascot ("Bubu" by default). */
  name: string;
  /** Slot key (senang, makan, tidur, …) -> picture URL, fallbacks applied by the backend. */
  assets: Record<string, string>;
  /** Slot key -> clip URL, only for the slots that show an animation. */
  animations: Record<string, string>;
  /** The art has a transparent background: it is not blended into the card. */
  transparent: boolean;
  /** The catalog of slots with what the active pack has for each. */
  slots: MascotSlot[];
  /** Read the packs again, after the user picked another one. */
  reload: () => void;
}

const FALLBACK: MascotInfo = {
  name: id.app.brandFirst,
  assets: {},
  animations: {},
  transparent: false,
  slots: [],
  reload: () => undefined,
};

const MascotContext = createContext<MascotInfo>(FALLBACK);

/** Loads the active mascot pack once; the pictures come from the backend, not the bundle. */
export function MascotProvider({ children }: { children: ReactNode }) {
  const { data, reload } = useLoad(() => api.mascots());
  const value = useMemo<MascotInfo>(() => {
    const pack = data?.packs.find((item) => item.active) ?? data?.packs[0];
    return pack
      ? {
          name: pack.name,
          assets: pack.assets,
          animations: pack.animations,
          transparent: pack.transparent,
          slots: pack.slots,
          reload,
        }
      : { ...FALLBACK, reload };
  }, [data, reload]);
  return <MascotContext.Provider value={value}>{children}</MascotContext.Provider>;
}

export function useMascot(): MascotInfo {
  return useContext(MascotContext);
}

/**
 * Fixed UI copy with the name of the active character in it: `say(id.catat.title)`.
 * Every string of `i18n/id.ts` that names the character goes through this (the mood
 * texts come from the backend with the name already in them).
 */
export function useSay(): (text: string) => string {
  const { name } = useMascot();
  return useCallback((text: string) => withCharacterName(text, name), [name]);
}

/** True when the active pack brings a picture or a clip of its own for the slot. */
export function useOwnSlot(key: string): boolean {
  const { slots } = useMascot();
  return slots.some((slot) => slot.key === key && (slot.has_image || slot.has_animation));
}

const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";

function watchReducedMotion(onChange: () => void): () => void {
  if (typeof window.matchMedia !== "function") return () => undefined;
  const query = window.matchMedia(REDUCED_MOTION);
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
}

function reducedMotionNow(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(REDUCED_MOTION).matches;
}

/** Whether the user asked the system for less motion; follows a change of the setting. */
export function usePrefersReducedMotion(): boolean {
  return useSyncExternalStore(watchReducedMotion, reducedMotionNow, () => false);
}

/** Class of a picture or clip whose pack has transparent art (see `index.css`). */
export const CLEAR_CLASS = "mascot-clear";

interface MascotImageProps {
  /** Slot of the active pack (see `services/mascots.py`): its picture, or its animation. */
  slot?: string;
  /** Older name of `slot`. */
  asset?: string;
  /** A picture URL from the API (the mood endpoint, a pack that is not active). */
  src?: string;
  /** The clip that goes with `src`. Ignored without `src`. */
  animationSrc?: string | null;
  /** Whether the art of `src` is transparent; the active pack decides when left out. */
  transparent?: boolean;
  /** Spoken description; leave empty for decoration. */
  alt?: string;
  className?: string;
  width?: number;
  height?: number;
}

/**
 * The mascot in one place of the app: a silent looping clip when the slot has one and
 * the user did not ask for reduced motion, else the picture. A clip that cannot be
 * played gives way to the picture. Shows a small cat face while the pack is not loaded.
 */
export function MascotImage({
  slot,
  asset,
  src,
  animationSrc,
  transparent,
  alt = "",
  className,
  width,
  height,
}: MascotImageProps) {
  const mascot = useMascot();
  const reducedMotion = usePrefersReducedMotion();
  const [failedClip, setFailedClip] = useState<string | null>(null);
  const key = slot ?? asset;
  const url = src ?? (key ? mascot.assets[key] : undefined);
  const clip = src ? animationSrc : key ? mascot.animations[key] : undefined;
  const clear = transparent ?? mascot.transparent;
  const classes = [className, clear ? CLEAR_CLASS : ""].filter(Boolean).join(" ") || undefined;

  if (!url) {
    return (
      <span
        className={`grid place-items-center text-[40px] ${className ?? ""}`}
        role={alt ? "img" : undefined}
        aria-label={alt || undefined}
        aria-hidden={alt ? undefined : true}
      >
        {id.common.mascotFallback}
      </span>
    );
  }
  if (clip && !reducedMotion && failedClip !== clip) {
    return (
      <video
        key={clip}
        src={clip}
        poster={url}
        className={classes}
        width={width}
        height={height}
        autoPlay
        loop
        muted
        playsInline
        disablePictureInPicture
        preload="auto"
        role={alt ? "img" : undefined}
        aria-label={alt || undefined}
        aria-hidden={alt ? undefined : true}
        onError={() => setFailedClip(clip)}
      />
    );
  }
  return <img src={url} alt={alt} className={classes} width={width} height={height} />;
}
