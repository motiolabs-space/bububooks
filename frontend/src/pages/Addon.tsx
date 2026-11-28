import { api } from "../api/endpoints";
import type { Addon as AddonEntry, AddonStatus } from "../api/types";
import { useLoad } from "../api/useLoad";
import { ButtonLink, Callout, EmptyState, PageHeading, Pill } from "../components/ui";
import { id } from "../i18n/id";
import { MascotImage } from "../mascot/MascotContext";

const text = id.addon;

type ItemKey = keyof typeof text.items;
type GroupKey = keyof typeof text.groups;

const GROUPS: readonly GroupKey[] = ["karakter", "data", "produk", "konsultasi"];

const ICON: Record<ItemKey, string> = {
  karakter: "🐾",
  toko_karakter: "🧺",
  cloud: "☁️",
  tabungan: "🏦",
  deposito: "🗓️",
  asuransi: "🛡️",
  konsultasi: "💬",
};
const TONE: Record<GroupKey, string> = {
  karakter: "var(--color-sage)",
  data: "var(--color-blue)",
  produk: "var(--color-yellow)",
  konsultasi: "var(--color-rose)",
};
const PILL: Record<AddonStatus, "green" | "blue" | "gray"> = {
  available: "green",
  link: "blue",
  soon: "gray",
};

/** The outside address of an entry, only when the browser may open it. */
function outsideUrl(addon: AddonEntry): string | null {
  if (addon.status !== "link") return null;
  const url = addon.url.trim();
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? url : null;
  } catch {
    return null;
  }
}

function AddonCard({ addon, itemKey }: { addon: AddonEntry; itemKey: ItemKey }) {
  const item = text.items[itemKey];
  const url = outsideUrl(addon);
  const route = addon.status === "available" ? addon.route : null;
  // An entry whose promise cannot be kept (no route, no usable address) is "soon".
  const status: AddonStatus = route ? "available" : url ? "link" : "soon";
  const extra = status === "soon" ? item.soon : status === "link" ? item.link : "";

  return (
    <section className="card flex flex-col" data-testid={`addon-${addon.key}`}>
      <div className="mb-3 flex items-start justify-between gap-2">
        {itemKey === "karakter" ? (
          <MascotImage
            slot="avatar"
            className="h-[58px] w-[58px] shrink-0 rounded-[18px] object-cover"
          />
        ) : (
          <span
            className="grid h-[58px] w-[58px] shrink-0 place-items-center rounded-[18px] text-[28px]"
            style={{ background: TONE[addon.group as GroupKey] ?? "var(--color-sage)" }}
            aria-hidden="true"
          >
            {ICON[itemKey]}
          </span>
        )}
        <span data-testid={`addon-${addon.key}-status`}>
          <Pill tone={PILL[status]}>{text.status[status]}</Pill>
        </span>
      </div>
      <h3 style={{ margin: "0 0 6px" }}>{item.title}</h3>
      <p className="small m-0">{item.body}</p>
      {extra ? <p className="muted small mt-2 mb-0">{extra}</p> : null}
      {url && addon.partner ? (
        <p className="small mt-2 mb-0 font-bold">{text.partner(addon.partner)}</p>
      ) : null}
      {addon.note ? <p className="muted small mt-2 mb-0">{text.ownerNote(addon.note)}</p> : null}
      {route ? (
        <div className="mt-auto pt-4">
          <ButtonLink to={route} variant="primary" size="sm">
            {item.action}
          </ButtonLink>
        </div>
      ) : url ? (
        <div className="mt-auto pt-4">
          <a
            className="btn outline sm"
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={text.openLinkAria(item.title)}
          >
            {text.openLink}
          </a>
        </div>
      ) : null}
    </section>
  );
}

/**
 * The optional extras in one place, read from `content/addons.json` through the local
 * backend. Only what exists gets a button: an internal page, or the link the owner
 * filled in. The page sends nothing anywhere and fakes no purchase, account, or cloud.
 */
export default function Addon() {
  const state = useLoad(() => api.addons());
  // An entry this build has no words for (a newer backend) is left out.
  const known = (state.data ?? []).filter(
    (addon) => addon.key in text.items && addon.group in text.groups,
  );

  return (
    <>
      <PageHeading eyebrow={text.eyebrow} title={text.title} subtitle={text.subtitle} />

      {state.error ? (
        <EmptyState slot="galat" message={text.noteError} />
      ) : !state.loading && known.length === 0 ? (
        <EmptyState message={text.noteEmpty} />
      ) : null}

      {GROUPS.map((group) => {
        const entries = known.filter((addon) => addon.group === group);
        if (entries.length === 0) return null;
        const headingId = `addon-group-${group}`;
        return (
          <section
            key={group}
            className="mb-[22px]"
            aria-labelledby={headingId}
            data-testid={`addon-group-${group}`}
          >
            <h2 className="section-title" id={headingId}>
              {text.groups[group]}
            </h2>
            {group === "produk" ? (
              <Callout tone="gold" className="small mb-[14px]" role="note">
                {text.productNotice}
              </Callout>
            ) : null}
            <div className="grid-3">
              {entries.map((addon) => (
                <AddonCard key={addon.key} addon={addon} itemKey={addon.key as ItemKey} />
              ))}
            </div>
          </section>
        );
      })}

      <p className="footnote">{text.privacy}</p>
    </>
  );
}
