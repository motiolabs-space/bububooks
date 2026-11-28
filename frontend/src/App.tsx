import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router";

import { api } from "./api/endpoints";
import { AppShell } from "./components/AppShell";
import { LoadBoundary } from "./components/LoadBoundary";
import { ToastProvider } from "./components/Toast";
import { ButtonLink, EmptyState } from "./components/ui";
import { id } from "./i18n/id";
import { isOnboarded, setOnboarded } from "./lib/prefs";
import { MascotProvider } from "./mascot/MascotContext";
import Beranda from "./pages/Beranda";
import CatatTransaksi from "./pages/CatatTransaksi";
import Impor from "./pages/Impor";
import KategoriAturan from "./pages/KategoriAturan";
import Addon from "./pages/Addon";
import Karakter from "./pages/Karakter";
import Onboarding from "./pages/Onboarding";
import PencatatanAlokasi from "./pages/PencatatanAlokasi";
import Pendapatan from "./pages/Pendapatan";
import Pengaturan from "./pages/Pengaturan";
import RencanaKeuangan from "./pages/RencanaKeuangan";
import RiwayatTransaksi from "./pages/RiwayatTransaksi";
import StrategiAlokasi from "./pages/StrategiAlokasi";
import TipsKeuangan from "./pages/TipsKeuangan";

// The only screen with charts; Recharts loads when it is opened.
const DetailRencana = lazy(() => import("./pages/DetailRencana"));

type Gate = "checking" | "onboarding" | "app";

/**
 * First run: nobody was onboarded in this browser and the book is still empty
 * (no account, no transaction). Then the app opens on Onboarding instead of Beranda.
 */
function FirstRunGate({ children }: { children: ReactNode }) {
  const [gate, setGate] = useState<Gate>(() => (isOnboarded() ? "app" : "checking"));

  useEffect(() => {
    if (gate !== "checking") return;
    let cancelled = false;
    Promise.all([api.accounts(), api.transactions({ limit: 1 })])
      .then(([accounts, page]) => {
        if (cancelled) return;
        if (accounts.length === 0 && page.total === 0) {
          setGate("onboarding");
        } else {
          setOnboarded();
          setGate("app");
        }
      })
      .catch(() => {
        // The screens show their own error state; never trap the user here.
        if (!cancelled) setGate("app");
      });
    return () => {
      cancelled = true;
    };
  }, [gate]);

  if (gate === "checking") {
    return (
      <p className="muted small p-6" role="status">
        {id.common.loading}
      </p>
    );
  }
  if (gate === "onboarding") return <Navigate to="/onboarding" replace />;
  return <>{children}</>;
}

function NotFound() {
  return (
    <EmptyState
      slot="galat"
      message={`${id.nav.notFoundTitle}. ${id.nav.notFoundBody}`}
      action={<ButtonLink to="/">{id.nav.notFoundCta}</ButtonLink>}
    />
  );
}

/** Routes of the twelve PRD screens. The router itself is provided by the caller. */
export default function App() {
  return (
    <ToastProvider>
      <MascotProvider>
        <Routes>
          <Route path="/onboarding" element={<Onboarding />} />
          <Route
            element={
              <FirstRunGate>
                <AppShell />
              </FirstRunGate>
            }
          >
            <Route index element={<Beranda />} />
            <Route path="catat" element={<CatatTransaksi />} />
            <Route path="transaksi" element={<RiwayatTransaksi />} />
            <Route path="impor" element={<Impor />} />
            <Route path="strategi" element={<StrategiAlokasi />} />
            <Route path="alokasi" element={<PencatatanAlokasi />} />
            <Route path="rencana" element={<RencanaKeuangan />} />
            <Route
              path="rencana/:planId"
              element={
                <LoadBoundary>
                  <Suspense
                    fallback={
                      <p className="muted small" role="status">
                        {id.common.loading}
                      </p>
                    }
                  >
                    <DetailRencana />
                  </Suspense>
                </LoadBoundary>
              }
            />
            <Route path="pendapatan" element={<Pendapatan />} />
            <Route path="pengaturan" element={<Pengaturan />} />
            <Route path="kategori" element={<KategoriAturan />} />
            <Route path="addon" element={<Addon />} />
            <Route path="karakter" element={<Karakter />} />
            <Route path="tips" element={<TipsKeuangan />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </MascotProvider>
    </ToastProvider>
  );
}
