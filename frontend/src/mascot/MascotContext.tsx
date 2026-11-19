/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useMemo, type ReactNode } from "react";

import { api } from "../api/endpoints";
import { useLoad } from "../api/useLoad";
import { id } from "../i18n/id";

export interface MascotInfo {
  /** Name of the active pack's mascot ("Bubu" by default). */
  name: string;
  /** Asset key (senang, sedih, marah, peduli, waspada, santai, hero, avatar) -> URL. */
  assets: Record<string, string>;
  /** Read the packs again, after the user picked another one. */
  reload: () => void;
}

const FALLBACK: MascotInfo = { name: id.app.brandFirst, assets: {}, reload: () => undefined };

const MascotContext = createContext<MascotInfo>(FALLBACK);

/** Loads the active mascot pack once; the pictures come from the backend, not the bundle. */
export function MascotProvider({ children }: { children: ReactNode }) {
  const { data, reload } = useLoad(() => api.mascots());
  const value = useMemo<MascotInfo>(() => {
    const pack = data?.packs.find((item) => item.active) ?? data?.packs[0];
    return pack ? { name: pack.name, assets: pack.assets, reload } : { ...FALLBACK, reload };
  }, [data, reload]);
  return <MascotContext.Provider value={value}>{children}</MascotContext.Provider>;
}

export function useMascot(): MascotInfo {
  return useContext(MascotContext);
}

interface MascotImageProps {
  /** Asset key of the active pack, or a full URL from the mood endpoint. */
  asset?: string;
  src?: string;
  /** Spoken description; leave empty for decoration. */
  alt?: string;
  className?: string;
  width?: number;
  height?: number;
}

/** A picture of the mascot. Shows a small cat face while the pack is not loaded. */
export function MascotImage({ asset, src, alt = "", className, width, height }: MascotImageProps) {
  const mascot = useMascot();
  const url = src ?? (asset ? mascot.assets[asset] : undefined);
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
  return <img src={url} alt={alt} className={className} width={width} height={height} />;
}
