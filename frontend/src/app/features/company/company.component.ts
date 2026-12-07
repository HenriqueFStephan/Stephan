import { CommonModule } from '@angular/common';
import { HttpErrorResponse, HttpResponse } from '@angular/common/http';
import { Component, HostListener, OnDestroy, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DomSanitizer, SafeUrl } from '@angular/platform-browser';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { I18nService, TranslatePipe } from '../../core/i18n';
import {
  CompanyAccount,
  CompanyAlphaRow,
  CompanyBandRow,
  CompanyOverview,
  CompanyRoundRow,
  CompanySectorRow,
  FileIssue,
  InvitationRoster,
  InvitationUploadResult,
  ListQuote,
  RoundClosed,
  SendFormsRequest,
  SendFormsResult,
  SendStep,
  StepRequest,
  StepState,
} from '../../core/models';
import {
  BAND_COPY,
  Band,
  DIMENSIONS,
  DIMENSION_ORDER,
  DimensionId,
  bandFor,
  barWidth,
  formatMean,
} from '../tool/hse-it';

const PASSAGE_KEY = 'stephan-company-passage';
const COMPANY_NAME_KEY = 'stephan-company-name';
const COMPANY_SLUG_KEY = 'stephan-company-slug';

/** The name the server gave the workbook, kept to plain characters. */
function fileNameOf(disposition: string | null): string {
  const match = /filename="?([A-Za-z0-9._-]+\.xlsx)"?/.exec(disposition ?? '');
  return match ? match[1] : 'results.xlsx';
}

interface DayBar {
  x: number;
  y: number;
  width: number;
  height: number;
  count: number;
  label: string;
  showCount: boolean;
}

interface BandPart {
  key: Band;
  count: number;
  share: number;
}

/** What a row of step 2 is doing: not planned, planned for later, on its way, or done. */
export type RowState = 'idle' | 'scheduled' | 'sending' | 'done';

/** The payment methods the payment window lists. Visual only: nothing is charged yet. */
const PAY_METHODS = ['pix', 'pix_automatic', 'boleto', 'credit', 'credit_installments', 'debit'] as const;

/** A moment as the value a datetime-local field takes, in the browser's own zone. */
function localValue(when: Date): string {
  const pad = (value: number) => String(value).padStart(2, '0');
  return (
    `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}` +
    `T${pad(when.getHours())}:${pad(when.getMinutes())}`
  );
}

const DAY_MS = 24 * 3600 * 1000;

@Component({
  selector: 'app-company',
  standalone: true,
  imports: [CommonModule, FormsModule, TranslatePipe, RouterLink],
  templateUrl: './company.component.html',
  styleUrls: ['./company.component.scss'],
})
export class CompanyComponent implements OnInit, OnDestroy {
  readonly bandKeys: Band[] = ['urgent', 'improve', 'good', 'maintain'];
  /** The three rows of step 2, in the order they go out. */
  readonly stepRows = [
    { id: 'video', titleKey: 'company.stepVideoTitle' },
    { id: 'form', titleKey: 'company.stepFormTitle' },
    { id: 'reminder', titleKey: 'company.stepReminderTitle' },
  ] as const;
  readonly payMethods = PAY_METHODS;
  /** Samples for the formats window. They are data, so they are the same in both languages. */
  readonly exampleList = 'email\nana@empresa.com.br\n(19) 99999-0000\nbruno@empresa.com.br';
  readonly exampleDept =
    '[Vendas]\nana@empresa.com.br\n(19) 99999-0000\n[Atendimento]\nbruno@empresa.com.br\ncarla@empresa.com.br';
  readonly exampleJson =
    '{\n  "invitations": [\n    { "email": "ana@empresa.com.br" },\n    { "contato": "(19) 99999-0000" }\n  ]\n}';
  readonly readings = [
    { id: 'dimensions', titleKey: 'company.dimensionsTitle', leadKey: 'company.dimensionsLead' },
    { id: 'bands', titleKey: 'company.bandsTitle', leadKey: 'company.bandsLead' },
    { id: 'sectors', titleKey: 'company.sectorsTitle', leadKey: 'company.sectorsLead' },
  ] as const;
  readonly chartWidth = 640;
  readonly chartHeight = 188;

  phase: 'login' | 'loading' | 'ready' = 'login';
  username = '';
  password = '';
  submitting = false;
  errorKey = '';
  overview: CompanyOverview | null = null;
  companyName = '';
  companySlug = '';
  inviteFile: File | null = null;
  inviteSubmitting = false;
  quoting = false;
  inviteErrorKey = '';
  inviteUnknownColumns = '';
  inviteResult: InvitationUploadResult | null = null;
  preview: ListQuote | null = null;
  unsent: string[] = [];
  retrying = false;
  /** The card has two steps. 1 is the file, 2 is the video, the form and the reminder. */
  inviteStep: 1 | 2 = 1;
  /** Once the company has moved between the steps itself, a fresh roster no longer moves it. */
  private stepChosen = false;
  /** The open round as the server last reported it: payment and where each step stands. */
  roster: InvitationRoster | null = null;
  helpOpen = false;
  payOpen = false;
  /** Admin only: show step 2 as "waiting for payment" without touching any charge. */
  simulatePending = false;
  /** The row of step 2 whose details are open. */
  expandedRow: SendStep | '' = '';
  /** The row whose time picker is open, and the time typed in it. */
  stepOpen: SendStep | '' = '';
  stepAt = '';
  /** The step being saved right now, so one click is one request. */
  stepBusy: SendStep | '' = '';
  stepErrorKey = '';
  stepErrorStep: SendStep | '' = '';
  videoUrl: SafeUrl | null = null;
  videoLoading = false;
  videoFailed = false;
  private videoObjectUrl = '';
  private overlayOpener: HTMLElement | null = null;
  private rosterTimer: ReturnType<typeof setTimeout> | null = null;
  private destroyed = false;
  accounts: CompanyAccount[] | null = null;
  accountsError = false;
  behalfSlug = '';
  behalfAction: '' | 'place' | 'send' | 'form' = '';
  behalfFile: File | null = null;
  behalfSubmitting = false;
  behalfQuoting = false;
  behalfSkip = false;
  behalfPreview: ListQuote | null = null;
  behalfPayMethod = '';
  behalfPayErrorKey = '';
  behalfErrorKey = '';
  behalfUnknownColumns = '';
  behalfResult: InvitationUploadResult | null = null;
  behalfSendMode: 'now' | 'schedule' = 'now';
  behalfSendTogether = true;
  behalfVideoAt = '';
  behalfFormAt = '';
  behalfSending = false;
  behalfSendErrorKey = '';
  behalfSendResult: SendFormsResult | null = null;
  rounds: CompanyRoundRow[] | null = null;
  roundsError = false;
  selectedRound = '';
  statsRound = '';
  /** The sections ticked in the picker. [] is all of them, which is the whole company. */
  selectedSections: string[] = [];
  /** The sections the reading on screen was cut with. [] is the whole company. */
  statsSections: string[] = [];
  sectionMenuOpen = false;
  statsLoading = false;
  statsErrorKey = '';
  /** Which download is running: 'round', 'all', or the slug of the account the admin picked. */
  downloading = '';
  downloadErrorKey = '';
  /** Where the close-the-round question is open: 'own' for the admin's round, or a company slug. */
  closeAsk = '';
  closing = false;
  closeErrorKey = '';
  closeErrorCount = 0;
  closeDone: { scope: string; result: RoundClosed } | null = null;
  private statsRequest = 0;
  alphaOpen = false;
  reading: (typeof this.readings)[number]['id'] = 'dimensions';

