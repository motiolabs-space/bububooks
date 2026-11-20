import { api } from "../api/endpoints";
import type { TipLink } from "../api/types";
import { useLoad } from "../api/useLoad";
import { Card, PageHeading } from "../components/ui";
import { id } from "../i18n/id";
import { MascotImage } from "../mascot/MascotContext";

const ICON: Record<string, string> = { instagram: "📸", tiktok: "🎵", youtube: "▶️" };
const TONE: Record<string, string> = {
  instagram: "var(--color-rose)",
  tiktok: "var(--color-blue)",
  youtube: "var(--color-yellow)",
};

/** Only a filled-in web address becomes a card; anything else is left out. */
function usable(link: TipLink): boolean {
  const url = link.url.trim();
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:";
  } catch {
    return false;
  }
}

function platformName(link: TipLink): string {
  return id.tips.platform[link.platform as keyof typeof id.tips.platform] ?? link.platform;
}

function ChannelCard({ link }: { link: TipLink }) {
  const platform = platformName(link);
  return (
    <a
      href={link.url.trim()}
      target="_blank"
      rel="noopener noreferrer"
      className="card block text-center no-underline transition-transform hover:-translate-y-0.5"
      style={{ color: "inherit" }}
      data-testid={`tip-${link.platform}`}
    >
      <span
        className="mx-auto mb-3 grid h-[74px] w-[74px] place-items-center rounded-[22px] text-[34px]"
        style={{ background: TONE[link.platform] ?? "var(--color-sage)" }}
        aria-hidden="true"
      >
        {ICON[link.platform] ?? "🔗"}
      </span>
      <span className="eyebrow">{platform}</span>
      <h2 style={{ margin: "4px 0 6px" }}>{link.label}</h2>
      {link.description && link.description !== platform ? (
        <p className="muted small m-0">{link.description}</p>
      ) : null}
      <span className="btn primary mt-4">{id.tips.open(platform)}</span>
    </a>
  );
}

/**
 * PRD F9: a gateway to the coach's own channels. The page only reads the configured
 * links from the local backend; it sends nothing anywhere and bundles no content.
 */
export default function TipsKeuangan() {
  const state = useLoad(() => api.tipLinks());
  const links = (state.data ?? []).filter(usable);
  const note = state.error
    ? id.tips.noteError
    : !state.loading && links.length === 0
      ? id.tips.noteEmpty
      : id.tips.noteOnline;

  return (
    <>
      <PageHeading eyebrow={id.tips.eyebrow} title={id.tips.title} subtitle={id.tips.subtitle} />

      <Card className="mb-[17px]">
        <div className="flex items-center gap-4" role="note" data-testid="tips-note">
          <MascotImage
            asset="santai"
            className="bubu-note h-[92px] w-[92px] shrink-0 object-contain"
          />
          <div>
            <p className="bubble m-0">{note}</p>
            <p className="muted small mt-2 mb-0">{id.tips.privacy}</p>
          </div>
        </div>
      </Card>

      {links.length > 0 ? (
        <div className="grid-3">
          {links.map((link) => (
            <ChannelCard key={`${link.platform}-${link.url}`} link={link} />
          ))}
        </div>
      ) : null}

      <p className="footnote">{id.app.methodCredit}</p>
    </>
  );
}
