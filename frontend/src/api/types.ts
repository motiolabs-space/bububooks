// Shapes of the backend API (backend/bububook/schemas/). Money is integer rupiah,
// percentages are basis points, dates are `YYYY-MM-DD`, months are `YYYY-MM`.

export type AccountType = "bank" | "credit_card" | "ewallet" | "marketplace" | "cash";
export type ImportStatus = "pending" | "processed" | "failed";
export type TransactionType = "pemasukan" | "pengeluaran" | "setoran" | "transfer";
export type Scope = "pribadi" | "keluarga" | "bisnis";
export type CategoryKind = "expense" | "income" | "transfer";
export type CheckinKind = "recorded" | "no_transaction_today";
export type LifePlanStatus = "active" | "achieved" | "archived";
export type ReminderKind = "main" | "second_income";
export type Cadence = "daily" | "weekly" | "monthly" | "yearly";
export type Mood = "senang" | "sedih" | "marah";

export interface Account {
  id: number;
  name: string;
  type: AccountType;
  institution: string | null;
  masked_number: string | null;
  currency: string;
}

export interface AccountCreate {
  name: string;
  type: AccountType;
  institution?: string | null;
  masked_number?: string | null;
}

export interface Category {
  id: number;
  name: string;
  kind: CategoryKind;
  parent_id: number | null;
  fund_key: string | null;
  icon: string | null;
  color: string | null;
}

// --- transactions -------------------------------------------------------------------

export interface Transaction {
  id: number;
  account_id: number | null;
  import_file_id: number | null;
  date: string;
  type: TransactionType;
  /** Signed: negative is money out. */
  amount: number;
  description: string;
  merchant: string | null;
  category_id: number | null;
  scope: Scope;
  is_emergency: boolean;
  categorized_by: "rule" | "ai" | "user" | null;
  confidence: number | null;
  fund_id: number | null;
  life_plan_id: number | null;
}

export interface TransactionPage {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
}

export interface AllocationShareInput {
  fund_key: string;
  amount: number;
}

export interface TransactionCreate {
  date: string;
  type: TransactionType;
  /** Positive; the type decides the sign. */
  amount: number;
  description?: string;
  category_id?: number | null;
  scope?: Scope;
  is_emergency?: boolean;
  account_id?: number | null;
  fund_key?: string | null;
  life_plan_id?: number | null;
  direction?: "in" | "out" | null;
  allocations?: AllocationShareInput[] | null;
}

export interface TransactionUpdate {
  category_id?: number | null;
  scope?: Scope;
  is_emergency?: boolean;
  date?: string;
  type?: TransactionType;
  amount?: number;
  description?: string;
  fund_key?: string;
}

export interface RuleSuggestion {
  pattern: string;
  category_id: number;
  scope: Scope | null;
}

export interface TransactionUpdated extends Transaction {
  rule_suggestion: RuleSuggestion | null;
}

export interface TransactionFilters {
  month?: string;
  account?: number | null;
  category?: number | null;
  scope?: Scope | "";
  search?: string;
  limit?: number;
  offset?: number;
}

/** A categorization rule the user made: text to find, or a regular expression. */
export interface Rule {
  id: number;
  pattern: string;
  is_regex: boolean;
  category_id: number;
  scope: Scope | null;
  priority: number;
}

export interface RuleCreate {
  pattern: string;
  is_regex?: boolean;
  category_id: number;
  scope?: Scope | null;
  priority?: number;
  apply_to_existing?: boolean;
}

export interface RuleCreated extends Rule {
  applied_count: number;
}

export interface CategoryCreate {
  name: string;
  kind: CategoryKind;
  parent_id?: number | null;
  /** Expense only. Left out, a subcategory follows its parent. */
  fund_key?: string | null;
}

export interface CategoryUpdate {
  name?: string;
  fund_key?: string;
}

// --- imports ------------------------------------------------------------------------

export interface ImportFile {
  id: number;
  filename: string;
  source_type: string;
  status: ImportStatus;
  error: string | null;
  row_count: number;
  duplicate_count: number;
  account_id: number | null;
  needs_review: boolean;
  created_at: string;
  needs_mapping: boolean;
  confidence: number | null;
  skipped_count: number;
  /** The parts of `skipped_count` the parser can explain: no readable date, no amount. */
  skipped_date_count?: number;
  skipped_amount_count?: number;
  /** Rows left out because their date is more than a year ahead. */
  future_count?: number;
}

export interface ImportUploadResult extends ImportFile {
  duplicate: boolean;
}

