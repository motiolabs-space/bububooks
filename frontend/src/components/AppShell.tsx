import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";

import { id } from "../i18n/id";
import { getTheme, setTheme, type Theme } from "../lib/prefs";
import { CLEAR_CLASS, MascotImage, useMascot, useSay } from "../mascot/MascotContext";
import { Button, ButtonLink, Pill } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: string;
}

// PRD screens, plus the pages the owner asked for (docs/DESIGN_NOTES.md).
const NAV: ReadonlyArray<{ head: string; items: NavItem[] }> = [
  { head: id.nav.groups.home, items: [{ to: "/", label: id.nav.beranda, icon: "⌂" }] },
  {
    head: id.nav.groups.money,
    items: [
      { to: "/catat", label: id.nav.catat, icon: "✎" },
      { to: "/transaksi", label: id.nav.transaksi, icon: "↔" },
      { to: "/impor", label: id.nav.impor, icon: "📥" },
      { to: "/pendapatan", label: id.nav.pendapatan, icon: "📅" },
    ],
  },
  {
    head: id.nav.groups.allocation,
    items: [
      { to: "/strategi", label: id.nav.strategi, icon: "◔" },
      { to: "/alokasi", label: id.nav.alokasi, icon: "▤" },
    ],
  },
  { head: id.nav.groups.plans, items: [{ to: "/rencana", label: id.nav.rencana, icon: "◎" }] },
  {
    head: id.nav.groups.more,
    items: [
      { to: "/tips", label: id.nav.tips, icon: "💡" },
      { to: "/kategori", label: id.nav.kategori, icon: "🏷" },
      { to: "/addon", label: id.nav.addon, icon: "🧩" },
      { to: "/karakter", label: id.nav.karakter, icon: "🐾" },
      { to: "/pengaturan", label: id.nav.pengaturan, icon: "⚙" },
    ],
  },
];

function pageTitle(pathname: string): string {
  if (pathname.startsWith("/rencana/")) return id.nav.detailRencana;
  for (const group of NAV) {
    for (const item of group.items) {
      if (item.to === pathname) return item.label;
    }
  }
  return id.app.name;
}

function Brand() {
  const mascot = useMascot();
  return (
    <Link className="brand" to="/">
      {/* Design: the mark is the mascot's avatar, not a slice of the wordmark. */}
      {mascot.assets.avatar ? (
        <img
          className={`mark ${mascot.transparent ? CLEAR_CLASS : ""}`.trim()}
          src={mascot.assets.avatar}
          alt=""
          width={38}
          height={38}
        />
      ) : (
        <span className="mark grid place-items-center text-[20px]" aria-hidden="true">
          {id.common.mascotFallback}
        </span>
      )}
      <span>
        {id.app.brandFirst}
        <strong>{id.app.brandSecond}</strong>
        <small>{id.app.tagline}</small>
      </span>
    </Link>
  );
}

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const say = useSay();
  return (
    <>
      {NAV.map((group) => (
        <div key={group.head}>
          <div className="nav-head">{say(group.head)}</div>
          {group.items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={onNavigate}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <span className="ico" aria-hidden="true">
                {item.icon}
              </span>
              <span>{item.label}</span>
            </NavLink>
          ))}
        </div>
      ))}
    </>
  );
}

/** Sidebar on desktop; top bar and bottom nav with the raised round Bubu on mobile. */
export function AppShell() {
  const say = useSay();
  const location = useLocation();
  const mascot = useMascot();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setMenuOpen(false);
    window.scrollTo?.(0, 0);
  }, [location.pathname]);

  function toggleTheme() {
    // Pengaturan can change the theme too, so read the stored value.
    const next: Theme = getTheme() === "dark" ? "light" : "dark";
    setTheme(next);
  }

  const bottomClass = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");

  return (
    <div className="flex min-h-screen">
      <aside className="sidebar">
        <Brand />
        <NavLink to="/impor" className="nav-link nav-import">
          {id.nav.importCta}
        </NavLink>
        <nav aria-label={id.nav.primaryLabel}>
          <NavList />
        </nav>
        <div className="side-footer">
          <MascotImage slot="tidur" />
          <span>
            {say(id.nav.sideFooter)}
            <br />
            {id.app.methodCredit}
          </span>
        </div>
      </aside>

      <main className="main">
        <div className="main-inner">
          <div className="mobile-top">
            <Brand />
            <Button variant="outline" size="sm" onClick={toggleTheme} title={id.nav.themeTitle}>
              {id.nav.theme}
            </Button>
          </div>
          <div className="topbar">
            <div className="crumb">
              {id.app.name} <span aria-hidden="true">›</span>{" "}
              <strong>{pageTitle(location.pathname)}</strong>
            </div>
            <div className="flex items-center gap-3">
              <Pill>{id.nav.localData}</Pill>
              <Button variant="outline" size="sm" onClick={toggleTheme} title={id.nav.themeTitle}>
                {id.nav.theme}
              </Button>
              <ButtonLink to="/pengaturan" variant="outline" size="sm">
                {id.nav.settingsShort}
              </ButtonLink>
            </div>
          </div>

          {menuOpen ? (
            <section className="card mb-4" aria-label={id.nav.menuTitle}>
              <div className="flex items-center justify-between">
                <h3 style={{ margin: 0 }}>{id.nav.menuTitle}</h3>
                <Button variant="ghost" size="sm" onClick={() => setMenuOpen(false)}>
                  {id.common.close}
                </Button>
              </div>
              <NavList onNavigate={() => setMenuOpen(false)} />
              <p className="footnote mb-0">{id.app.methodCredit}</p>
            </section>
          ) : (
            <Outlet />
          )}
        </div>
      </main>

      <nav className="bottom-nav" aria-label={id.nav.primaryLabel}>
        <NavLink to="/" end className={bottomClass}>
          <span aria-hidden="true">⌂</span>
          {id.nav.bottom.beranda}
        </NavLink>
        <NavLink to="/transaksi" className={bottomClass}>
          <span aria-hidden="true">↔</span>
          {id.nav.bottom.transaksi}
        </NavLink>
        <NavLink to="/catat" className={({ isActive }) => `center ${isActive ? "active" : ""}`}>
          {mascot.assets.avatar ? (
            <img
              className={mascot.transparent ? CLEAR_CLASS : undefined}
              src={mascot.assets.avatar}
              alt={say(id.nav.catatAlt)}
            />
          ) : (
            <span className="center-fallback" aria-hidden="true">
              {id.common.mascotFallback}
            </span>
          )}
          {id.nav.bottom.catat}
        </NavLink>
        <NavLink to="/rencana" className={bottomClass}>
          <span aria-hidden="true">◎</span>
          {id.nav.bottom.rencana}
        </NavLink>
        <a
          href="#menu"
          className={menuOpen ? "active" : ""}
          aria-expanded={menuOpen}
          onClick={(event) => {
            event.preventDefault();
            setMenuOpen((open) => !open);
          }}
        >
          <span aria-hidden="true">☰</span>
          {id.nav.bottom.menu}
        </a>
      </nav>
    </div>
  );
}
