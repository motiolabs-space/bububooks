import type { ReactNode } from "react";

import type { Mood, MoodState } from "../api/types";
import { Hero, Pill, Progress } from "../components/ui";
import { id } from "../i18n/id";
import { MascotImage, useOwnSlot } from "./MascotContext";

const HERO_TONE: Record<Mood, "green" | "blue" | "coral"> = {
  senang: "green",
  sedih: "blue",
  marah: "coral",
};

function meterTone(value: number): "green" | "gold" | "coral" {
  if (value >= 60) return "green";
  return value >= 40 ? "gold" : "coral";
}

function Meter({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="flex items-center justify-between text-[10px] font-extrabold">
        <span>{label}</span>
        <span>{id.mood.meterValue(value)}</span>
      </div>
      <Progress value={value} tone={meterTone(value)} label={label} />
    </div>
  );
}

/**
 * The support line without the sentences the bubble already says: with a Darurat
 * expense both carry the same comforting sentence, and saying it twice reads oddly.
 */
function withoutRepeats(support: string, message: string): string {
  return support
    .split(/(?<=[.!?])\s+/)
    .filter((sentence) => !message.includes(sentence.trim()))
    .join(" ")
    .trim();
}

interface MoodCardProps {
  mood: MoodState;
  /** Buttons under the meters (`Beri makan Bubu`, the check-in). */
  actions?: ReactNode;
  /** Right after a record: the eating wiggle, and the `makan` slot when the pack has one. */
  eating?: boolean;
  compact?: boolean;
}

/**
 * Bubu as a Tamagotchi: the picture of the mood, the speech bubble, the Kenyang and
 * Disiplin meters, the streak, and up to three reasons. All texts come from the API.
 */
export function MoodCard({ mood, actions, eating, compact }: MoodCardProps) {
  const name = mood.mascot?.name ?? id.app.brandFirst;
  const moodLabel = id.moodName[mood.mood];
  const support = mood.support ? withoutRepeats(mood.support, mood.message) : "";
  // A pack without anything for `makan` keeps the picture of the mood while eating:
  // the fallback of the slot is `senang`, and a sulking cat must not look pleased
  // for a moment only because it has no eating picture.
  const ownEating = useOwnSlot("makan");
  const alt = id.common.mascotAlt(name, moodLabel.toLowerCase());
  const pictureClass = `bubu-mood ${eating ? "eating" : ""}`;
  return (
    <div data-testid="mood-card" data-mood={mood.mood}>
      <Hero
        tone={HERO_TONE[mood.mood]}
        compact={compact}
        image={
          eating && ownEating ? (
            <MascotImage slot="makan" alt={alt} className={pictureClass} />
          ) : (
            <MascotImage
              src={mood.mascot?.asset_url}
              animationSrc={mood.mascot?.animation_url}
              transparent={mood.mascot?.transparent}
              slot={mood.expression}
              alt={alt}
              className={pictureClass}
            />
          )
        }
      >
        <div className="eyebrow">{id.mood.eyebrow}</div>
        <h2>{id.mood.headline[mood.mood](name)}</h2>
        <p className="bubble">{mood.message}</p>
        {support ? <p className="small mt-2 font-bold text-[#477f9c]">{support}</p> : null}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Pill tone={mood.mood === "senang" ? "green" : mood.mood === "sedih" ? "blue" : "rose"}>
            {id.mood.moodPill(moodLabel)}
          </Pill>
          <Pill tone="gold">{id.mood.streak(mood.streak)}</Pill>
          {mood.checkin === "no_transaction_today" ? <Pill>{id.mood.checkedIn}</Pill> : null}
        </div>
        <div className="mt-3 grid max-w-[430px] grid-cols-2 gap-3">
          <Meter label={id.mood.kenyang} value={mood.kenyang} />
          <Meter label={id.mood.disiplin} value={mood.disiplin} />
        </div>
        {!compact && mood.reasons.length > 0 ? (
          <ul className="small mt-3 max-w-[430px] list-none p-0" aria-label={id.mood.reasonsTitle}>
            {mood.reasons.map((reason) => (
              <li key={reason.code} className="muted" data-tone={reason.tone}>
                {reason.tone === "warning" ? "• " : "✓ "}
                {reason.text}
              </li>
            ))}
          </ul>
        ) : null}
        {actions ? <div className="mt-3 flex flex-wrap gap-2">{actions}</div> : null}
      </Hero>
    </div>
  );
}
