// Synthetic data and a fetch stub for component tests. Nothing here is real user data.
import { vi } from "vitest";

import type {
  Category,
  Dashboard,
  FundMonth,
  LifePlan,
  MascotPack,
  MoodState,
  Strategy,
  StrategyTemplate,
  Transaction,
} from "../api/types";

type Handler = unknown | ((body: unknown, url: URL) => unknown);

export interface ApiCall {
  method: string;
  path: string;
  search: string;
  body: unknown;
}

/**
 * Replaces `fetch` with a table of answers keyed by `"METHOD /api/path"`.
 * A request with no entry fails the way an unreachable server does.
 */
export function mockApi(routes: Record<string, Handler>) {
  const calls: ApiCall[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = (init?.method ?? "GET").toUpperCase();
    let body: unknown = undefined;
    if (typeof init?.body === "string") body = JSON.parse(init.body);
    else if (init?.body) body = init.body;
    calls.push({ method, path: url.pathname, search: url.search, body });
    const key = `${method} ${url.pathname}`;
    if (!(key in routes)) {
      return new Response(JSON.stringify({ detail: `no mock for ${key}` }), { status: 404 });
    }
    const handler = routes[key];
    const result = typeof handler === "function" ? handler(body, url) : handler;
    if (result instanceof Response) return result;
    if (result === undefined) return new Response(null, { status: 204 });
    return new Response(JSON.stringify(result), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

/** The slot catalog of the backend (`services/mascots.py`): key and fallback. */
export const SLOT_CATALOG: ReadonlyArray<readonly [string, string | null]> = [
  ["senang", null],
  ["sedih", null],
  ["marah", null],
  ["peduli", "senang"],
  ["waspada", "sedih"],
  ["santai", "senang"],
  ["hero", "senang"],
  ["avatar", "senang"],
  ["makan", "senang"],
  ["catat", "senang"],
  ["rencana", "senang"],
  ["impor", "waspada"],
  ["tips", "santai"],
  ["kosong", "santai"],
  ["galat", "santai"],
  ["tidur", "santai"],
];

interface PackOptions {
  name?: string;
  active?: boolean;
  transparent?: boolean;
  /** Slots the pack brings its own picture for (the three moods are always there). */
  pictures?: string[];
  /** Slots the pack brings its own clip for. */
  clips?: string[];
}

/** A pack as `GET /api/mascots` answers it, resolved by the rule of the backend. */
export function makePack(packId: string, options: PackOptions = {}): MascotPack {
  const pictures = new Set(["senang", "sedih", "marah", ...(options.pictures ?? [])]);
  const clips = new Set(options.clips ?? []);
  const fallback = new Map(SLOT_CATALOG);
  const url = (key: string, extension: string) =>
    `/api/mascots/${packId}/assets/${key}.${extension}`;
  const assets: Record<string, string> = {};
  const animations: Record<string, string> = {};
  const slots = SLOT_CATALOG.map(([key, next]) => {
    const animated = key !== "avatar";
    let winner: string = key;
    while (!pictures.has(winner) && !(animated && clips.has(winner))) {
      winner = fallback.get(winner) ?? "senang";
    }
    let source = winner;
    while (!pictures.has(source)) source = fallback.get(source) ?? "senang";
    assets[key] = url(source, "webp");
    if (animated && clips.has(winner)) animations[key] = url(winner, "webm");
    return {
      key,
      fallback: next,
      animated,
      has_image: pictures.has(key),
      has_animation: animated && clips.has(key),
      source,
    };
  });
  return {
    id: packId,
    name: options.name ?? packId,
    author: "BubuBook",
    description: "",
    version: "1.0.0",
    active: options.active ?? false,
    transparent: options.transparent ?? false,
    assets,
    animations,
    declared: [...pictures].sort(),
    slots,
  };
}

/** The pack that ships: eight pictures of its own, no animation. */
export const BUBU_PICTURES = ["peduli", "waspada", "santai", "hero", "avatar"];

/** Makes `prefers-reduced-motion` answer as given (jsdom has no `matchMedia`). */
export function stubReducedMotion(reduced: boolean): void {
  vi.stubGlobal(
    "matchMedia",
    (query: string) =>
      ({
        matches: reduced && query.includes("prefers-reduced-motion"),
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      }) as unknown as MediaQueryList,
  );
}

export function makeMood(overrides: Partial<MoodState> = {}): MoodState {
  return {
    date: "2026-11-18",
    mood: "senang",
    kenyang: 100,
    disiplin: 92,
    streak: 12,
    days_without_record: 0,
    recorded_today: true,
    checkin: "recorded",
    expression: "senang",
    message: "Nyam! Catatanmu rapi. Bubu bangga sampai mendengkur.",
    reasons: [{ code: "recorded_today", tone: "positive", text: "Hari ini sudah ada catatan." }],
    support: null,
    mascot: {
      pack: "bubu",
      name: "Bubu",
      asset_url: "/api/mascots/bubu/assets/bubu-senang.webp",
      mood_asset_url: "/api/mascots/bubu/assets/bubu-senang.webp",
      avatar_url: "/api/mascots/bubu/assets/bubu-avatar.webp",
      animation_url: null,
      transparent: false,
    },
    celebrations: [],
    ...overrides,
  };
}

export function makeFundMonth(overrides: Partial<FundMonth> = {}): FundMonth {
  return {
    key: "merah",
    name: "Uang Merah",
    color: "#da7b70",
    icon: "🛒",
    sort_order: 1,
    carry_over: true,
    planned_percent: 6000,
    actual_percent: 7000,
    carry_in: 0,
    allocated: 6_000_000,
    used: 3_000_000,
    used_emergency: 0,
    remaining: 3_000_000,
    percent_used: 5000,
    is_negative: false,
    ...overrides,
  };
}

export function makePlan(overrides: Partial<LifePlan> = {}): LifePlan {
  return {
    id: 1,
    name: "Menikah",
    target_amount: 150_000_000,
    target_date: "2027-12-01",
    saved_amount: 63_000_000,
    priority: 0,
    status: "active",
    fund_key: "biru",
    remaining_amount: 87_000_000,
    months_remaining: 13,
    required_monthly: 6_692_308,
    progress_bp: 4200,
    badge: "sesuai_rencana",
    is_overdue: false,
    ...overrides,
  };
}

export function makeDashboard(overrides: Partial<Dashboard> = {}): Dashboard {
  return {
    month: "2026-11",
    today: "2026-11-18",
    totals: {
      pemasukan: 10_000_000,
      pengeluaran: 3_250_000,
      setoran: 500_000,
      sisa: 6_250_000,
      transaction_count: 14,
      expense_count: 9,
    },
    funds: {
      month: "2026-11",
      strategy: {
        id: 1,
        name: "3 Warna Uang",
        template_key: "tiga_warna_uang",
        effective_from: "2026-01-01",
        is_modified: false,
      },
      funds: [
        makeFundMonth({
          key: "emas",
          name: "Uang Emas",
          color: "#e7b54e",
          sort_order: 0,
          planned_percent: 1000,
          allocated: 1_000_000,
          used: 0,
          remaining: 1_000_000,
          percent_used: 0,
        }),
        makeFundMonth(),
      ],
      total_allocated: 7_000_000,
      total_used: 3_000_000,
    },
    plans: [makePlan()],
    fund_warnings: [],
    reminders: { due: [] },
    mood: makeMood(),
    ...overrides,
  };
}

export function makeTransaction(overrides: Partial<Transaction> = {}): Transaction {
  return {
    id: 1,
    account_id: null,
    import_file_id: null,
    date: "2026-11-18",
    type: "pengeluaran",
    amount: -48_000,
    description: "Kopi susu",
    merchant: null,
    category_id: 10,
    scope: "pribadi",
    is_emergency: false,
    categorized_by: "rule",
    confidence: null,
    fund_id: 2,
    life_plan_id: null,
    ...overrides,
  };
}

export const CATEGORIES: Category[] = [
  {
    id: 10,
    name: "Makan & Minum",
    kind: "expense",
    parent_id: null,
    fund_key: "merah",
    icon: "🍜",
    color: null,
  },
  {
    id: 11,
    name: "Transportasi",
    kind: "expense",
    parent_id: null,
    fund_key: "merah",
    icon: "🚌",
    color: null,
  },
  {
    id: 20,
    name: "Gaji",
    kind: "income",
    parent_id: null,
    fund_key: null,
    icon: "💼",
    color: null,
  },
  {
    id: 30,
    name: "Pindah Dana",
    kind: "transfer",
    parent_id: null,
    fund_key: null,
    icon: "🔁",
    color: null,
  },
];

export const TEMPLATES: StrategyTemplate[] = [
  {
    key: "tiga_warna_uang",
    name: "3 Warna Uang",
    is_default: true,
    funds: [
      { key: "emas", name: "Uang Emas", percent: 1000, color: "#e7b54e", icon: "🤲" },
      { key: "merah", name: "Uang Merah", percent: 6000, color: "#da7b70", icon: "🛒" },
      { key: "biru", name: "Uang Biru", percent: 2000, color: "#79afc4", icon: "🌱" },
      { key: "hijau", name: "Uang Hijau", percent: 1000, color: "#4b9f70", icon: "🛟" },
    ],
  },
  {
    key: "sederhana",
    name: "Sederhana",
    is_default: false,
    funds: [
      { key: "harian", name: "Harian dan Kewajiban", percent: 6000, color: "#da7b70", icon: "🛒" },
      {
        key: "simpanan",
        name: "Simpanan dan Investasi",
        percent: 2000,
        color: "#79afc4",
        icon: "🌱",
      },
      { key: "lain", name: "Dana Lain", percent: 2000, color: "#4b9f70", icon: "✨" },
    ],
  },
];

export function makeStrategy(overrides: Partial<Strategy> = {}): Strategy {
  const template = TEMPLATES[0];
  return {
    id: 1,
    name: "3 Warna Uang",
    template_key: "tiga_warna_uang",
    effective_from: "2026-01-01",
    is_active: true,
    is_modified: false,
    funds: (template?.funds ?? []).map((fund, index) => ({
      id: index + 1,
      key: fund.key,
      name: fund.name,
      percent: fund.percent,
      color: fund.color,
      icon: fund.icon,
      sort_order: index,
      carry_over: true,
    })),
    ...overrides,
  };
}
