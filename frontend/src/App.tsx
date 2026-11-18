import logoUrl from "./assets/bububook-logo.webp";
import { HealthBadge } from "./components/HealthBadge";
import { id } from "./i18n/id";

// Phase 0 shell. The real screens arrive in Phase 6.
export default function App() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-line bg-surface flex items-center gap-3 border-b px-4 py-3">
        <img
          src={logoUrl}
          alt=""
          width={38}
          height={38}
          className="rounded-button h-[38px] w-[38px]"
        />
        <div className="leading-tight">
          <p className="text-[15px] font-extrabold">{id.app.name}</p>
          <p className="text-muted text-[10px] font-bold">{id.app.tagline}</p>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-4 py-10">
        <section className="border-line bg-surface rounded-card shadow-card border p-[22px]">
          <p className="text-eyebrow text-[10px] font-extrabold tracking-[0.12em] uppercase">
            {id.shell.eyebrow}
          </p>
          <h1 className="mt-1 text-[clamp(25px,2.7vw,36px)] leading-tight font-extrabold tracking-[-1.4px]">
            {id.shell.title}
          </h1>
          <p className="text-muted mt-2">{id.shell.subtitle}</p>
          <div className="mt-4">
            <HealthBadge />
          </div>
        </section>
      </main>

      <footer className="text-muted px-4 py-4 text-center text-[11px]">
        {id.shell.methodCredit}
      </footer>
    </div>
  );
}
