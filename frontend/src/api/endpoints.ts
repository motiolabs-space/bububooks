// One function per backend endpoint the screens use.
import { API_BASE, apiDelete, apiGet, apiPatch, apiPost, apiPut, apiUpload, query } from "./client";
import type {
  Account,
  AccountCreate,
  Addon,
  AllocationLedger,
  AllocationShareInput,
  Category,
  CategoryCreate,
  CategoryKind,
  CategoryUpdate,
  CheckinResult,
  ColumnMapping,
  Contribution,
  ContributionCreate,
  Dashboard,
  FundSummary,
  Health,
  ImportFile,
  ImportUploadResult,
  IncomeAllocation,
  LifePlan,
  LifePlanCreate,
  LifePlanDetail,
  LifePlanList,
  LifePlanUpdate,
  MappingConfirm,
  MappingPreview,
  MascotList,
  MoodState,
  Reminder,
  ReminderCreate,
  Rule,
  RuleCreate,
  RuleCreated,
  RuleSuggestion,
  Settings,
  SettingsUpdate,
  Strategy,
  StrategyCreate,
  StrategyTemplate,
  TipLink,
  Transaction,
  TransactionCreate,
  TransactionFilters,
  TransactionPage,
  TransactionUpdate,
  TransactionUpdated,
} from "./types";

export const api = {
  health: (signal?: AbortSignal) => apiGet<Health>("/health", signal),

  dashboard: (month?: string) => apiGet<Dashboard>(`/dashboard${query({ month })}`),
  mood: () => apiGet<MoodState>("/mood"),
  checkIn: () => apiPost<CheckinResult>("/checkins", { kind: "no_transaction_today" }),
  celebrationSeen: (planId: number, percent: number) =>
    apiPost<unknown>("/mood/celebrations/seen", { plan_id: planId, percent }),
  mascots: () => apiGet<MascotList>("/mascots"),

  accounts: () => apiGet<Account[]>("/accounts"),
  createAccount: (data: AccountCreate) => apiPost<Account>("/accounts", data),
  updateAccount: (id: number, data: Partial<AccountCreate>) =>
    apiPatch<Account>(`/accounts/${id}`, data),
  deleteAccount: (id: number) => apiDelete(`/accounts/${id}`),
  categories: (kind?: CategoryKind) => apiGet<Category[]>(`/categories${query({ kind })}`),
  createCategory: (data: CategoryCreate) => apiPost<Category>("/categories", data),
  updateCategory: (id: number, data: CategoryUpdate) =>
    apiPatch<Category>(`/categories/${id}`, data),
  deleteCategory: (id: number) => apiDelete(`/categories/${id}`),

  transactions: (filters: TransactionFilters = {}) =>
    apiGet<TransactionPage>(`/transactions${query({ ...filters })}`),
  createTransaction: (data: TransactionCreate) => apiPost<Transaction>("/transactions", data),
  updateTransaction: (id: number, data: TransactionUpdate) =>
    apiPatch<TransactionUpdated>(`/transactions/${id}`, data),
  deleteTransaction: (id: number) => apiDelete(`/transactions/${id}`),
  allocation: (id: number) => apiGet<IncomeAllocation>(`/transactions/${id}/allocation`),
  overrideAllocation: (id: number, allocations: AllocationShareInput[]) =>
    apiPut<IncomeAllocation>(`/transactions/${id}/allocation`, { allocations }),
  resetAllocation: (id: number) => apiDelete<IncomeAllocation>(`/transactions/${id}/allocation`),
  createRule: (rule: RuleSuggestion) =>
    apiPost<RuleCreated>("/rules", {
      pattern: rule.pattern,
      category_id: rule.category_id,
      scope: rule.scope,
    }),

  rules: () => apiGet<Rule[]>("/rules"),
  addRule: (data: RuleCreate) => apiPost<RuleCreated>("/rules", data),
  deleteRule: (id: number) => apiDelete(`/rules/${id}`),

  imports: () => apiGet<ImportFile[]>("/imports"),
  uploadImport: (file: File, accountId?: number | null) => {
    const form = new FormData();
    form.append("file", file);
    if (accountId) form.append("account_id", String(accountId));
    return apiUpload<ImportUploadResult>("/imports", form);
  },
  importPreview: (id: number) => apiGet<MappingPreview>(`/imports/${id}/preview`),
  confirmMapping: (id: number, data: MappingConfirm) =>
    apiPost<ImportFile>(`/imports/${id}/mapping`, data),

  activeStrategy: () => apiGet<Strategy>("/strategies/active"),
  saveStrategy: (data: StrategyCreate) => apiPost<Strategy>("/strategies", data),
  cancelScheduledStrategy: () => apiDelete("/strategies/scheduled"),
  strategyTemplates: () => apiGet<StrategyTemplate[]>("/strategy-templates"),
  fundSummary: (month?: string) => apiGet<FundSummary>(`/funds/summary${query({ month })}`),
  allocationLedger: (month?: string) => apiGet<AllocationLedger>(`/allocations${query({ month })}`),

  plans: () => apiGet<LifePlanList>("/life-plans"),
  plan: (id: number) => apiGet<LifePlanDetail>(`/life-plans/${id}`),
  createPlan: (data: LifePlanCreate) => apiPost<LifePlan>("/life-plans", data),
  updatePlan: (id: number, data: LifePlanUpdate) => apiPatch<LifePlan>(`/life-plans/${id}`, data),
  contribute: (id: number, data: ContributionCreate) =>
    apiPost<Contribution>(`/life-plans/${id}/contributions`, data),

  reminders: () => apiGet<Reminder[]>("/income-reminders"),
  createReminder: (data: ReminderCreate) => apiPost<Reminder>("/income-reminders", data),
  updateReminder: (id: number, data: Partial<ReminderCreate>) =>
    apiPatch<Reminder>(`/income-reminders/${id}`, data),
  reminderReceived: (id: number) => apiPost<Reminder>(`/income-reminders/${id}/received`),
  deleteReminder: (id: number) => apiDelete(`/income-reminders/${id}`),

  settings: () => apiGet<Settings>("/settings"),
  updateSettings: (data: SettingsUpdate) => apiPut<Settings>("/settings", data),
  tipLinks: () => apiGet<TipLink[]>("/tips/links"),
  addons: () => apiGet<Addon[]>("/addons"),
};

/** Link target for the allocation ledger CSV (a plain download, no script needed). */
export function allocationExportUrl(month?: string): string {
  return `${API_BASE}/allocations/export${query({ month })}`;
}

/** Link target for the database backup (a plain download, made by the backend). */
export const BACKUP_URL = `${API_BASE}/backup`;

export type { ColumnMapping };