  constructor(
    private api: ApiService,
    private i18n: I18nService,
    private sanitizer: DomSanitizer,
  ) {}

  ngOnInit(): void {
    const stored = this.readPassage();
    if (stored) {
      this.companyName = sessionStorage.getItem(COMPANY_NAME_KEY) || '';
      this.companySlug = sessionStorage.getItem(COMPANY_SLUG_KEY) || '';
      this.load(stored);
    }
  }

  ngOnDestroy(): void {
    this.destroyed = true;
    if (this.rosterTimer !== null) {
      clearTimeout(this.rosterTimer);
    }
    this.releaseVideo();
    this.unlockPage();
  }

  toggleLang(): void {
    this.i18n.setLang(this.i18n.lang() === 'pt-BR' ? 'en' : 'pt-BR');
  }

  login(): void {
    const username = this.username.trim();
    const password = this.password.trim();
    if (!username || !password || this.submitting) {
      return;
    }
    this.submitting = true;
    this.errorKey = '';
    this.api.loginCompany(username, password).subscribe({
      next: (response) => {
        this.password = '';
        this.submitting = false;
        this.companyName = response.company_name;
        this.companySlug = response.company_slug;
        sessionStorage.setItem(PASSAGE_KEY, response.passage);
        sessionStorage.setItem(COMPANY_NAME_KEY, response.company_name);
        sessionStorage.setItem(COMPANY_SLUG_KEY, response.company_slug);
        this.load(response.passage);
      },
      error: (err: HttpErrorResponse) => {
        const detail = err.error?.detail;
        const code = detail && typeof detail === 'object' ? String(detail.code ?? '') : '';
        this.submitting = false;
        this.errorKey = code === 'email_unconfirmed'
          ? 'company.unconfirmed'
          : err.status === 0 || err.status === 503
            ? 'company.unreachable'
            : 'company.badLogin';
      },
    });
  }

  logout(): void {
    sessionStorage.removeItem(PASSAGE_KEY);
    sessionStorage.removeItem(COMPANY_NAME_KEY);
    sessionStorage.removeItem(COMPANY_SLUG_KEY);
    this.companyName = '';
    this.companySlug = '';
    this.overview = null;
    this.password = '';
    this.errorKey = '';
    this.inviteFile = null;
    this.inviteResult = null;
    this.preview = null;
    this.quoting = false;
    this.unsent = [];
    this.retrying = false;
    this.resetSteps();
    this.accounts = null;
    this.accountsError = false;
    this.closeBehalf();
    this.inviteErrorKey = '';
    this.inviteUnknownColumns = '';
    this.rounds = null;
    this.roundsError = false;
    this.selectedRound = '';
    this.statsRound = '';
    this.selectedSections = [];
    this.statsSections = [];
    this.statsLoading = false;
    this.statsErrorKey = '';
    this.downloading = '';
    this.downloadErrorKey = '';
    this.closeAsk = '';
    this.closing = false;
    this.closeErrorKey = '';
    this.closeDone = null;
    this.alphaOpen = false;
    this.phase = 'login';
  }

  canSkip(): boolean {
    return this.companySlug === 'internal';
  }

  isAdmin(): boolean {
    return this.companySlug === 'internal';
  }

  openBehalf(account: CompanyAccount, action: 'place' | 'send' | 'form'): void {
    if (this.behalfSlug === account.slug && this.behalfAction === action) {
      this.closeBehalf();
      return;
    }
    const slug = account.slug;
    this.closeBehalf();
    this.behalfSlug = slug;
    this.behalfAction = action;
  }

  closeBehalf(): void {
    this.behalfSlug = '';
    this.behalfAction = '';
    this.behalfFile = null;
    this.behalfSubmitting = false;
    this.behalfQuoting = false;
    this.behalfSkip = false;
    this.behalfPreview = null;
    this.behalfPayMethod = '';
    this.behalfPayErrorKey = '';
    this.behalfErrorKey = '';
    this.behalfUnknownColumns = '';
    this.behalfResult = null;
    this.behalfSendMode = 'now';
    this.behalfSendTogether = true;
    this.behalfVideoAt = '';
    this.behalfFormAt = '';
    this.behalfSending = false;
    this.behalfSendErrorKey = '';
    this.behalfSendResult = null;
  }

  onBehalfFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.behalfFile = input.files && input.files.length ? input.files[0] : null;
    this.behalfResult = null;
    this.behalfPreview = null;
    this.behalfPayMethod = '';
    this.behalfPayErrorKey = '';
    this.behalfErrorKey = '';
    this.behalfUnknownColumns = '';
    if (this.behalfFile) {
      this.quoteBehalf();
    }
  }

  quoteBehalf(): void {
    const passage = this.readPassage();
    const file = this.behalfFile;
    const slug = this.behalfSlug;
    if (!passage || !file || !slug) {
      return;
    }
    this.behalfQuoting = true;
    this.behalfErrorKey = '';
    this.behalfUnknownColumns = '';
    this.api.quoteCompanyAccountInvitations(passage, slug, file).subscribe({
      next: (preview) => {
        if (this.behalfFile !== file || this.behalfSlug !== slug) {
          return;
        }
        this.behalfQuoting = false;
        this.behalfPreview = preview;
      },
      error: (err: HttpErrorResponse) => {
        if (this.behalfFile !== file || this.behalfSlug !== slug) {
          return;
        }
        this.behalfQuoting = false;
        this.behalfPreview = null;
        this.applyBehalfError(err);
      },
    });
  }

  releaseBehalf(input: HTMLInputElement, skip: boolean): void {
    const passage = this.readPassage();
    const file = this.behalfFile;
    const slug = this.behalfSlug;
    if (!passage || !file || !slug || this.behalfSubmitting) {
      return;
    }
    if (!skip) {
      return;
    }
    this.behalfSubmitting = true;
    this.behalfSkip = skip;
    this.behalfErrorKey = '';
    this.behalfUnknownColumns = '';
    this.behalfPayErrorKey = '';
    this.api.uploadCompanyAccountInvitations(passage, slug, file, skip ? '' : this.behalfPayMethod, skip).subscribe({
      next: (result) => {
        this.behalfSubmitting = false;
        this.behalfResult = result;
        this.behalfPreview = null;
        this.behalfPayMethod = '';
        this.behalfFile = null;
        input.value = '';
        this.loadAccounts(passage);
      },
      error: (err: HttpErrorResponse) => {
        this.behalfSubmitting = false;
        this.applyBehalfError(err);
      },
    });
  }

  behalfSendProblem(): string {
    if (this.behalfSendMode === 'now') {
      return '';
    }
    const video = this.parseLocal(this.behalfVideoAt);
    if (video === null) {
      return 'company.sendNeedVideo';
    }
    if (video < Date.now() - 60_000) {
      return 'company.sendPast';
    }
    if (video > Date.now() + 365 * 24 * 3600 * 1000) {
      return 'company.sendTooFar';
    }
    if (this.behalfSendTogether) {
      return '';
    }
    const form = this.parseLocal(this.behalfFormAt);
    if (form === null) {
      return 'company.sendNeedForm';
    }
    if (form < video) {
      return 'company.sendFormBefore';
    }
    if (form > Date.now() + 365 * 24 * 3600 * 1000) {
      return 'company.sendTooFar';
    }
    return '';
  }

  confirmBehalfSend(): void {
    const passage = this.readPassage();
    const slug = this.behalfSlug;
    const problem = this.behalfSendProblem();
    if (!passage || !slug || this.behalfSending) {
      return;
    }
    if (problem) {
      this.behalfSendErrorKey = problem;
      return;
    }
    const request: SendFormsRequest =
      this.behalfSendMode === 'now'
        ? { mode: 'now' as const }
        : {
            mode: 'schedule' as const,
            video_at: new Date(this.behalfVideoAt).toISOString(),
            form_at: new Date(this.behalfSendTogether ? this.behalfVideoAt : this.behalfFormAt).toISOString(),
          };
    this.submitBehalfSend(passage, slug, request);
  }

  /** The admin's form-only send: the form goes out now and no video goes before it. */
  confirmBehalfFormOnly(): void {
    const passage = this.readPassage();
    const slug = this.behalfSlug;
    if (!passage || !slug || this.behalfSending) {
      return;
    }
    this.submitBehalfSend(passage, slug, { mode: 'form_now' });
  }

  private submitBehalfSend(passage: string, slug: string, request: SendFormsRequest): void {
    this.behalfSending = true;
    this.behalfSendErrorKey = '';
    this.api.sendCompanyAccountInvitations(passage, slug, request).subscribe({
      next: (result) => {
        this.behalfSending = false;
        this.behalfSendResult = result;
        this.behalfVideoAt = '';
        this.behalfFormAt = '';
        this.loadAccounts(passage);
      },
      error: (err: HttpErrorResponse) => {
        this.behalfSending = false;
        if (err.status === 401) {
          this.logout();
          return;
        }
        const detail = err.error && err.error.detail;
        const code = detail && typeof detail === 'object' ? String(detail.code ?? '') : '';
        this.behalfSendErrorKey = code === 'company_not_found' ? 'company.accountsMissing' : this.stepErrorFor(code);
        if (code === 'no_open_round') {
          this.behalfSendErrorKey = 'company.accountsNoRound';
        }
        if (code === 'nothing_to_send') {
          this.loadAccounts(passage);
        }
      },
    });
  }

  onInviteFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.inviteFile = input.files && input.files.length ? input.files[0] : null;
    this.inviteResult = null;
    this.preview = null;
    this.inviteErrorKey = '';
    this.inviteUnknownColumns = '';
    if (this.inviteFile) {
      this.quoteInvites();
    }
  }

  quoteInvites(): void {
    const passage = this.readPassage();
    const file = this.inviteFile;
    if (!passage || !file) {
      return;
    }
    this.quoting = true;
    this.inviteErrorKey = '';
    this.inviteUnknownColumns = '';
    this.api.quoteCompanyInvitations(passage, file).subscribe({
      next: (preview) => {
        if (this.inviteFile !== file) {
          return;
        }
        this.quoting = false;
        this.preview = preview;
      },
      error: (err: HttpErrorResponse) => {
        if (this.inviteFile !== file) {
          return;
        }
        this.quoting = false;
        this.preview = null;
        this.applyInviteError(err);
      },
    });
  }

  /**
   * Step 1's "Salvar lista". It only stores the people: nothing is sent and nothing is paid here.
   * The internal account's own lists are released without a charge, which is what makes its
   * payment green. Every other company's list waits for payment in step 2.
   */
  saveInvites(input: HTMLInputElement): void {
    const passage = this.readPassage();
    const file = this.inviteFile;
    if (!passage || !file || this.inviteSubmitting || !this.preview || this.preview.forms < 1) {
      return;
    }
    this.inviteSubmitting = true;
    this.inviteErrorKey = '';
    this.inviteUnknownColumns = '';
    this.api.uploadCompanyInvitations(passage, file, '', this.canSkip()).subscribe({
      next: (result) => {
        this.inviteSubmitting = false;
        this.inviteResult = result;
        this.preview = null;
        this.inviteFile = null;
        input.value = '';
        this.refreshRounds(passage);
        this.refreshUnsent(passage, true);
      },
      error: (err: HttpErrorResponse) => {
        this.inviteSubmitting = false;
        this.applyInviteError(err);
      },
    });
  }

  money(cents: number): string {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(cents / 100);
  }

  private applyInviteError(err: HttpErrorResponse): void {
    const detail = err.error && err.error.detail;
    const code = detail && typeof detail === 'object' ? detail.code : '';
    if (code === 'unknown_columns' || code === 'bad_section') {
      this.inviteErrorKey = code === 'bad_section' ? 'company.inviteBadSection' : 'company.inviteUnknown';
      const columns = Array.isArray(detail.columns) ? detail.columns : [];
      this.inviteUnknownColumns = columns.join(', ');
    } else if (code === 'mail_not_configured') {
      this.inviteErrorKey = 'company.inviteMail';
    } else if (code === 'whatsapp_not_configured') {
      this.inviteErrorKey = 'company.inviteWhatsapp';
    } else if (code === 'channels_not_configured') {
      this.inviteErrorKey = 'company.inviteChannels';
    } else if (code === 'mail_failed') {
      this.inviteErrorKey = 'company.inviteMailFailed';
    } else if (code === 'whatsapp_failed') {
      this.inviteErrorKey = 'company.inviteWhatsappFailed';
    } else if (code === 'database_unavailable' || err.status === 0 || err.status === 503) {
      this.inviteErrorKey = 'company.inviteUnreachable';
    } else {
      this.inviteErrorKey = 'company.inviteBadFile';
    }
  }

  // ---------------------------------------------------------------- step 1 / step 2

  /** The people in the open round and how many of them are still waiting on a send. */
  get peopleCount(): number {
    return this.roster?.steps?.total ?? 0;
  }

  get hasList(): boolean {
    return this.peopleCount > 0;
  }

  /** The payment is green: the internal account, or a charge marked as paid. */
  get payReady(): boolean {
    // The internal account can pretend the payment is still open. It changes only this page.
    if (this.isAdmin() && this.simulatePending) {
      return false;
    }
    return this.roster?.payment?.status === 'ready';
  }

  /** The open list's price, shown in the payment window. */
  get payQuote(): { forms: number; unit_cents: number; total_cents: number } | null {
    const payment = this.roster?.payment;
    if (!payment || !payment.forms) {
      return null;
    }
    return { forms: payment.forms, unit_cents: payment.unit_cents, total_cents: payment.total_cents };
  }

  goToStep(step: 1 | 2): void {
    this.stepChosen = true;
    this.inviteStep = step;
  }

  /** What each row of step 2 shows, drawn from the server's counts. */
  stateOf(step: SendStep): StepState | null {
    return this.roster?.steps?.[step] ?? null;
  }

  rowState(step: SendStep): RowState {
    const state = this.stateOf(step);
    if (!state) {
      return 'idle';
    }
    if (state.waiting > 0) {
      const due = state.next_at ? new Date(state.next_at).getTime() : 0;
      return due > Date.now() ? 'scheduled' : 'sending';
    }
    if (state.sent > 0 && state.unplanned === 0) {
      return 'done';
    }
    return 'idle';
  }

  /** The line under a row's title: not sent, scheduled for a time, sending, or sent. */
  rowLine(step: SendStep): string {
    const state = this.stateOf(step);
    const kind = this.rowState(step);
    if (!state || kind === 'idle') {
      return state && state.sent > 0
        ? this.i18n.t('company.stepStatePartial', { sent: state.sent, rest: state.unplanned })
        : this.i18n.t('company.stepStateIdle');
    }
    if (kind === 'scheduled') {
      return this.i18n.t('company.stepStateScheduled', { when: this.stamp(state.next_at) });
    }
    if (kind === 'sending') {
      return this.i18n.t('company.stepStateSending');
    }
    return this.i18n.t('company.stepStateDone', { count: state.sent });
  }

  /**
   * Why a row cannot be sent yet, as a translation key, or an empty string when it can.
   * The server enforces the same rules; this only spares the click.
   */
  rowBlock(step: SendStep): string {
    if (!this.payReady) {
      return 'company.stepNeedPayment';
    }
    const state = this.stateOf(step);
    // Planning the form needs the video planned; the reminder needs the form planned.
    if (state && state.unplanned > 0 && state.ready === 0) {
      if (step === 'form') {
        return 'company.stepNeedVideo';
      }
      if (step === 'reminder') {
        return 'company.stepNeedForm';
      }
    }
    return '';
  }

  /** Whether the row is still waiting on an earlier step, not on payment. */
  orderBlock(step: SendStep): boolean {
    const key = this.rowBlock(step);
    return key === 'company.stepNeedVideo' || key === 'company.stepNeedForm';
  }

  /** A row offers "send now" and "schedule" only while it has someone left to send to. */
  rowCanAct(step: SendStep): boolean {
    const state = this.stateOf(step);
    return !!state && state.unplanned > 0 && !this.rowBlock(step) && !this.stepBusy;
  }

  rowCanCancel(step: SendStep): boolean {
    return this.rowState(step) === 'scheduled' && this.payReady && !this.stepBusy;
  }

  /** The earliest moment the server will take for a row, as a picker value. */
  stepMin(step: SendStep): string {
    const earliest = this.stateOf(step)?.earliest;
    const floor = earliest ? new Date(earliest).getTime() : 0;
    return localValue(new Date(Math.max(Date.now(), floor)));
  }

  /** The hint a row shows while it waits on its own earlier step's time. */
  rowHint(step: SendStep): string {
    const earliest = this.stateOf(step)?.earliest;
    if (!earliest || this.orderBlock(step)) {
      return '';
    }
    if (step === 'form') {
      return this.i18n.t('company.stepFormAfterVideo', { when: this.stamp(earliest) });
    }
    if (step === 'reminder') {
      return this.i18n.t('company.stepReminderAfter', { when: this.stamp(earliest) });
    }
    return '';
  }

  toggleRow(step: SendStep): void {
    this.expandedRow = this.expandedRow === step ? '' : step;
    if (this.expandedRow === 'video') {
      this.loadVideo();
    }
  }

  /** "Programar envio" opens the time picker under the row. */
  openSchedule(step: SendStep): void {
    if (!this.rowCanAct(step)) {
      return;
    }
    this.stepOpen = step;
    this.stepAt = this.stepMin(step);
    this.stepErrorKey = '';
    this.stepErrorStep = '';
    this.expandedRow = step;
    if (step === 'video') {
      this.loadVideo();
    }
  }

  closeSchedule(): void {
    this.stepOpen = '';
    this.stepAt = '';
  }

  sendStepNow(step: SendStep): void {
    if (!this.rowCanAct(step)) {
      return;
    }
    this.runStep(step, { step, mode: 'now' });
  }

  confirmSchedule(step: SendStep): void {
    if (!this.rowCanAct(step)) {
      return;
    }
    const when = this.parseLocal(this.stepAt);
    if (when === null) {
      this.failStep(step, 'company.stepNeedTime');
      return;
    }
    // A minute of slack: the field has no seconds, so "now" is already a little in the past.
    if (when < Date.now() - 60_000) {
      this.failStep(step, 'company.sendPast');
      return;
    }
    if (when > Date.now() + 365 * DAY_MS) {
      this.failStep(step, 'company.sendTooFar');
      return;
    }
    const earliest = this.stateOf(step)?.earliest;
    if (earliest && when < new Date(earliest).getTime() - 60_000) {
      this.failStep(step, step === 'form' ? 'company.sendFormBefore' : 'company.stepTooSoon');
      return;
    }
    this.runStep(step, { step, mode: 'schedule', at: new Date(this.stepAt).toISOString() });
  }

  private failStep(step: SendStep, key: string): void {
    this.stepErrorStep = step;
    this.stepErrorKey = key;
  }

  private runStep(step: SendStep, request: StepRequest): void {
    const passage = this.readPassage();
    if (!passage || this.stepBusy) {
      return;
    }
    this.stepBusy = step;
    this.stepErrorKey = '';
    this.stepErrorStep = '';
    this.api.planCompanyStep(passage, request).subscribe({
      next: () => {
        this.stepBusy = '';
        this.closeSchedule();
        this.refreshUnsent(passage);
      },
      error: (err: HttpErrorResponse) => this.onStepError(step, err, passage),
    });
  }

  cancelStep(step: SendStep): void {
    const passage = this.readPassage();
    if (!passage || this.stepBusy || !this.rowCanCancel(step)) {
      return;
    }
    this.stepBusy = step;
    this.stepErrorKey = '';
    this.stepErrorStep = '';
    this.api.cancelCompanyStep(passage, step).subscribe({
      next: () => {
        this.stepBusy = '';
        this.refreshUnsent(passage);
      },
      error: (err: HttpErrorResponse) => this.onStepError(step, err, passage),
    });
  }

  private onStepError(step: SendStep, err: HttpErrorResponse, passage: string): void {
    this.stepBusy = '';
    if (err.status === 401) {
      this.logout();
      return;
    }
    const detail = err.error && err.error.detail;
    const code = detail && typeof detail === 'object' ? String(detail.code ?? '') : '';
    this.stepErrorStep = step;
    this.stepErrorKey = this.stepErrorFor(code);
    if (code === 'nothing_to_send' || code === 'payment_pending' || code === 'later_step_planned') {
      this.refreshUnsent(passage);
    }
  }

  private stepErrorFor(code: string): string {
    switch (code) {
      case 'payment_pending':
        return 'company.stepPaymentPending';
      case 'video_first':
        return 'company.stepNeedVideo';
      case 'form_first':
        return 'company.stepNeedForm';
      case 'form_before_video':
        return 'company.sendFormBefore';
      case 'too_soon':
        return 'company.stepTooSoon';
      case 'too_far':
        return 'company.sendTooFar';
      case 'later_step_planned':
        return 'company.stepLaterPlanned';
      case 'nothing_to_send':
        return 'company.sendNothing';
      case 'video_not_configured':
        return 'company.sendNoVideo';
      case 'mail_not_configured':
        return 'company.inviteMail';
      case 'whatsapp_not_configured':
        return 'company.inviteWhatsapp';
      case 'channels_not_configured':
        return 'company.inviteChannels';
      case 'database_unavailable':
        return 'company.inviteUnreachable';
      default:
        return 'company.sendFailed';
    }
  }

  // ---------------------------------------------------------------- overlays

  /** Open a window over the page. Focus moves into it and comes back to the opener on close. */
  openHelp(event?: Event): void {
    this.rememberOpener(event);
    this.helpOpen = true;
    this.lockPage();
    this.focusOverlay();
  }

  openPay(event?: Event): void {
    this.rememberOpener(event);
    this.payOpen = true;
    this.lockPage();
    this.focusOverlay();
  }

  closeOverlay(): void {
    this.helpOpen = false;
    this.payOpen = false;
    this.unlockPage();
    const opener = this.overlayOpener;
    this.overlayOpener = null;
    if (opener && typeof opener.focus === 'function') {
      setTimeout(() => opener.focus());
    }
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.helpOpen || this.payOpen) {
      this.closeOverlay();
    }
  }

  private rememberOpener(event?: Event): void {
    const target = event?.currentTarget;
    this.overlayOpener = target instanceof HTMLElement ? target : null;
  }

  private focusOverlay(): void {
    setTimeout(() => {
      const close = document.querySelector<HTMLElement>('.overlay__close');
      if (close) {
        close.focus();
      }
    });
  }

  private lockPage(): void {
    document.body.style.overflow = 'hidden';
  }

  private unlockPage(): void {
    document.body.style.overflow = '';
  }

  // ---------------------------------------------------------------- the tutorial video

  /** The video sits behind the company's session, so it comes through the API as a blob. */
  private loadVideo(): void {
    const passage = this.readPassage();
    if (!passage || this.videoUrl || this.videoLoading) {
      return;
    }
    this.videoLoading = true;
    this.videoFailed = false;
    this.api.getTutorialVideo(passage).subscribe({
      next: (blob) => {
        this.videoLoading = false;
        if (this.destroyed) {
          return;
        }
        this.videoObjectUrl = URL.createObjectURL(blob);
        this.videoUrl = this.sanitizer.bypassSecurityTrustUrl(this.videoObjectUrl);
      },
      error: () => {
        this.videoLoading = false;
        this.videoFailed = true;
      },
    });
  }

  private releaseVideo(): void {
    if (this.videoObjectUrl) {
      URL.revokeObjectURL(this.videoObjectUrl);
    }
    this.videoObjectUrl = '';
    this.videoUrl = null;
  }

  private resetSteps(): void {
    if (this.rosterTimer !== null) {
      clearTimeout(this.rosterTimer);
      this.rosterTimer = null;
    }
    this.roster = null;
    this.inviteStep = 1;
    this.stepChosen = false;
    this.simulatePending = false;
    this.helpOpen = false;
    this.payOpen = false;
    this.unlockPage();
    this.expandedRow = '';
    this.stepOpen = '';
    this.stepAt = '';
    this.stepBusy = '';
    this.stepErrorKey = '';
    this.stepErrorStep = '';
    this.videoLoading = false;
    this.videoFailed = false;
    this.releaseVideo();
  }

  /** The earliest value a time field accepts: now, in the browser's own zone. */
  minLocal(): string {
    return localValue(new Date());
  }

  /** A moment as day/month/year hour:minute, in the browser's own time zone. */
  stamp(iso: string | null): string {
    if (!iso) {
      return '-';
    }
    const when = new Date(iso);
    if (Number.isNaN(when.getTime())) {
      return '-';
    }
    const pad = (value: number) => String(value).padStart(2, '0');
    return (
      `${pad(when.getDate())}/${pad(when.getMonth() + 1)}/${when.getFullYear()} ` +
      `${pad(when.getHours())}:${pad(when.getMinutes())}`
    );
  }

  private parseLocal(value: string): number | null {
    if (!value) {
      return null;
    }
    const time = new Date(value).getTime();
    return Number.isNaN(time) ? null : time;
  }

  retryUnsent(): void {
    const passage = this.readPassage();
    if (!passage || this.retrying || !this.unsent.length) {
      return;
    }
    this.retrying = true;
    this.inviteErrorKey = '';
    this.api.retryCompanyInvitations(passage).subscribe({
      next: () => {
        this.retrying = false;
        this.refreshUnsent(passage);
      },
      error: (err: HttpErrorResponse) => {
        this.retrying = false;
        const detail = err.error && err.error.detail;
        const code = detail && typeof detail === 'object' ? detail.code : '';
        if (code === 'mail_not_configured') {
          this.inviteErrorKey = 'company.inviteMail';
        } else if (code === 'whatsapp_not_configured') {
          this.inviteErrorKey = 'company.inviteWhatsapp';
        } else if (code === 'channels_not_configured') {
          this.inviteErrorKey = 'company.inviteChannels';
        } else {
          this.inviteErrorKey = 'company.inviteUnreachable';
        }
      },
    });
  }

  companyLabel(): string {
    if (this.companyName) {
      return this.companyName;
    }
    if (this.overview?.company_id === 'demo') {
      return this.i18n.t('company.demoName');
    }
    return this.overview?.company_id ?? '';
  }

  readingLead(): string {
    return this.readings.find((item) => item.id === this.reading)?.leadKey ?? 'company.dimensionsLead';
  }

  scaleName(id: string): string {
    if (id === 'overall') {
      return this.i18n.t('company.alphaOverall');
    }
    const dimension = this.asDimension(id);
    if (!dimension) {
      return id;
    }
    return this.i18n.lang() === 'en' ? DIMENSIONS[dimension].en : DIMENSIONS[dimension].pt;
  }

  dimensionAbout(id: string): string {
    const dimension = this.asDimension(id);
    if (!dimension) {
      return '';
    }
    return this.i18n.lang() === 'en' ? DIMENSIONS[dimension].aboutEn : DIMENSIONS[dimension].aboutPt;
  }

  /** One sentence for a point to check in the file. It carries a number or a section, never a name. */
  issueText(issue: FileIssue): string {
    const base = this.i18n.t(`company.issue.${issue.code}`, { value: issue.value, count: issue.count });
    const showWhere = issue.sections.length > 0 && issue.code !== 'empty_section' && issue.code !== 'repeated_section';
    return showWhere ? `${base} ${this.i18n.t('company.issueIn', { sections: issue.sections.join(', ') })}` : base;
  }

  sectionOptionLabel(row: { id: string; invited: number; respondents: number }): string {
    return this.i18n.t('company.sectionOption', {
      name: row.id,
      answered: row.respondents,
      invited: row.invited,
    });
  }

  sectorName(id: string): string {
    return this.i18n.t(`company.sector.${id}`);
  }

  meanText(value: number | null): string {
    if (value == null) {
      return '—';
    }
    return formatMean(value, this.i18n.lang());
  }

  alphaText(value: number | null): string {
    if (value == null) {
      return '—';
    }
    const text = value.toFixed(3);
    return this.i18n.lang() === 'pt-BR' ? text.replace('.', ',') : text;
  }

  formatIso(iso: string | null): string {
    if (!iso) {
      return '—';
    }
    const [year, month, day] = iso.split('-');
    if (!year || !month || !day) {
      return iso;
    }
    return this.i18n.lang() === 'en' ? `${month}/${day}/${year}` : `${day}/${month}/${year}`;
  }

  fill(mean: number): number {
    return barWidth(mean);
  }

  ticks(id: string): number[] {
    const dimension = this.asDimension(id);
    if (!dimension) {
      return [];
    }
    const copy = DIMENSIONS[dimension];
    return [copy.p20, copy.p50, copy.p80];
  }

  bandOf(id: string, mean: number): Band {
    const dimension = this.asDimension(id);
    return dimension ? bandFor(mean, dimension) : 'improve';
  }

  bandSentence(id: string, mean: number): string {
    return BAND_COPY[this.bandOf(id, mean)][this.i18n.lang()];
  }

  sectorMean(sector: CompanySectorRow, id: string): number {
    return sector.means.find((row) => row.id === id)?.mean ?? 0;
  }

  bandParts(row: CompanyBandRow): BandPart[] {
    const total = row.urgent + row.improve + row.good + row.maintain;
    return this.bandKeys
      .map((key) => ({
        key,
        count: row[key],
        share: total ? (row[key] / total) * 100 : 0,
      }))
      .filter((part) => part.count > 0);
  }

  dayBars(): DayBar[] {
    const days = this.overview?.days ?? [];
    if (!days.length) {
      return [];
    }
    const max = Math.max(...days.map((day) => day.count), 1);
    const inset = 24;
    const slot = (this.chartWidth - inset * 2) / days.length;
    const width = Math.min(28, slot * 0.72);
    const labelEvery = Math.max(1, Math.ceil((days.length * 56) / this.chartWidth));
    return days.map((day, index) => {
      const height = day.count === 0 ? 3 : Math.max(4, (day.count / max) * 108);
      const showLabel = index % labelEvery === 0 || index === days.length - 1;
      return {
        x: inset + index * slot + (slot - width) / 2,
        y: 128 - height,
        width,
        height,
        count: day.count,
        label: showLabel ? this.formatIso(day.day).slice(0, 5) : '',
        showCount: day.count > 0 && slot >= 16,
      };
    });
  }

  daysLabel(): string {
    return (this.overview?.days ?? [])
      .map((day) => `${this.formatIso(day.day)}: ${day.count}`)
      .join(', ');
  }

  overallAlpha(): CompanyAlphaRow | null {
    return this.overview?.alpha[0] ?? null;
  }

  hasMoreAlpha(): boolean {
    return (this.overview?.alpha.length ?? 0) > 1;
  }

  visibleAlpha(): CompanyAlphaRow[] {
    const rows = this.overview?.alpha ?? [];
    return this.alphaOpen ? rows : rows.slice(0, 1);
  }

  shareText(value: number | null): string {
    return value == null ? '—' : `${value}%`;
  }

  onRoundPicked(label: string): void {
    const showing = this.overview != null || this.statsLoading;
    if (!showing || label === this.statsRound) {
      return;
    }
    this.selectedRound = label;
    this.selectedSections = [];
    this.showRoundStats();
  }

  /**
   * Same round, same charts, pooled over the sections that are ticked. Every section ticked is
   * the whole company, so that is sent as no filter. [] is how "all of them" is kept.
   */
  onSectionsPicked(names: string[]): void {
    if (!this.overview) {
      return;
    }
    const all = (this.overview.sections ?? []).map((row) => row.id);
    const wanted = all.filter((id) => names.includes(id));
    const next = wanted.length === 0 || wanted.length === all.length ? [] : wanted;
    if (!this.statsLoading && next.join('\u0000') === this.statsSections.join('\u0000')) {
      this.selectedSections = next;
      return;
    }
    this.selectedSections = next;
    this.showRoundStats(true);
  }

  /** The section ids that count as ticked right now: all of them while nothing narrows the reading. */
  tickedSections(): string[] {
    return this.selectedSections.length
      ? this.selectedSections
      : (this.overview?.sections ?? []).map((row) => row.id);
  }

  isSectionTicked(id: string): boolean {
    return this.selectedSections.length === 0 || this.selectedSections.includes(id);
  }

  allSectionsTicked(): boolean {
    return this.selectedSections.length === 0;
  }

  /** Ticks or unticks one section. The last one ticked stays, so the reading is never empty. */
  toggleSection(id: string): void {
    const ticked = this.tickedSections();
    if (ticked.includes(id)) {
      if (ticked.length === 1) {
        return;
      }
      this.onSectionsPicked(ticked.filter((name) => name !== id));
    } else {
      this.onSectionsPicked([...ticked, id]);
    }
  }

  /** "Select all" ticks every section. Unticking is done one by one. */
  tickEverySection(): void {
    this.onSectionsPicked((this.overview?.sections ?? []).map((row) => row.id));
  }

  /** A click anywhere outside the picker shuts it. A click inside stops before it gets here. */
  @HostListener('document:click')
  onDocumentClick(): void {
    this.sectionMenuOpen = false;
  }

  toggleSectionMenu(): void {
    this.sectionMenuOpen = !this.sectionMenuOpen;
  }

  closeSectionMenu(): void {
    this.sectionMenuOpen = false;
  }

  /** What the closed picker says: every section, the names ticked, or how many of how many. */
  sectionSummary(): string {
    const total = this.overview?.sections?.length ?? 0;
    const ticked = this.tickedSections();
    if (this.allSectionsTicked()) {
      return this.i18n.t('company.sectionsAll', { count: total });
    }
    if (ticked.length <= 2) {
      return ticked.join(', ');
    }
    return this.i18n.t('company.sectionsSome', { count: ticked.length, total });
  }

  /** The label of the round that is open now, or '' when every round is closed. */
  openRoundLabel(): string {
    return this.rounds?.find((round) => !round.closed_on)?.label ?? '';
  }

  /** Opens or shuts the question "close this round and start the next?". 'own' is the admin's round. */
  askClose(scope: string): void {
    if (this.closing) {
      return;
    }
    this.closeDone = null;
    this.closeErrorKey = '';
    this.closeAsk = this.closeAsk === scope ? '' : scope;
  }

  cancelClose(): void {
    if (!this.closing) {
      this.closeAsk = '';
      this.closeErrorKey = '';
    }
  }

  closeDoneText(): string {
    const done = this.closeDone?.result;
    if (!done) {
      return '';
    }
    return this.i18n.t(done.closed_label ? 'company.closeDone' : 'company.closeOpened', {
      closed: done.closed_label ?? '',
      opened: done.opened_label,
    });
  }

  confirmClose(): void {
    const scope = this.closeAsk;
    const passage = this.readPassage();
    if (!scope || !passage || this.closing) {
      return;
    }
    this.closing = true;
    this.closeErrorKey = '';
    const call$ = scope === 'own' ? this.api.closeCompanyRound(passage) : this.api.closeAccountRound(passage, scope);
    call$.subscribe({
      next: (result) => {
        this.closing = false;
        this.closeAsk = '';
        this.closeDone = { scope, result };
        if (scope === 'own') {
          this.afterOwnRoundClosed(passage, result);
        } else {
          this.loadAccounts(passage);
        }
      },
      error: (err: HttpErrorResponse) => {
        this.closing = false;
        if (err.status === 401) {
          this.logout();
          return;
        }
        const detail = err.error && err.error.detail;
        const code = detail && typeof detail === 'object' ? String(detail.code ?? '') : '';
        this.closeErrorCount = detail && typeof detail === 'object' ? Number(detail.count ?? 0) : 0;
        this.closeErrorKey =
          code === 'unsent_invitations'
            ? 'company.closeUnsent'
            : code === 'no_open_round' || code === 'company_not_found'
              ? 'company.closeNone'
              : err.status === 0 || err.status === 503
                ? 'company.unreachable'
                : 'company.closeFailed';
      },
    });
  }

  /** The admin's own round moved on: show the new round, with nothing of the old one left open. */
  private afterOwnRoundClosed(passage: string, result: RoundClosed): void {
    this.statsRequest += 1;
    this.statsLoading = false;
    this.overview = null;
    this.statsRound = '';
    this.selectedSections = [];
    this.statsSections = [];
    this.statsErrorKey = '';
    this.alphaOpen = false;
    this.selectedRound = result.opened_label;
    this.preview = null;
    this.inviteResult = null;
    this.refreshRounds(passage);
    this.refreshUnsent(passage);
  }

  /** The group figures as a workbook: the picked round, or every round in one file. */
  downloadResults(scope: 'round' | 'all'): void {
    const passage = this.readPassage();
    if (!passage || this.downloading || (scope === 'round' && !this.selectedRound)) {
      return;
    }
    this.startDownload(scope);
    this.api
      .downloadCompanyResults(passage, this.i18n.lang(), scope === 'round' ? this.selectedRound : undefined)
      .subscribe(this.downloadObserver());
  }

  /** The internal account: every round of one company. */
  downloadAccountResults(account: CompanyAccount): void {
    const passage = this.readPassage();
    if (!passage || this.downloading) {
      return;
    }
    this.startDownload(account.slug);
    this.api.downloadAccountResults(passage, account.slug, this.i18n.lang()).subscribe(this.downloadObserver());
  }

  private startDownload(what: string): void {
    this.downloading = what;
    this.downloadErrorKey = '';
  }

  private downloadObserver(): { next: (response: HttpResponse<Blob>) => void; error: (err: HttpErrorResponse) => void } {
    return {
      next: (response) => {
        this.downloading = '';
        const blob = response.body;
        if (!blob) {
          this.downloadErrorKey = 'company.downloadFailed';
          return;
        }
        this.saveFile(blob, fileNameOf(response.headers.get('Content-Disposition')));
      },
      error: (err: HttpErrorResponse) => {
        this.downloading = '';
        if (err.status === 401) {
          this.logout();
          return;
        }
        this.downloadErrorKey =
          err.status === 404
            ? 'company.statsMissing'
            : err.status === 0 || err.status === 503
              ? 'company.unreachable'
              : 'company.downloadFailed';
      },
    };
  }

  /** Hands the file to the browser as a normal download. Kept apart so a spec can watch it. */
  protected saveFile(blob: Blob, name: string): void {
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = name;
    link.rel = 'noopener';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  statsVisible(): boolean {
    return this.overview != null && this.statsRound === this.selectedRound;
  }

  hasSections(): boolean {
    return (this.overview?.sections?.length ?? 0) > 0;
  }

  roundOpenedOn(): string {
    const label = this.statsRound || this.selectedRound;
    return this.rounds?.find((round) => round.label === label)?.opened_on ?? '';
  }

  toggleRoundStats(): void {
    if (this.statsVisible() || this.statsLoading) {
      this.statsRequest += 1;
      this.statsLoading = false;
      this.overview = null;
      this.statsRound = '';
      this.selectedSections = [];
      this.statsSections = [];
      this.statsErrorKey = '';
      this.alphaOpen = false;
      return;
    }
    this.selectedSections = [];
    this.showRoundStats();
  }

  showRoundStats(keepReading = false): void {
    const passage = this.readPassage();
    const label = this.selectedRound;
    const sections = [...this.selectedSections];
    if (!passage || !label) {
      return;
    }
    const request = (this.statsRequest += 1);
    this.statsLoading = true;
    this.statsErrorKey = '';
    const reading$ = sections.length
      ? this.api.getCompanyOverview(passage, label, sections)
      : this.api.getCompanyOverview(passage, label);
    reading$.subscribe({
      next: (overview) => {
        if (request !== this.statsRequest) {
          return;
        }
        this.statsLoading = false;
        this.overview = overview;
        this.statsRound = label;
        this.statsSections = sections;
        this.alphaOpen = false;
        if (!keepReading) {
          this.reading = 'dimensions';
        }
      },
      error: (err: HttpErrorResponse) => {
        if (request !== this.statsRequest) {
          return;
        }
        this.statsLoading = false;
        if (err.status === 401) {
          this.logout();
          return;
        }
        const detail = err.error && err.error.detail;
        const code = detail && typeof detail === 'object' ? String(detail.code ?? '') : '';
        if (code === 'unknown_section' && this.overview) {
          // The reading already on the page stays. Only the picker goes back to what it shows.
          this.selectedSections = [...this.statsSections];
          this.statsErrorKey = 'company.sectionMissing';
          return;
        }
        this.overview = null;
        this.statsRound = '';
        this.selectedSections = [];
        this.statsSections = [];
        this.statsErrorKey = err.status === 404 ? 'company.statsMissing' : 'company.unreachable';
      },
    });
  }

  private load(passage: string): void {
    this.phase = 'loading';
    this.api.getCompanyRounds(passage).subscribe({
      next: (rounds) => {
        this.applyRounds(rounds);
        this.refreshUnsent(passage);
        if (this.isAdmin()) {
          this.loadAccounts(passage);
        }
        this.phase = 'ready';
      },
      error: (err: HttpErrorResponse) => {
        if (err.status === 401) {
          sessionStorage.removeItem(PASSAGE_KEY);
          sessionStorage.removeItem(COMPANY_NAME_KEY);
          this.companyName = '';
          this.overview = null;
          this.phase = 'login';
          this.errorKey = '';
          return;
        }
        this.rounds = null;
        this.roundsError = true;
        this.phase = 'ready';
      },
    });
  }

  private refreshRounds(passage: string): void {
    this.api.getCompanyRounds(passage).subscribe({
      next: (rounds) => this.applyRounds(rounds),
      error: (err: HttpErrorResponse) => {
        if (err.status === 401) {
          this.logout();
          return;
        }
        this.rounds = null;
        this.roundsError = true;
      },
    });
  }

  private loadAccounts(passage: string): void {
    this.api.getCompanyAccounts(passage).subscribe({
      next: (rows) => {
        this.accounts = rows;
        this.accountsError = false;
      },
      error: (err: HttpErrorResponse) => {
        if (err.status === 401) {
          this.logout();
          return;
        }
        this.accountsError = true;
      },
    });
  }

  private applyBehalfError(err: HttpErrorResponse): void {
    if (err.status === 401) {
      this.logout();
      return;
    }
    const detail = err.error && err.error.detail;
    const code = detail && typeof detail === 'object' ? detail.code : '';
    if (code === 'unknown_columns' || code === 'bad_section') {
      this.behalfErrorKey = code === 'bad_section' ? 'company.inviteBadSection' : 'company.inviteUnknown';
      const columns = Array.isArray(detail.columns) ? detail.columns : [];
      this.behalfUnknownColumns = columns.join(', ');
    } else if (code === 'payment_required') {
      this.behalfPayErrorKey = 'company.payNeedMethod';
    } else if (code === 'company_not_found') {
      this.behalfErrorKey = 'company.accountsMissing';
    } else if (code === 'no_open_round') {
      this.behalfErrorKey = 'company.accountsNoRound';
    } else if (code === 'mail_not_configured') {
      this.behalfErrorKey = 'company.inviteMail';
    } else if (code === 'whatsapp_not_configured') {
      this.behalfErrorKey = 'company.inviteWhatsapp';
    } else if (code === 'channels_not_configured') {
      this.behalfErrorKey = 'company.inviteChannels';
    } else if (code === 'mail_failed') {
      this.behalfErrorKey = 'company.inviteMailFailed';
    } else if (code === 'whatsapp_failed') {
      this.behalfErrorKey = 'company.inviteWhatsappFailed';
    } else if (code === 'database_unavailable' || err.status === 0 || err.status === 503) {
      this.behalfErrorKey = 'company.inviteUnreachable';
    } else {
      this.behalfErrorKey = 'company.inviteBadFile';
    }
  }

  /**
   * Read the open round again: who is unsent, the payment and where each step stands.
   * With `advance` (a list was just saved) the card rolls on to step 2. Without it, the card
   * opens on step 2 when there is already a list, unless the company has picked a step itself.
   */
  private refreshUnsent(passage: string, advance = false): void {
    this.api.getCompanyInvitations(passage).subscribe({
      next: (roster) => {
        if (this.destroyed) {
          return;
        }
        this.unsent = roster.unsent || [];
        this.roster = roster;
        if (advance && this.hasList) {
          this.inviteStep = 2;
        } else if (!this.stepChosen) {
          this.inviteStep = this.hasList ? 2 : 1;
        }
        this.pollRoster(passage);
      },
      error: (err: HttpErrorResponse) => {
        if (err.status === 401) {
          this.logout();
        }
      },
    });
  }

  /** While a send is planned, look again now and then so "sending" turns into "sent" by itself. */
  private pollRoster(passage: string): void {
    if (this.rosterTimer !== null) {
      clearTimeout(this.rosterTimer);
      this.rosterTimer = null;
    }
    const steps = this.roster?.steps;
    const planned = !!steps && (steps.video.waiting > 0 || steps.form.waiting > 0 || steps.reminder.waiting > 0);
    if (!planned || this.destroyed) {
      return;
    }
    this.rosterTimer = setTimeout(() => {
      this.rosterTimer = null;
      if (this.readPassage() === passage) {
        this.refreshUnsent(passage);
      }
    }, 30_000);
  }

  private applyRounds(rounds: CompanyRoundRow[]): void {
    this.rounds = rounds;
    this.roundsError = false;
    const stillThere = rounds.some((round) => round.label === this.selectedRound);
    if (!stillThere) {
      this.selectedRound = rounds[0]?.label ?? '';
      this.overview = null;
      this.statsRound = '';
      this.selectedSections = [];
      this.statsSections = [];
      this.alphaOpen = false;
    }
  }

  private readPassage(): string {
    if (typeof sessionStorage === 'undefined') {
      return '';
    }
    return sessionStorage.getItem(PASSAGE_KEY) || '';
  }

  private asDimension(id: string): DimensionId | null {
    return (DIMENSION_ORDER as readonly string[]).includes(id) ? (id as DimensionId) : null;
  }
}
