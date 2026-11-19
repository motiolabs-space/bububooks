import { useState } from "react";
import { Navigate, useNavigate } from "react-router";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { AccountCreate, Strategy, StrategyCreate } from "../api/types";
import { useLoad } from "../api/useLoad";
import { AccountForm } from "../components/AccountForm";
import { SplitAnimation } from "../components/SplitAnimation";
import { StrategyEditor } from "../components/StrategyEditor";
import { useToast } from "../components/Toast";
import { Button, Card, Hero, LoadState, Stepper, Swatch } from "../components/ui";
import { id } from "../i18n/id";
import { formatPercent, formatRupiah, splitAmount } from "../lib/money";
import { emasFirst } from "../lib/options";
import { isOnboarded, setOnboarded } from "../lib/prefs";
import { MascotImage } from "../mascot/MascotContext";

const STEPS = 4;
// The PRD's own example for the automatic split (F2 rule 1).
const DEMO_INCOME = 10_000_000;

const HERO: ReadonlyArray<{ title: string; bubble: string; lead?: string }> = [
  {
    title: id.onboarding.meetTitle,
    bubble: id.onboarding.meetBubble,
    lead: id.onboarding.meetLead,
  },
  { title: id.onboarding.methodTitle, bubble: id.onboarding.methodBubble },
  { title: id.onboarding.splitTitle, bubble: id.onboarding.splitBubble },
  { title: id.onboarding.accountTitle, bubble: id.onboarding.accountBubble },
];

/** Step 2: the three cards say only what the PRD table says, plus the credit line. */
function MethodStep({ strategy }: { strategy: Strategy | null }) {
  const funds = strategy?.funds ?? [];
  const amounts = splitAmount(
    DEMO_INCOME,
    funds.map((fund) => fund.percent),
  );
  return (
    <>
      <div className="grid-3 mt-[17px]">
        {id.onboarding.methodCards.map((card, index) => (
          <Card key={card.title} style={{ borderTop: `4px solid ${card.color}` }}>
            <span className="eyebrow">{`${index + 1} / ${id.onboarding.methodCards.length}`}</span>
            <h3 data-testid={`method-card-${index + 1}`}>{card.title}</h3>
            <p className="muted small mb-0">{card.body}</p>
          </Card>
        ))}
      </div>
      {funds.length > 0 ? (
        <Card className="mt-[17px]" title={id.onboarding.demoTitle(formatRupiah(DEMO_INCOME))}>
          <SplitAnimation
            total={DEMO_INCOME}
            shares={funds.map((fund, index) => ({
              key: fund.key,
              name: fund.name,
              color: fund.color,
              amount: amounts[index] ?? 0,
            }))}
          />
        </Card>
      ) : null}
      <p className="footnote my-3">{id.app.methodCredit}</p>
    </>
  );
}

/** Step 3: keep the active split as it is, or change it (a template or own numbers). */
function SplitStep({
  strategy,
  onSaved,
  onKeep,
}: {
  strategy: Strategy;
  onSaved: (saved: Strategy) => void;
  onKeep: () => void;
}) {
  const { toast } = useToast();
  const templates = useLoad(() => api.strategyTemplates());
  const [adjusting, setAdjusting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(data: StrategyCreate) {
    setSaving(true);
    setError(null);
    try {
      const saved = await api.saveStrategy(data);
      toast(id.onboarding.strategySaved);
      onSaved(saved);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="mt-[17px]" title={strategy.name}>
      <ul className="m-0 list-none p-0" data-testid="current-split">
        {emasFirst(strategy.funds).map((fund) => (
          <li key={fund.key} className="settings-row" style={{ padding: "9px 0" }}>
            <span className="flex items-center gap-2 font-bold">
              <Swatch color={fund.color} />
              {fund.name}
            </span>
            <strong>{formatPercent(fund.percent)}</strong>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={onKeep} disabled={saving}>
          {id.onboarding.keep(strategy.name)}
        </Button>
        <Button variant="outline" onClick={() => setAdjusting((open) => !open)}>
          {adjusting ? id.onboarding.adjustHide : id.onboarding.adjust}
        </Button>
      </div>
      {adjusting ? (
        <>
          <div className="divider" />
          <LoadState state={templates}>
            {(list) => (
              <StrategyEditor
                key={strategy.id}
                strategy={strategy}
                templates={list}
                saving={saving}
                error={error}
                hideEffective
                onSave={save}
              />
            )}
          </LoadState>
        </>
      ) : null}
    </Card>
  );
}

/**
 * PRD screen 11, flow 1: meet Bubu, 3 Warna Uang in three short cards, keep or adjust
 * the split, add the first account. Shown on the first run only (see `FirstRunGate`).
 */
export default function Onboarding() {
  const navigate = useNavigate();
  const [alreadyDone] = useState(() => isOnboarded());
  const [step, setStep] = useState(0);
  const strategy = useLoad(() => api.activeStrategy());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (alreadyDone) return <Navigate to="/" replace />;

  const hero = HERO[step] ?? HERO[0];
  const last = step === STEPS - 1;

  function finish() {
    setOnboarded();
    navigate("/", { replace: true });
  }

  async function addAccount(data: AccountCreate) {
    setSaving(true);
    setError(null);
    try {
      await api.createAccount(data);
      finish();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="onboard" data-testid="onboarding" data-step={step + 1}>
      <Hero
        tone="gold"
        image={<MascotImage asset="hero" alt={id.onboarding.heroAlt} className="bubu" />}
      >
        <div className="eyebrow">{id.onboarding.eyebrow(step + 1, STEPS)}</div>
        <h2>{hero?.title}</h2>
        <p className="bubble">{hero?.bubble}</p>
        {hero?.lead ? <p className="lead">{hero.lead}</p> : null}
      </Hero>

      {step === 1 ? <MethodStep strategy={strategy.data} /> : null}

      {step === 2 ? (
        <LoadState state={strategy}>
          {(current) => (
            <SplitStep
              strategy={current}
              onKeep={() => setStep(3)}
              onSaved={(saved) => {
                strategy.setData(saved);
                setStep(3);
              }}
            />
          )}
        </LoadState>
      ) : null}

      {last ? (
        <Card className="mt-[17px]">
          <AccountForm
            onSubmit={addAccount}
            saving={saving}
            error={error}
            submitLabel={id.onboarding.saveAndFinish}
            extra={
              <Button variant="ghost" onClick={finish} disabled={saving}>
                {id.onboarding.skip}
              </Button>
            }
          />
        </Card>
      ) : null}

      <Card className="mt-[17px]">
        <Stepper total={STEPS} current={step} />
        <div className="flex items-center justify-between gap-2">
          <Button variant="outline" disabled={step === 0} onClick={() => setStep(step - 1)}>
            {id.onboarding.previous}
          </Button>
          {last ? (
            <Button variant="outline" onClick={finish} disabled={saving}>
              {id.onboarding.finish}
            </Button>
          ) : (
            <Button onClick={() => setStep(step + 1)}>{id.onboarding.next}</Button>
          )}
        </div>
      </Card>
    </div>
  );
}
