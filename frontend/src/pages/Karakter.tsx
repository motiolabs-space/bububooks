import { useState } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { MascotPack, MascotSlot } from "../api/types";
import { useLoad } from "../api/useLoad";
import { useToast } from "../components/Toast";
import { Button, Callout, Card, LoadState, PageHeading, Pill } from "../components/ui";
import { id } from "../i18n/id";
import { MascotImage, useMascot } from "../mascot/MascotContext";

const text = id.karakter;

type SlotKey = keyof typeof text.slots;

/** Name, place, and suggested activity of a slot; a slot this build does not know
 *  (a newer backend) is shown under its key. */
function slotText(key: string): { name: string; where: string; activity: string } {
  return key in text.slots ? text.slots[key as SlotKey] : { name: key, where: "", activity: "" };
}

function PackRow({
  pack,
  viewed,
  busy,
  onView,
  onUse,
}: {
  pack: MascotPack;
  viewed: boolean;
  busy: boolean;
  onView: () => void;
  onUse: () => void;
}) {
  const by = text.by(pack.author, pack.version);
  return (
    <div className="settings-row flex-wrap" data-testid={`pack-${pack.id}`}>
      <div className="flex min-w-0 items-center gap-3">
        <MascotImage
          src={pack.assets.avatar ?? pack.assets.senang}
          transparent={pack.transparent}
          className="h-[52px] w-[52px] shrink-0 rounded-full object-cover"
        />
        <div className="min-w-0">
          <strong>{pack.name}</strong>
          {by ? <div className="muted small">{by}</div> : null}
          {pack.description ? <div className="small">{pack.description}</div> : null}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {viewed ? (
          <Pill tone="blue">{text.viewing}</Pill>
        ) : (
          <Button variant="ghost" size="sm" aria-label={text.viewAria(pack.name)} onClick={onView}>
            {text.view}
          </Button>
        )}
        {pack.active ? (
          <Pill>{text.active}</Pill>
        ) : (
          <Button
            variant="outline"
            size="sm"
            disabled={busy}
            aria-label={text.useAria(pack.name)}
            onClick={onUse}
          >
            {text.use}
          </Button>
        )}
      </div>
    </div>
  );
}

function SlotItem({ pack, slot }: { pack: MascotPack; slot: MascotSlot }) {
  const info = slotText(slot.key);
  // What the app really shows in this place, fallbacks applied by the backend.
  const clip = pack.animations[slot.key];
  return (
    <li className="slot-item" data-testid={`slot-${slot.key}`}>
      <div className="slot-preview">
        <MascotImage
          src={pack.assets[slot.key]}
          animationSrc={clip}
          transparent={pack.transparent}
          alt={text.previewAlt(pack.name, info.name)}
        />
      </div>
      <div className="min-w-0">
        <strong>{info.name}</strong> <code>{slot.key}</code>
        {info.where ? (
          <div className="small">
            <span className="muted">{text.where}:</span> {info.where}
          </div>
        ) : null}
        {info.activity ? (
          <div className="small">
            <span className="muted">{text.activity}:</span> {info.activity}
          </div>
        ) : null}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <span className="small muted">{text.picture}</span>
          <span data-testid={`slot-${slot.key}-picture`}>
            {slot.has_image ? (
              <Pill>{text.pictureOwn}</Pill>
            ) : (
              <Pill tone="gold">{text.pictureFallback(slotText(slot.source).name)}</Pill>
            )}
          </span>
          <span className="small muted">{text.animation}</span>
          <span data-testid={`slot-${slot.key}-animation`}>
            {!slot.animated ? (
              <Pill tone="gray">{text.animationUnused}</Pill>
            ) : slot.has_animation ? (
              <Pill>{text.animationOwn}</Pill>
            ) : clip ? (
              <Pill tone="blue">{text.animationFallback}</Pill>
            ) : (
              <Pill tone="gray">{text.animationNone}</Pill>
            )}
          </span>
        </div>
      </div>
    </li>
  );
}

function SlotList({ pack }: { pack: MascotPack }) {
  const animated = pack.slots.filter((slot) => slot.animated);
  return (
    <Card title={text.slotsTitle(pack.name)} className="mt-[17px]">
      <div data-testid="slot-card" data-pack={pack.id}>
        <p className="mt-0 font-bold" data-testid="slot-summary">
          {text.summary(
            pack.slots.filter((slot) => slot.has_image).length,
            pack.slots.length,
            animated.filter((slot) => slot.has_animation).length,
            animated.length,
          )}
        </p>
        <p className="muted small">
          {text.slotsHint}{" "}
          <Pill tone="gray">{pack.transparent ? text.transparentYes : text.transparentNo}</Pill>
        </p>
        <ul className="slot-list">
          {pack.slots.map((slot) => (
            <SlotItem key={slot.key} pack={pack} slot={slot} />
          ))}
        </ul>
      </div>
    </Card>
  );
}

/**
 * The character pack menu: the installed packs, and for one of them every slot the
 * app has, with what the pack brings for it. It tells the owner which assets to make.
 */
export default function Karakter() {
  const { toast } = useToast();
  const mascot = useMascot();
  const packs = useLoad(() => api.mascots());
  // The pack whose slots are listed; the active one until the user picks another.
  const [viewedId, setViewedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function use(pack: MascotPack) {
    setBusy(true);
    try {
      await api.updateSettings({ mascot_pack: pack.id });
      packs.reload();
      mascot.reload();
      toast(text.changed(pack.name));
    } catch (reason) {
      toast(errorText(reason), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeading eyebrow={text.eyebrow} title={text.title} subtitle={text.subtitle} />
      <LoadState state={packs}>
        {(list) => {
          const viewed =
            list.packs.find((pack) => pack.id === viewedId) ??
            list.packs.find((pack) => pack.active) ??
            list.packs[0];
          return (
            <>
              <Card title={text.packsTitle}>
                {list.packs.length === 0 ? (
                  <p className="muted small m-0">{text.packsEmpty}</p>
                ) : (
                  list.packs.map((pack) => (
                    <PackRow
                      key={pack.id}
                      pack={pack}
                      viewed={pack.id === viewed?.id}
                      busy={busy}
                      onView={() => setViewedId(pack.id)}
                      onUse={() => void use(pack)}
                    />
                  ))
                )}
              </Card>
              {viewed ? <SlotList pack={viewed} /> : null}
            </>
          );
        }}
      </LoadState>
      <Card title={text.howTitle} className="mt-[17px]">
        <ol className="small m-0 pl-5">
          {text.howSteps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <Callout tone="blue" className="small mt-3" role="note">
          {text.howGuide}
        </Callout>
      </Card>
    </>
  );
}