export interface ColumnMapping {
  header_row: number | null;
  date_column: number;
  description_column: number;
  amount_column: number | null;
  debit_column: number | null;
  credit_column: number | null;
  direction_column: number | null;
  day_first: boolean;
  negate_amount: boolean;
}

export interface MappingPreview {
  import_id: number;
  columns: string[];
  rows: string[][];
  mapping: ColumnMapping | null;
  confidence: number;
  /** The date column holds dates in two orders; one of them will be left out. */
  mixed_date_order?: boolean;
}

export interface MappingConfirm {
  mapping: ColumnMapping;
  account_id?: number | null;
  remember: boolean;
}

// --- strategies and funds -----------------------------------------------------------

export interface Fund {
  id: number;
  key: string;
  name: string;
  /** Basis points. */
  percent: number;
  color: string | null;
  icon: string | null;
  sort_order: number;
  carry_over: boolean;
}

/** A change that waits for a coming month. Not a version yet, so it has no id. */
export interface ScheduledStrategy {
  name: string;
  template_key: string | null;
  /** First day of the month it starts in. */
  effective_from: string;
  is_modified: boolean;
  funds: Array<Omit<Fund, "id" | "sort_order">>;
}

export interface Strategy {
  id: number;
  name: string;
  template_key: string | null;
  effective_from: string;
  is_active: boolean;
  is_modified: boolean;
  funds: Fund[];
  /** The first version of the book: its date is the seed date, not a month to show. */
  since_start?: boolean;
  /** On the active strategy: the change that waits for its month, if any. */
  scheduled?: ScheduledStrategy | null;
}

export interface FundInput {
  key?: string | null;
  name: string;
  percent: number;
  color?: string | null;
  icon?: string | null;
  carry_over: boolean;
}

export interface StrategyCreate {
  name?: string | null;
  template_key?: string | null;
  effective_from?: string | null;
  funds?: FundInput[] | null;
  category_fund_map?: Record<string, string> | null;
}

export interface TemplateFund {
  key: string;
  name: string;
  percent: number;
  color: string;
  icon: string;
}

export interface StrategyTemplate {
  key: string;
  name: string;
  is_default: boolean;
  funds: TemplateFund[];
}

export interface FundMonth {
  key: string;
  name: string;
  color: string | null;
  icon: string | null;
  sort_order: number;
  carry_over: boolean;
  planned_percent: number;
  actual_percent: number | null;
  carry_in: number;
  allocated: number;
  used: number;
  used_emergency: number;
  remaining: number;
  percent_used: number | null;
  is_negative: boolean;
}

export interface StrategyBrief {
  id: number;
  name: string;
  template_key: string | null;
  effective_from: string;
  is_modified: boolean;
}

export interface FundSummary {
  month: string;
  strategy: StrategyBrief | null;
  funds: FundMonth[];
  total_allocated: number;
  total_used: number;
}

export interface AllocationShare {
  fund_key: string;
  fund_name: string;
  amount: number;
}

export interface IncomeAllocation {
  transaction_id: number;
  date: string;
  description: string;
  amount: number;
  is_override: boolean;
  allocations: AllocationShare[];
}

export interface AllocationLedger {
  month: string;
  strategy: StrategyBrief | null;
  incomes: IncomeAllocation[];
  funds: FundMonth[];
}

// --- plans and reminders ------------------------------------------------------------

export type PlanBadge = "sesuai_rencana" | "tertinggal" | "tercapai";

export interface LifePlan {
  id: number;
  name: string;
  target_amount: number;
  target_date: string;
  saved_amount: number;
  priority: number;
  status: LifePlanStatus;
  fund_key: string;
  remaining_amount: number;
  months_remaining: number;
  required_monthly: number;
  progress_bp: number;
  badge: PlanBadge | string;
  is_overdue: boolean;
}

export interface FundWarning {
  fund_key: string;
  required_total: number;
  /** The planned share: `fund_percent` of `basis_income`. */
  monthly_allocation: number;
  basis_month: string;
  /** Basis points. */
  fund_percent: number;
  basis_income: number;
}

export interface LifePlanList {
  items: LifePlan[];
  fund_warnings: FundWarning[];
}

export interface PlanMonth {
  month: string;
  planned_cumulative: number;
  contributed: number;
  actual_cumulative: number | null;
  state: "done" | "missed" | "pending" | "upcoming" | string;
}

export interface LifePlanDetail extends LifePlan {
  months: PlanMonth[];
}

