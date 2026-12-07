import { Injectable } from '@angular/core';
import { HttpClient, HttpHeaders, HttpResponse } from '@angular/common/http';
import { Observable } from 'rxjs';

import { environment } from '../../environments/environment';
import {
  ApiStatus,
  CnpjCard,
  ContactPayload,
  ContactResponse,
  OrderPayload,
  OrderResponse,
  StudioIssuePayload,
  StudioIssueResponse,
  StudioStatusResponse,
  StudioUnlockResponse,
  AccountAck,
  CompanyAccount,
  CompanyLoginResponse,
  CompanyOverview,
  CompanyRoundRow,
  RoundClosed,
  FormQuote,
  InvitationRoster,
  ListQuote,
  InvitationRetryResult,
  InvitationUploadResult,
  SendFormsRequest,
  SendFormsResult,
  SendStep,
  StepCancelResult,
  StepRequest,
  StepResult,
  ToolAccessResult,
  ToolDraft,
  ToolSubmitResult,
} from './models';

/**
 * HTTP client for the Stephan FastAPI backend.
 * All versioned endpoints live under /api/v1.
 */
@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly base = environment.apiUrl;

  constructor(private http: HttpClient) {}

  submitContact(payload: ContactPayload): Observable<ContactResponse> {
    return this.http.post<ContactResponse>(`${this.base}/contact`, payload);
  }

  submitOrder(payload: OrderPayload): Observable<OrderResponse> {
    return this.http.post<OrderResponse>(`${this.base}/orders`, payload);
  }

  lookupCnpj(cnpj: string): Observable<CnpjCard> {
    const digits = cnpj.replace(/\D/g, '');
    return this.http.get<CnpjCard>(`${this.base}/cnpj/${digits}`);
  }

  getStatus(): Observable<ApiStatus> {
    return this.http.get<ApiStatus>(`${this.base}/status`);
  }

  getStudioStatus(): Observable<StudioStatusResponse> {
    return this.http.get<StudioStatusResponse>(`${this.base}/studio/status`);
  }

  unlockStudio(token: string): Observable<StudioUnlockResponse> {
    return this.http.post<StudioUnlockResponse>(`${this.base}/studio/unlock`, {}, {
      headers: this.studioHeaders(token),
    });
  }

  submitStudioIssue(token: string, payload: StudioIssuePayload): Observable<StudioIssueResponse> {
    return this.http.post<StudioIssueResponse>(`${this.base}/studio/issues`, payload, {
      headers: this.studioHeaders(token),
    });
  }

  loginCompany(username: string, password: string): Observable<CompanyLoginResponse> {
    return this.http.post<CompanyLoginResponse>(`${this.base}/company/login`, { username, password });
  }

  confirmAccount(token: string): Observable<AccountAck> {
    return this.http.post<AccountAck>(`${this.base}/company/confirm`, { token });
  }

  resendConfirmation(email: string): Observable<AccountAck> {
    return this.http.post<AccountAck>(`${this.base}/company/confirm/resend`, { email });
  }

  forgotPassword(email: string): Observable<AccountAck> {
    return this.http.post<AccountAck>(`${this.base}/company/password/forgot`, { email });
  }

  resetPassword(token: string, password: string): Observable<AccountAck> {
    return this.http.post<AccountAck>(`${this.base}/company/password/reset`, { token, password });
  }

  /** No section is the whole company. Several names pool those sections into one group. */
  getCompanyOverview(passage: string, round: string, section?: string | string[]): Observable<CompanyOverview> {
    const sections = section === undefined ? [] : Array.isArray(section) ? section : [section];
    return this.http.get<CompanyOverview>(`${this.base}/company/overview`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
      params: sections.length ? { round, section: sections } : { round },
    });
  }

  /** The company's own results as a workbook. No `round` is every round in one file. */
  downloadCompanyResults(passage: string, lang: string, round?: string): Observable<HttpResponse<Blob>> {
    return this.http.get(`${this.base}/company/results/export`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
      params: round ? { round, lang } : { lang },
      observe: 'response',
      responseType: 'blob',
    });
  }

  /** The internal account downloads every round of one company. */
  downloadAccountResults(passage: string, slug: string, lang: string): Observable<HttpResponse<Blob>> {
    return this.http.get(`${this.base}/company/accounts/${encodeURIComponent(slug)}/results/export`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
      params: { lang },
      observe: 'response',
      responseType: 'blob',
    });
  }

  /** Admin only: close the open round of the admin's own company and start the next. */
  closeCompanyRound(passage: string): Observable<RoundClosed> {
    return this.http.post<RoundClosed>(`${this.base}/company/rounds/close`, null, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  /** Admin only: the same for one company in the accounts list. */
  closeAccountRound(passage: string, slug: string): Observable<RoundClosed> {
    return this.http.post<RoundClosed>(`${this.base}/company/accounts/${encodeURIComponent(slug)}/rounds/close`, null, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  getCompanyInvitations(passage: string): Observable<InvitationRoster> {
    return this.http.get<InvitationRoster>(`${this.base}/company/invitations`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  getCompanyRounds(passage: string): Observable<CompanyRoundRow[]> {
    return this.http.get<CompanyRoundRow[]>(`${this.base}/company/rounds`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  /** The person prefers not to take part: the link is used up and the choice is counted anonymously. */
  declineTool(token: string): Observable<ToolSubmitResult> {
    return this.http.post<ToolSubmitResult>(`${this.base}/tool/decline`, { token });
  }

  openTool(token: string): Observable<ToolAccessResult> {
    return this.http.post<ToolAccessResult>(`${this.base}/tool/access`, { token });
  }

  saveToolDraft(token: string, draft: ToolDraft): Observable<ToolSubmitResult> {
    return this.http.post<ToolSubmitResult>(`${this.base}/tool/drafts`, { token, ...draft });
  }

  submitTool(
    token: string,
    answers: number[],
    demographics: Record<string, string>,
  ): Observable<ToolSubmitResult> {
    return this.http.post<ToolSubmitResult>(`${this.base}/tool/responses`, {
      token,
      answers,
      demographics,
    });
  }

  quoteCompanyInvitations(passage: string, file: File): Observable<ListQuote> {
    const body = new FormData();
    body.append('file', file, file.name);
    return this.http.post<ListQuote>(`${this.base}/company/invitations/quote`, body, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  uploadCompanyInvitations(
    passage: string,
    file: File,
    method = '',
    skip = false,
  ): Observable<InvitationUploadResult> {
    const body = new FormData();
    body.append('file', file, file.name);
    body.append('method', method);
    body.append('skip', skip ? '1' : '');
    return this.http.post<InvitationUploadResult>(`${this.base}/company/invitations`, body, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  chooseFormCharge(passage: string, chargeId: string, method: string): Observable<FormQuote> {
    return this.http.post<FormQuote>(
      `${this.base}/company/charges/${chargeId}`,
      { method },
      { headers: new HttpHeaders({ 'X-Company-Token': passage }) },
    );
  }

  sendCompanyInvitations(passage: string, request: SendFormsRequest): Observable<SendFormsResult> {
    return this.http.post<SendFormsResult>(`${this.base}/company/invitations/send`, request, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  /** Plan one step: the video, the form, or the reminder. Each is its own call. */
  planCompanyStep(passage: string, request: StepRequest): Observable<StepResult> {
    return this.http.post<StepResult>(`${this.base}/company/invitations/step`, request, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  /** Take back a step that is planned for later. */
  cancelCompanyStep(passage: string, step: SendStep): Observable<StepCancelResult> {
    return this.http.post<StepCancelResult>(
      `${this.base}/company/invitations/step/cancel`,
      { step },
      { headers: new HttpHeaders({ 'X-Company-Token': passage }) },
    );
  }

  /** The tutorial video participants receive, as a file the page can play. */
  getTutorialVideo(passage: string): Observable<Blob> {
    return this.http.get(`${this.base}/company/tutorial-video`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
      responseType: 'blob',
    });
  }

  getCompanyAccounts(passage: string): Observable<CompanyAccount[]> {
    return this.http.get<CompanyAccount[]>(`${this.base}/company/accounts`, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  quoteCompanyAccountInvitations(passage: string, slug: string, file: File): Observable<ListQuote> {
    const body = new FormData();
    body.append('file', file, file.name);
    return this.http.post<ListQuote>(
      `${this.base}/company/accounts/${encodeURIComponent(slug)}/invitations/quote`,
      body,
      { headers: new HttpHeaders({ 'X-Company-Token': passage }) },
    );
  }

  uploadCompanyAccountInvitations(
    passage: string,
    slug: string,
    file: File,
    method = '',
    skip = false,
  ): Observable<InvitationUploadResult> {
    const body = new FormData();
    body.append('file', file, file.name);
    body.append('method', method);
    body.append('skip', skip ? '1' : '');
    return this.http.post<InvitationUploadResult>(
      `${this.base}/company/accounts/${encodeURIComponent(slug)}/invitations`,
      body,
      { headers: new HttpHeaders({ 'X-Company-Token': passage }) },
    );
  }

  sendCompanyAccountInvitations(
    passage: string,
    slug: string,
    request: SendFormsRequest,
  ): Observable<SendFormsResult> {
    return this.http.post<SendFormsResult>(
      `${this.base}/company/accounts/${encodeURIComponent(slug)}/invitations/send`,
      request,
      { headers: new HttpHeaders({ 'X-Company-Token': passage }) },
    );
  }

  retryCompanyInvitations(passage: string): Observable<InvitationRetryResult> {
    return this.http.post<InvitationRetryResult>(`${this.base}/company/invitations/retry`, null, {
      headers: new HttpHeaders({ 'X-Company-Token': passage }),
    });
  }

  private studioHeaders(token: string): HttpHeaders {
    return new HttpHeaders({ 'X-Studio-Token': token });
  }
}
