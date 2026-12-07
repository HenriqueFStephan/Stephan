export interface StudioApiBlock {
  type: 'text' | 'image';
  text?: string;
  name?: string;
  mime?: string;
  data_base64?: string;
}

export interface StudioIssuePayload {
  title: string;
  blocks: StudioApiBlock[];
}

export interface StudioIssueResponse {
  success: boolean;
  issue_url: string;
  issue_number: number;
  message: string;
}

export interface StudioStatusResponse {
  configured: boolean;
  missing: string[];
}

export interface StudioUnlockResponse {
  success: boolean;
  message: string;
}

export interface ContactPayload {
  name: string;
  organization?: string;
  email: string;
  message: string;
}

export interface ContactResponse {
  success: boolean;
  message: string;
}

export interface CnpjCard {
  legal_name: string;
  trade_name: string;
  cnae: string;
  activity: string;
  phone: string;
  postal_code: string;
  street: string;
  number: string;
  complement: string;
  district: string;
  city: string;
  state: string;
  active: boolean;
}

export interface OrderPayload {
  legal_name: string;
  trade_name: string;
  cnpj: string;
  municipal_registration: string;
  nfe_email: string;
  phone: string;
  postal_code: string;
  street: string;
  number: string;
  complement: string;
  district: string;
  city: string;
  state: string;
  cnae: string;
  activity: string;
  access_email: string;
  password: string;
  accept_contract: boolean;
  privacy_ack: boolean;
  marketing: boolean;
  method: 'pix' | 'boleto' | 'card' | null;
  installments: number;
  summary_ack: boolean;
  plan: 'hse' | 'analise' | null;
  quoted_price_cents: number | null;
}

export interface OrderResponse {
  success: boolean;
  reference: string;
  charged: boolean;
}

export interface CompanyLoginResponse {
  success: boolean;
  passage: string;
  company_slug: string;
  company_name: string;
}

export interface CompanyAccount {
  slug: string;
  name: string;
  username: string;
  email: string;
  held: number;
}

export interface AccountAck {
  success: boolean;
}

export interface ToolDraft {
  place: 'profile' | 'ask';
  index: number;
  demographics: Record<string, string>;
  answers: (number | null)[];
}

export interface ToolAccessResult {
  state: string;
  company_name: string;
  draft: ToolDraft | null;
}

export interface ToolSubmitResult {
  saved: boolean;
}

export interface CompanyAlphaRow {
  id: string;
  alpha: number | null;
  items: number;
  n: number;
  reading: string;
  mean: number | null;
}

export interface CompanyDimensionRow {
  id: string;
  mean: number;
}

export interface CompanySectorRow {
  id: string;
  count: number;
  means: { id: string; mean: number }[];
}

export interface CompanySectionRow {
  id: string;
  invited: number;
  respondents: number;
}

export interface CompanyDayRow {
  day: string;
  count: number;
}

export interface CompanyBandRow {
  id: string;
  urgent: number;
  improve: number;
  good: number;
  maintain: number;
}

export interface SectionCount {
  name: string;
  contacts: number;
}

/** Something to check in a placed file. value is a number, an email or a section name. */
export interface FileIssue {
  code: string;
  value: string;
  sections: string[];
  count: number;
}

export interface FileReport {
  sections?: SectionCount[];
  outside_section?: number;
  issues?: FileIssue[];
}

export interface ListQuote extends FileReport {
  forms: number;
  unit_cents: number;
  total_cents: number;
  provisional: boolean;
  methods: string[];
  ignored_empty: number;
  duplicates_in_file: string[];
  already_invited: string[];
  invalid: string[];
}

export interface FormQuote {
  charge_id: string;
  forms: number;
  unit_cents: number;
  total_cents: number;
  provisional: boolean;
  methods: string[];
  method: string | null;
  charged: boolean;
}

export interface InvitationUploadResult extends FileReport {
  round_label: string;
  accepted: number;
  ignored_empty: number;
  duplicates_in_file: string[];
  already_invited: string[];
  invalid: string[];
  not_sent: string[];
  not_configured: string[];
  quote: FormQuote;
}

export interface ScheduledSend {
  video_at: string | null;
  form_at: string;
  people: number;
}

/** The three steps of a round, in the order they go out. */
export type SendStep = 'video' | 'form' | 'reminder';

/** Where one step stands in the open round. Counts of people and times, never addresses. */
export interface StepState {
  /** Planned and not yet sent. */
  waiting: number;
  sent: number;
  /** No time chosen yet. */
  unplanned: number;
  /** The people a plan would take now: the form needs a video time, the reminder a form time. */
  ready: number;
  /** The earliest time still waiting. */
  next_at: string | null;
  /** The first time a plan is accepted, when there is a limit. */
  earliest: string | null;
}

export interface StepStates {
  total: number;
  video: StepState;
  form: StepState;
  reminder: StepState;
}

/** none: nothing priced. pending: a list is not paid. ready: every list is paid or released. */
export interface PaymentState {
  status: 'none' | 'pending' | 'ready';
  forms: number;
  unit_cents: number;
  total_cents: number;
}

export interface InvitationRoster {
  round_label: string;
  invited: number;
  responded_percent: number | null;
  waiting_percent: number | null;
  unsent: string[];
  held?: number;
  scheduled?: ScheduledSend[];
  video_ready?: boolean;
  payment?: PaymentState;
  steps?: StepStates;
}

export interface StepRequest {
  step: SendStep;
  mode: 'now' | 'schedule';
  /** ISO time with its offset. Needed for schedule. */
  at?: string;
}

export interface StepResult {
  step: SendStep;
  people: number;
  at: string;
  immediate: boolean;
}

export interface StepCancelResult {
  step: SendStep;
  people: number;
}

export interface SendFormsRequest {
  /** form_now sends the form alone, right away. Only the admin routes accept it. */
  mode: 'now' | 'schedule' | 'form_now';
  video_at?: string;
  form_at?: string;
}

export interface SendFormsResult {
  people: number;
  video_at: string | null;
  form_at: string;
  immediate: boolean;
}

export interface InvitationRetryResult {
  sent: number;
  not_sent: string[];
}

/** The round that was closed (null when none was open) and the one that is open now. */
export interface RoundClosed {
  closed_label: string | null;
  opened_label: string;
}

export interface CompanyRoundRow {
  label: string;
  opened_on: string;
  closed_on: string | null;
  invited: number;
  responded_percent: number | null;
  waiting_percent: number | null;
  latest_response_on: string | null;
  /** People who opened the link and chose not to take part. Counted as answered in the percentages. */
  declined?: number;
}

export interface CompanyOverview {
  source: string;
  company_id: string;
  respondent_count: number;
  first_response_on: string | null;
  latest_response_on: string | null;
  alpha: CompanyAlphaRow[];
  dimensions: CompanyDimensionRow[];
  sectors: CompanySectorRow[];
  days: CompanyDayRow[];
  bands: CompanyBandRow[];
  /** The section the figures were cut with when exactly one is picked. null otherwise. */
  section?: string | null;
  /** Every section the figures pool. Empty for the whole company. */
  selected_sections?: string[];
  /** Every section of the round. Empty when the company gave none. */
  sections?: CompanySectionRow[];
}

export interface ApiStatus {
  status: string;
  version: string;
  environment: string;
  smtp_configured: boolean;
  studio_configured: boolean;
  whatsapp_configured: boolean;
}