export interface LifePlanCreate {
  name: string;
  target_amount: number;
  target_date: string;
  saved_amount?: number;
  priority?: number;
  fund_key: string;
}

export interface LifePlanUpdate {
  name?: string;
  target_amount?: number;
  target_date?: string;
  saved_amount?: number;
  priority?: number;
  status?: LifePlanStatus;
  fund_key?: string;
}

export interface ContributionCreate {
  amount: number;
  date?: string | null;
  description?: string | null;
  account_id?: number | null;
}

export interface Contribution {
  transaction: Transaction;
  plan: LifePlan;
}

export interface Reminder {
  id: number;
  name: string;
  kind: ReminderKind;
  cadence: Cadence;
  expected_amount: number;
  next_due: string;
  state: "overdue" | "due" | "upcoming" | string;
  days_overdue: number;
}

export interface ReminderCreate {
  name: string;
  kind: ReminderKind;
  cadence: Cadence;
  expected_amount: number;
  next_due: string;
}

// --- mood, mascots, settings, dashboard ---------------------------------------------

export interface MoodReason {
  code: string;
  tone: "positive" | "neutral" | "warning" | "support" | string;
  text: string;
}

export interface MoodMascot {
  pack: string;
  name: string;
  asset_url: string;
  mood_asset_url: string;
  avatar_url: string;
  /** The clip that goes with `asset_url`, when the pack has one. */
  animation_url: string | null;
  /** The art has a transparent background. */
  transparent: boolean;
}

export interface Celebration {
  plan_id: number;
  plan_name: string;
  percent: number;
  text: string;
}

export interface MoodState {
  date: string;
  mood: Mood;
  kenyang: number;
  disiplin: number;
  streak: number;
  days_without_record: number;
  recorded_today: boolean;
  checkin: CheckinKind | null;
  expression: string;
  message: string;
  reasons: MoodReason[];
  support: string | null;
  mascot: MoodMascot | null;
  celebrations: Celebration[];
}

export interface CheckinResult {
  checkin: { date: string; kind: CheckinKind };
  mood: MoodState;
}

/** One place where the character appears (the catalog is `services/mascots.py`). */
export interface MascotSlot {
  key: string;
  /** The slot that stands in when the pack brings nothing for this one. */
  fallback: string | null;
  /** Whether the app plays an animation in this place. */
  animated: boolean;
  /** The pack declares a picture / an animation for this very key. */
  has_image: boolean;
  has_animation: boolean;
  /** The key whose picture is shown here. */
  source: string;
}

export interface MascotPack {
  id: string;
  name: string;
  author: string;
  description: string;
  version: string;
  active: boolean;
  transparent: boolean;
  /** Slot key -> picture URL, fallbacks applied. */
  assets: Record<string, string>;
  /** Slot key -> clip URL, only for the slots that show an animation. */
  animations: Record<string, string>;
  declared: string[];
  slots: MascotSlot[];
}

export interface MascotList {
  active: string | null;
  packs: MascotPack[];
}

export interface MoodThresholds {
  sedih_days: number;
  marah_days: number;
  disiplin_sedih: number;
  disiplin_marah: number;
}

export interface Settings {
  mood: MoodThresholds;
  mascot_pack: string;
  ai: { provider: string; model: string; enabled: boolean };
  data_dir: string;
  statements_dir: string;
  port: number;
}

export interface SettingsUpdate {
  mood?: Partial<MoodThresholds>;
  mascot_pack?: string;
}

export type AddonStatus = "available" | "link" | "soon";

/** One optional extra of `content/addons.json` (`services/addons.py`). */
export interface Addon {
  key: string;
  group: string;
  status: AddonStatus;
  /** Internal page of an `available` entry. */
  route: string | null;
  /** Outside address of a `link` entry, else empty. */
  url: string;
  partner: string;
  note: string;
}

export interface TipLink {
  platform: string;
  label: string;
  description: string;
  url: string;
}

export interface MonthTotals {
  pemasukan: number;
  pengeluaran: number;
  setoran: number;
  sisa: number;
  transaction_count: number;
  /** The `pengeluaran` rows of the month only. */
  expense_count: number;
}

export interface Dashboard {
  month: string;
  today: string;
  totals: MonthTotals;
  funds: FundSummary;
  plans: LifePlan[];
  fund_warnings: FundWarning[];
  reminders: { due: Reminder[] };
  mood: MoodState;
}

export interface Health {
  status: "ok";
  app: string;
  version: string;
  ai_provider: string;
  frontend_built: boolean;
}
