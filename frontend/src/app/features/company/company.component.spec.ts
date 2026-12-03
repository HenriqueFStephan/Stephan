import { HttpErrorResponse, HttpHeaders, HttpResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { Observable, of, throwError } from 'rxjs';

import { ApiService } from '../../core/api.service';
import { I18nService } from '../../core/i18n';
import { CompanyOverview, RoundClosed } from '../../core/models';
import { CompanyComponent } from './company.component';

const PASSAGE_KEY = 'stephan-company-passage';

const overview: CompanyOverview = {
  source: 'simulated',
  company_id: 'demo',
  respondent_count: 100,
  first_response_on: '2026-08-03',
  latest_response_on: '2026-09-26',
  alpha: [
    { id: 'overall', alpha: 0.917, items: 35, n: 100, reading: 'excellent', mean: null },
    { id: 'demands', alpha: 0.941, items: 8, n: 100, reading: 'excellent', mean: 2.98 },
  ],
  dimensions: [{ id: 'demands', mean: 2.98 }],
  sectors: [{ id: 'operation', count: 34, means: [{ id: 'demands', mean: 2.7 }] }],
  days: [{ day: '2026-09-21', count: 9 }],
  bands: [{ id: 'demands', urgent: 40, improve: 30, good: 20, maintain: 10 }],
};

// A close that never answers, to see that a second click does nothing.
const NEVER_CLOSES = new Observable<RoundClosed>(() => undefined);

// A download that never answers, to see the buttons while it runs.
const NEVER_RESPONDS = new Observable<HttpResponse<Blob>>(() => undefined);

describe('CompanyComponent', () => {
  let fixture: ComponentFixture<CompanyComponent>;
  let api: jasmine.SpyObj<ApiService>;

  beforeEach(async () => {
    sessionStorage.removeItem(PASSAGE_KEY);
    api = jasmine.createSpyObj<ApiService>('ApiService', [
      'loginCompany',
      'getCompanyOverview',
      'getCompanyRounds',
      'getCompanyInvitations',
      'retryCompanyInvitations',
      'sendCompanyInvitations',
      'getCompanyAccounts',
      'downloadCompanyResults',
      'downloadAccountResults',
      'closeCompanyRound',
      'closeAccountRound',
      'quoteCompanyAccountInvitations',
      'uploadCompanyAccountInvitations',
      'sendCompanyAccountInvitations',
    ]);
    api.getCompanyAccounts.and.returnValue(of([]));
    api.getCompanyInvitations.and.returnValue(
      of({
        round_label: 'rodada-1',
        invited: 10,
        responded_percent: 40,
        waiting_percent: 60,
        unsent: [],
      }),
    );
    api.getCompanyRounds.and.returnValue(
      of([
        {
          label: 'rodada-1',
          opened_on: '2026-08-03',
          closed_on: null,
          invited: 10,
          responded_percent: 40,
          waiting_percent: 60,
          latest_response_on: null,
        },
      ]),
    );

    await TestBed.configureTestingModule({
      imports: [CompanyComponent],
      providers: [provideRouter([]), { provide: ApiService, useValue: api }],
    }).compileComponents();

    TestBed.inject(I18nService).setLang('pt-BR');
  });

  function create(): CompanyComponent {
    fixture = TestBed.createComponent(CompanyComponent);
    return fixture.componentInstance;
  }

  it('shows the company login', () => {
    create();
    fixture.detectChanges();
    const title = (fixture.nativeElement as HTMLElement).querySelector('h1');
    expect(title?.textContent?.trim()).toBe('Leitura da organização');
  });

  it('rejects a wrong password', () => {
    api.loginCompany.and.returnValue(throwError(() => new HttpErrorResponse({ status: 401 })));
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'nope';
    component.login();
    fixture.detectChanges();
    const alert = (fixture.nativeElement as HTMLElement).querySelector('[role="alert"]');
    expect(alert?.textContent?.trim()).toBe('Usuário ou senha incorretos.');
    expect(sessionStorage.getItem(PASSAGE_KEY)).toBeNull();
  });

  it('shows round statistics only after the company asks for them', () => {
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
    );
    api.getCompanyOverview.and.returnValue(of({ ...overview, source: 'recorded', company_id: 'internal' }));
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'secret';
    component.login();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(sessionStorage.getItem(PASSAGE_KEY)).toBe('clearance');
    expect(component.password).toBe('');
    expect(api.getCompanyOverview).not.toHaveBeenCalled();
    expect(root.querySelector('#alpha-title')).toBeNull();
    expect(root.querySelector('#weeks-title')).toBeNull();
    expect(root.textContent).not.toContain('100 pessoas');
    expect(root.textContent).not.toContain('Demonstração');
    expect(root.querySelector('#invite-title')?.textContent).toContain('Enviar formulários');
    expect(root.querySelector('#rounds-title')?.textContent).toContain('Rodadas');
    expect(root.textContent).toContain('rodada-1');
    expect(root.textContent).toContain('40%');
    expect(root.textContent).toContain('60%');
    expect(root.textContent).toContain('Aberta');

    const show = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Ver estatísticas'),
    ) as HTMLButtonElement;
    show.click();
    fixture.detectChanges();

    expect(api.getCompanyOverview).toHaveBeenCalledWith('clearance', 'rodada-1');
    expect(root.querySelector('#alpha-title')?.textContent).toContain('Alfa de Cronbach');
    expect(root.querySelector('#weeks-title')?.textContent).toContain('Formulários recebidos');
    expect(root.textContent).toContain('0,917');
    expect(root.textContent).not.toContain('100 pessoas');
    expect(root.textContent).not.toContain('100 respostas completas');
    expect(root.querySelector('[aria-labelledby="alpha-title"] tbody')?.querySelectorAll('tr').length).toBe(1);
    const expand = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Ver as escalas'),
    ) as HTMLButtonElement;
    expand.click();
    fixture.detectChanges();
    expect(root.textContent).toContain('26/09/2026');
    expect(root.textContent).toContain('100 respostas completas');
    expect(root.querySelector('[aria-labelledby="alpha-title"] tbody')?.querySelectorAll('tr').length).toBe(2);
    expect(root.textContent).not.toContain('Demonstração');
    expect(root.textContent).not.toContain('Nesta rodada ainda não há convites.');
    expect(root.textContent).not.toContain('@');
    expect(root.querySelector('.meters')).not.toBeNull();
    expect(root.querySelector('.stacks')).toBeNull();
    expect(root.querySelector('.sectors')).toBeNull();

    const sectors = Array.from(root.querySelectorAll('[role="tab"]')).find((tab) =>
      tab.textContent?.includes('Por área'),
    ) as HTMLButtonElement;
    sectors.click();
    fixture.detectChanges();
    expect(root.querySelector('.meters')).toBeNull();
    expect(root.querySelector('.sectors')).not.toBeNull();
    expect(root.querySelector('.file__pick')?.textContent?.trim()).toBe('Escolher arquivo');
    expect(root.querySelector('input[type="file"]')?.classList.contains('file__input')).toBeTrue();
  });

  it('closes statistics and explains a round that nobody has answered', () => {
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
    );
    api.getCompanyOverview.and.returnValue(
      of({ ...overview, source: 'recorded', company_id: 'internal', respondent_count: 0, dimensions: [], sectors: [], bands: [] }),
    );
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'secret';
    component.login();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const show = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Ver estatísticas'),
    ) as HTMLButtonElement;
    show.click();
    fixture.detectChanges();

    expect(root.querySelector('#stats-pending-title')?.textContent).toContain('Nenhum formulário respondido');
    expect(root.textContent).toContain('A rodada começou em 03/08/2026, mas nenhum formulário foi respondido.');
    expect(root.querySelector('#weeks-title')).toBeNull();
    expect(root.querySelector('#alpha-title')).toBeNull();
    expect(api.getCompanyOverview).toHaveBeenCalledTimes(1);

    const hide = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Ocultar estatísticas'),
    ) as HTMLButtonElement;
    hide.click();
    fixture.detectChanges();

    expect(root.querySelector('#stats-pending-title')).toBeNull();
    expect(root.textContent).toContain('Ver estatísticas');
    expect(api.getCompanyOverview).toHaveBeenCalledTimes(1);
  });

  it('keeps statistics open and loads the newly selected round', () => {
    api.getCompanyRounds.and.returnValue(
      of([
        {
          label: '4',
          opened_on: '2026-10-01',
          closed_on: null,
          invited: 2,
          responded_percent: 0,
          waiting_percent: 100,
          latest_response_on: null,
        },
        {
          label: '3',
          opened_on: '2026-09-01',
          closed_on: '2026-09-25',
          invited: 120,
          responded_percent: 70,
          waiting_percent: 30,
          latest_response_on: '2026-09-25',
        },
      ]),
    );
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
    );
    api.getCompanyOverview.and.returnValues(
      of({ ...overview, source: 'recorded', company_id: 'internal' }),
      of({
        ...overview,
        source: 'recorded',
        company_id: 'internal',
        respondent_count: 0,
        dimensions: [],
        sectors: [],
        bands: [],
      }),
    );
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'secret';
    component.login();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const show = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Ver estatísticas'),
    ) as HTMLButtonElement;
    show.click();
    fixture.detectChanges();
    expect(root.querySelector('#weeks-title')).not.toBeNull();

    component.onRoundPicked('3');
    fixture.detectChanges();

    expect(api.getCompanyOverview).toHaveBeenCalledWith('clearance', '3');
    expect(root.querySelector('#stats-pending-title')).not.toBeNull();
    expect(root.textContent).toContain('Ocultar estatísticas');
  });

  it('shows payment before the list goes out, and a skip only for the admin company', () => {
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
    );
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'secret';
    component.login();
    component.preview = {
      forms: 2,
      unit_cents: 1000,
      total_cents: 2000,
      provisional: true,
      methods: ['pix', 'boleto'],
      ignored_empty: 0,
      duplicates_in_file: [],
      already_invited: [],
      invalid: [],
    };
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const confirm = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Confirmar pagamento e salvar a lista'),
    ) as HTMLButtonElement;
    expect(confirm.disabled).toBeTrue();
    expect(root.textContent).toContain('Pular pagamento e salvar a lista');
    expect(root.textContent).toContain('R$ 10 por formulário. Este valor não é o preço final.');
    expect(root.textContent).toContain('Pix');

    component.companySlug = 'hse-it';
    fixture.detectChanges();
    expect(root.textContent).not.toContain('Pular pagamento e salvar a lista');
    expect(root.textContent).toContain('Confirmar pagamento e salvar a lista');
  });

  describe('sending the video and the form', () => {
    function signIn(held: number): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
      );
      api.getCompanyInvitations.and.returnValue(
        of({
          round_label: 'rodada-1',
          invited: 0,
          responded_percent: null,
          waiting_percent: null,
          unsent: [],
          held,
          scheduled: [],
          video_ready: true,
        }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'admin';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    function inDays(days: number): string {
      const when = new Date(Date.now() + days * 24 * 3600 * 1000);
      const pad = (value: number) => String(value).padStart(2, '0');
      return `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}T10:00`;
    }

    function pick(label: string): HTMLButtonElement {
      const root = fixture.nativeElement as HTMLElement;
      return Array.from(root.querySelectorAll('button')).find((button) =>
        button.textContent?.includes(label),
      ) as HTMLButtonElement;
    }

    it('offers nothing to send until a list has been saved', () => {
      signIn(0);
      expect((fixture.nativeElement as HTMLElement).querySelector('#send-block')).toBeNull();
    });

    it('opens the choice from the button and sends at once', () => {
      api.sendCompanyInvitations.and.returnValue(
        of({ people: 3, video_at: '2026-11-26T12:00:00Z', form_at: '2026-11-26T12:01:00Z', immediate: true }),
      );
      const component = signIn(3);
      const root = fixture.nativeElement as HTMLElement;
      expect(root.textContent).toContain('Pessoas aguardando o envio: 3.');
      expect(root.textContent).not.toContain('Confirmar o envio');

      pick('Enviar formulários').click();
      fixture.detectChanges();
      expect(root.textContent).toContain('Enviar o vídeo e o formulário agora');
      expect(root.textContent).toContain('Programar o envio');

      component.confirmSend();
      fixture.detectChanges();
      expect(api.sendCompanyInvitations).toHaveBeenCalledWith('clearance', { mode: 'now' });
      expect(root.textContent).toContain('O vídeo sai agora e o formulário logo depois, para 3 pessoas.');
    });

    it('sends one time for both when they go together', () => {
      api.sendCompanyInvitations.and.returnValue(
        of({ people: 2, video_at: '2030-01-10T09:00:00Z', form_at: '2030-01-10T09:00:00Z', immediate: false }),
      );
      const component = signIn(2);
      component.openSend();
      component.sendMode = 'schedule';
      component.videoAt = inDays(10);
      component.confirmSend();

      const request = api.sendCompanyInvitations.calls.mostRecent().args[1];
      expect(request.mode).toBe('schedule');
      expect(request.video_at).toBe(new Date(inDays(10)).toISOString());
      expect(request.form_at).toBe(request.video_at);
    });

    it('lets the video go days before the form, and never the other way round', () => {
      api.sendCompanyInvitations.and.returnValue(
        of({ people: 2, video_at: '2030-01-05T09:00:00Z', form_at: '2030-01-10T09:00:00Z', immediate: false }),
      );
      const component = signIn(2);
      component.openSend();
      component.sendMode = 'schedule';
      component.sendTogether = false;

      component.videoAt = inDays(10);
      component.formAt = inDays(5);
      expect(component.sendProblem()).toBe('company.sendFormBefore');
      component.confirmSend();
      expect(api.sendCompanyInvitations).not.toHaveBeenCalled();
      expect(component.sendErrorKey).toBe('company.sendFormBefore');

      component.videoAt = inDays(5);
      component.formAt = inDays(10);
      expect(component.sendProblem()).toBe('');
      component.confirmSend();
      expect(api.sendCompanyInvitations).toHaveBeenCalledTimes(1);
    });

    it('asks for a time and refuses one that has passed', () => {
      const component = signIn(2);
      component.openSend();
      component.sendMode = 'schedule';
      expect(component.sendProblem()).toBe('company.sendNeedVideo');
      component.videoAt = '2020-01-01T09:00';
      expect(component.sendProblem()).toBe('company.sendPast');
      component.videoAt = '2099-01-01T09:00';
      expect(component.sendProblem()).toBe('company.sendTooFar');
    });

    it('explains a missing video instead of failing silently', () => {
      api.sendCompanyInvitations.and.returnValue(
        throwError(
          () => new HttpErrorResponse({ status: 503, error: { detail: { code: 'video_not_configured' } } }),
        ),
      );
      const component = signIn(2);
      component.openSend();
      component.confirmSend();
      fixture.detectChanges();
      expect((fixture.nativeElement as HTMLElement).textContent).toContain(
        'O vídeo de apresentação ainda não está no servidor. Nada foi programado.',
      );
      expect(component.sending).toBeFalse();
    });

    it('lists what is already scheduled', () => {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
      );
      api.getCompanyInvitations.and.returnValue(
        of({
          round_label: 'rodada-1',
          invited: 0,
          responded_percent: null,
          waiting_percent: null,
          unsent: [],
          held: 0,
          scheduled: [{ video_at: '2099-01-05T12:00:00Z', form_at: '2099-01-10T12:00:00Z', people: 4 }],
          video_ready: true,
        }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'admin';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      const root = fixture.nativeElement as HTMLElement;
      expect(root.textContent).toContain('Envios programados');
      expect(root.textContent).toContain('4 pessoas. Vídeo:');
    });
  });

  it('lists companies for the admin and writes the list and the send on that company', () => {
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
    );
    api.getCompanyAccounts.and.returnValue(
      of([{ slug: 'cnpj-1', name: 'Acme Ltda', username: 'a@acme.com', email: 'a@acme.com', held: 3 }]),
    );
    api.uploadCompanyAccountInvitations.and.returnValue(
      of({
        round_label: 'rodada-1',
        accepted: 1,
        ignored_empty: 0,
        duplicates_in_file: [],
        already_invited: [],
        invalid: [],
        not_sent: [],
        not_configured: [],
        quote: {
          charge_id: 'c',
          forms: 1,
          unit_cents: 1000,
          total_cents: 1000,
          provisional: true,
          methods: ['pix'],
          method: 'pix',
          charged: false,
        },
      }),
    );
    api.sendCompanyAccountInvitations.and.returnValue(
      of({ people: 3, video_at: '2026-11-26T18:00:00Z', form_at: '2026-11-26T18:01:00Z', immediate: true }),
    );
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'secret';
    component.login();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelector('#accounts-title')?.textContent).toContain('Contas das empresas');
    expect(root.textContent).toContain('Acme Ltda');
    expect(root.textContent).toContain('a@acme.com');

    const place = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Colocar a lista'),
    ) as HTMLButtonElement;
    place.click();
    fixture.detectChanges();
    const panel = root.querySelector('.accounts__panel') as HTMLElement;
    expect(panel.textContent).not.toContain('Pular pagamento');
    expect(panel.textContent).not.toContain('Confirmar pagamento');

    component.behalfPreview = {
      forms: 1,
      unit_cents: 1000,
      total_cents: 1000,
      provisional: true,
      methods: ['pix'],
      ignored_empty: 0,
      duplicates_in_file: [],
      already_invited: [],
      invalid: [],
    };
    fixture.detectChanges();
    expect(panel.textContent).toContain('Salvar a lista');
    expect(panel.textContent).toContain('não gera cobrança');
    const file = new File(['email\na@x.com\n'], 'lista.csv', { type: 'text/csv' });
    component.behalfFile = file;
    component.releaseBehalf(document.createElement('input'), true);
    expect(api.uploadCompanyAccountInvitations).toHaveBeenCalledWith('clearance', 'cnpj-1', file, '', true);

    const send = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Enviar o vídeo e o formulário'),
    ) as HTMLButtonElement;
    send.click();
    fixture.detectChanges();
    component.confirmBehalfSend();
    expect(api.sendCompanyAccountInvitations).toHaveBeenCalledWith('clearance', 'cnpj-1', { mode: 'now' });
  });

  it('lets the admin send only the form now, with no video', () => {
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
    );
    api.getCompanyAccounts.and.returnValue(
      of([{ slug: 'internal', name: 'Uso interno', username: 'admin', email: '', held: 3 }]),
    );
    api.sendCompanyAccountInvitations.and.returnValue(
      of({ people: 3, video_at: null, form_at: '2026-11-29T18:00:00Z', immediate: true }),
    );
    const component = create();
    fixture.detectChanges();
    component.username = 'admin';
    component.password = 'secret';
    component.login();
    fixture.detectChanges();

    const root = fixture.nativeElement as HTMLElement;
    const open = Array.from(root.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Enviar só o formulário agora'),
    ) as HTMLButtonElement;
    open.click();
    fixture.detectChanges();
    expect(api.sendCompanyAccountInvitations).not.toHaveBeenCalled();

    const panel = root.querySelector('.accounts__panel') as HTMLElement;
    expect(panel.textContent).toContain('sem o vídeo');
    const confirm = Array.from(panel.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Enviar o formulário agora'),
    ) as HTMLButtonElement;
    confirm.click();
    fixture.detectChanges();
    expect(api.sendCompanyAccountInvitations).toHaveBeenCalledWith('clearance', 'internal', { mode: 'form_now' });
    expect(panel.textContent).toContain('sem vídeo');
  });

  describe('sections', () => {
    function signIn(): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Uso interno', company_slug: 'internal' }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'admin';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    const sectioned = {
      forms: 3,
      unit_cents: 1000,
      total_cents: 3000,
      provisional: true,
      methods: ['pix'],
      ignored_empty: 0,
      duplicates_in_file: ['5518996586161'],
      already_invited: [],
      invalid: [],
      sections: [
        { name: 'CORONEL_V', contacts: 11 },
        { name: 'MATRIZ_V', contacts: 12 },
      ],
      outside_section: 0,
      issues: [{ code: 'duplicate', value: '+55 18 99658-6161', sections: ['CORONEL_V', 'MATRIZ_V'], count: 0 }],
    };

    it('shows the contacts per section and the duplicated number, with where it appears', () => {
      const component = signIn();
      component.preview = sectioned;
      fixture.detectChanges();
      const root = fixture.nativeElement as HTMLElement;
      const report = root.querySelector('.pay .file-report') as HTMLElement;
      expect(report).not.toBeNull();
      const rows = Array.from(report.querySelectorAll('tbody tr')).map((row) =>
        Array.from(row.querySelectorAll('th, td')).map((cell) => cell.textContent?.trim()),
      );
      expect(rows).toEqual([
        ['CORONEL_V', '11'],
        ['MATRIZ_V', '12'],
      ]);
      expect(report.textContent).toContain('+55 18 99658-6161 aparece mais de uma vez no arquivo');
      expect(report.textContent).toContain('Onde aparece: CORONEL_V, MATRIZ_V.');
      expect(report.textContent).not.toContain('Nenhum problema');
    });

    it('says so when the file is clean, and shows no section table for a flat file', () => {
      const component = signIn();
      component.preview = { ...sectioned, sections: [], issues: [], duplicates_in_file: [] };
      fixture.detectChanges();
      const report = (fixture.nativeElement as HTMLElement).querySelector('.pay .file-report') as HTMLElement;
      expect(report.querySelector('table')).toBeNull();
      expect(report.textContent).toContain('Nenhum problema encontrado no arquivo.');
    });

    it('counts contacts that sit above the first section', () => {
      const component = signIn();
      component.preview = {
        ...sectioned,
        outside_section: 2,
        issues: [{ code: 'outside_section', value: '', sections: [], count: 2 }],
      };
      fixture.detectChanges();
      const report = (fixture.nativeElement as HTMLElement).querySelector('.pay .file-report') as HTMLElement;
      expect(report.textContent).toContain('Fora de qualquer seção');
      expect(report.textContent).toContain('2 contatos estão antes da primeira seção');
    });

    it('explains a malformed section row and stores nothing', () => {
      const component = signIn();
      (component as unknown as { applyInviteError(err: HttpErrorResponse): void }).applyInviteError(
        new HttpErrorResponse({ status: 400, error: { detail: { code: 'bad_section', columns: ['[Loja'] } } }),
      );
      fixture.detectChanges();
      const alert = (fixture.nativeElement as HTMLElement).querySelector('#invite-title ~ [role="alert"]');
      expect(alert?.textContent).toContain('([Loja)');
      expect(alert?.textContent).toContain('Nada foi gravado');
    });

    describe('reading one section', () => {
      const withSections: CompanyOverview = {
        ...overview,
        source: 'recorded',
        company_id: 'internal',
        section: null,
        sections: [
          { id: 'ADM', invited: 8, respondents: 5 },
          { id: 'ASSIS', invited: 6, respondents: 0 },
        ],
      };

      function openStats(): HTMLElement {
        const component = signIn();
        api.getCompanyOverview.and.returnValue(of(withSections));
        component.showRoundStats();
        fixture.detectChanges();
        return fixture.nativeElement as HTMLElement;
      }

      it('offers the sections only when the round has them', () => {
        api.getCompanyOverview.and.returnValue(of({ ...overview, source: 'recorded' }));
        const component = signIn();
        component.showRoundStats();
        fixture.detectChanges();
        expect((fixture.nativeElement as HTMLElement).querySelector('#section-pick-title')).toBeNull();

        const root = openStats();
        expect(root.querySelector('#section-pick-title')).not.toBeNull();
        // Closed, the picker says every section is in. Open, each one is a tick, all of them ticked.
        const button = root.querySelector('button[name="company-section"]') as HTMLButtonElement;
        expect(button.textContent).toContain('Todas as seções (2)');
        expect(root.querySelector('.multi__panel')).toBeNull();
        button.click();
        fixture.detectChanges();
        const options = Array.from(root.querySelectorAll('.multi__option')).map((option) => option.textContent?.trim());
        expect(options).toEqual(['Selecionar todas', 'ADM (5/8)', 'ASSIS (0/6)']);
        const boxes = Array.from(root.querySelectorAll('.multi__panel input[type="checkbox"]')) as HTMLInputElement[];
        expect(boxes.every((box) => box.checked)).toBeTrue();
      });

      it('asks the API for the ticked sections and goes back to the whole company when all are ticked', () => {
        openStats();
        const component = fixture.componentInstance;
        api.getCompanyOverview.calls.reset();
        api.getCompanyOverview.and.returnValue(of({ ...withSections, section: 'ADM', respondent_count: 5 }));
        component.toggleSection('ASSIS'); // everything starts ticked, so this leaves ADM alone
        expect(api.getCompanyOverview).toHaveBeenCalledOnceWith('clearance', 'rodada-1', ['ADM']);
        expect(component.statsSections).toEqual(['ADM']);

        api.getCompanyOverview.calls.reset();
        api.getCompanyOverview.and.returnValue(of(withSections));
        component.toggleSection('ASSIS'); // ticking it again means every section: the whole company
        expect(api.getCompanyOverview).toHaveBeenCalledOnceWith('clearance', 'rodada-1');
        expect(component.statsSections).toEqual([]);
        expect(component.allSectionsTicked()).toBeTrue();
      });

      it('pools several sections, and "Select all" brings every one back', () => {
        const three: CompanyOverview = {
          ...withSections,
          sections: [...(withSections.sections ?? []), { id: 'LOJA', invited: 3, respondents: 2 }],
        };
        api.getCompanyOverview.and.returnValue(of(three));
        signIn().showRoundStats();
        fixture.detectChanges();
        const component = fixture.componentInstance;

        api.getCompanyOverview.calls.reset();
        api.getCompanyOverview.and.returnValue(of({ ...three, selected_sections: ['ADM', 'LOJA'] }));
        component.toggleSection('ASSIS');
        expect(api.getCompanyOverview).toHaveBeenCalledOnceWith('clearance', 'rodada-1', ['ADM', 'LOJA']);
        expect(component.sectionSummary()).toBe('ADM, LOJA');

        api.getCompanyOverview.calls.reset();
        api.getCompanyOverview.and.returnValue(of({ ...three, selected_sections: ['LOJA'] }));
        component.toggleSection('ADM');
        expect(api.getCompanyOverview).toHaveBeenCalledOnceWith('clearance', 'rodada-1', ['LOJA']);

        api.getCompanyOverview.calls.reset();
        api.getCompanyOverview.and.returnValue(of(three));
        component.tickEverySection();
        expect(api.getCompanyOverview).toHaveBeenCalledOnceWith('clearance', 'rodada-1');
        expect(component.sectionSummary()).toBe('Todas as seções (3)');
      });

      it('never unticks the last section, so the reading is never empty', () => {
        openStats();
        const component = fixture.componentInstance;
        api.getCompanyOverview.and.returnValue(of({ ...withSections, section: 'ADM' }));
        component.toggleSection('ASSIS');
        api.getCompanyOverview.calls.reset();
        component.toggleSection('ADM');
        expect(api.getCompanyOverview).not.toHaveBeenCalled();
        expect(component.statsSections).toEqual(['ADM']);
      });

      it('keeps the picker, and the chosen reading tab, when a section has no answers yet', () => {
        const root = openStats();
        const component = fixture.componentInstance;
        component.reading = 'bands';
        api.getCompanyOverview.and.returnValue(
          of({ ...withSections, section: 'ASSIS', respondent_count: 0, dimensions: [], bands: [], days: [] }),
        );
        component.toggleSection('ADM');
        fixture.detectChanges();
        expect(component.reading).toBe('bands');
        expect(root.querySelector('#section-pick-title')).not.toBeNull();
        expect(root.querySelector('#stats-pending-title')).not.toBeNull();
      });

      it('starts the next round on the whole company', () => {
        openStats();
        const component = fixture.componentInstance;
        api.getCompanyOverview.and.returnValue(of({ ...withSections, section: 'ADM' }));
        component.toggleSection('ASSIS');
        api.getCompanyOverview.calls.reset();
        api.getCompanyOverview.and.returnValue(of(withSections));
        component.onRoundPicked('rodada-2');
        expect(component.selectedSections).toEqual([]);
        expect(api.getCompanyOverview).toHaveBeenCalledOnceWith('clearance', 'rodada-2');
      });

      it('keeps what is on screen when the API no longer knows the section', () => {
        const root = openStats();
        const component = fixture.componentInstance;
        api.getCompanyOverview.and.returnValue(
          throwError(() => new HttpErrorResponse({ status: 404, error: { detail: { code: 'unknown_section' } } })),
        );
        component.toggleSection('ASSIS');
        fixture.detectChanges();
        expect(component.overview).not.toBeNull();
        expect(component.selectedSections).toEqual([]);
        expect(root.textContent).toContain('Essa seção não existe nesta rodada.');
      });
    });
  });

  describe('downloading the results', () => {
    function file(name: string): HttpResponse<Blob> {
      return new HttpResponse({
        body: new Blob(['x']),
        headers: new HttpHeaders({ 'Content-Disposition': `attachment; filename="${name}"` }),
      });
    }

    function signIn(slug: string): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Empresa', company_slug: slug }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'someone';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    function button(text: string): HTMLButtonElement | undefined {
      return Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button')).find((item) =>
        item.textContent?.includes(text),
      ) as HTMLButtonElement | undefined;
    }

    it('downloads the picked round, or all rounds, under the name the server gave', () => {
      const component = signIn('hse-it');
      const saved = spyOn(component as any, 'saveFile');
      api.downloadCompanyResults.and.returnValue(of(file('resultados-hse-it-rodada-1.xlsx')));

      button('Baixar esta rodada')!.click();
      expect(api.downloadCompanyResults).toHaveBeenCalledWith('clearance', 'pt-BR', 'rodada-1');
      expect(saved.calls.mostRecent().args[1]).toBe('resultados-hse-it-rodada-1.xlsx');

      api.downloadCompanyResults.and.returnValue(of(file('resultados-hse-it-todas-as-rodadas.xlsx')));
      button('Baixar todas as rodadas')!.click();
      expect(api.downloadCompanyResults).toHaveBeenCalledWith('clearance', 'pt-BR', undefined);
      expect(saved.calls.mostRecent().args[1]).toBe('resultados-hse-it-todas-as-rodadas.xlsx');
      expect(component.downloading).toBe('');
      fixture.detectChanges();
      expect((fixture.nativeElement as HTMLElement).textContent).toContain('Não traz nomes, contatos nem datas');
    });

    it('asks in the language of the page and falls back to a plain name', () => {
      const component = signIn('hse-it');
      const saved = spyOn(component as any, 'saveFile');
      TestBed.inject(I18nService).setLang('en');
      fixture.detectChanges();
      api.downloadCompanyResults.and.returnValue(of(new HttpResponse({ body: new Blob(['x']) })));
      button('Download this round')!.click();
      expect(api.downloadCompanyResults).toHaveBeenCalledWith('clearance', 'en', 'rodada-1');
      expect(saved.calls.mostRecent().args[1]).toBe('results.xlsx');
    });

    it('keeps a hostile file name from reaching the download', () => {
      const component = signIn('hse-it');
      const saved = spyOn(component as any, 'saveFile');
      api.downloadCompanyResults.and.returnValue(of(file('..\\evil"; x.exe')));
      component.downloadResults('all');
      expect(saved.calls.mostRecent().args[1]).toBe('results.xlsx');
    });

    it('explains a missing round, an unreachable server, and signs out on 401', () => {
      const component = signIn('hse-it');
      const saved = spyOn(component as any, 'saveFile');
      const root = fixture.nativeElement as HTMLElement;

      api.downloadCompanyResults.and.returnValue(throwError(() => new HttpErrorResponse({ status: 404 })));
      component.downloadResults('round');
      fixture.detectChanges();
      expect(root.querySelector('[role="alert"]')?.textContent).toContain('Essa rodada não está mais disponível.');

      api.downloadCompanyResults.and.returnValue(throwError(() => new HttpErrorResponse({ status: 500 })));
      component.downloadResults('all');
      fixture.detectChanges();
      expect(root.textContent).toContain('Não foi possível gerar o arquivo agora');
      expect(saved).not.toHaveBeenCalled();
      expect(component.downloading).toBe('');

      api.downloadCompanyResults.and.returnValue(throwError(() => new HttpErrorResponse({ status: 401 })));
      component.downloadResults('all');
      expect(sessionStorage.getItem(PASSAGE_KEY)).toBeNull();
    });

    it('does not start a second download while one is running', () => {
      const component = signIn('hse-it');
      api.downloadCompanyResults.and.returnValue(NEVER_RESPONDS);
      component.downloadResults('all');
      expect(component.downloading).toBe('all');
      component.downloadResults('round');
      expect(api.downloadCompanyResults).toHaveBeenCalledTimes(1);
      fixture.detectChanges();
      expect(button('Preparando o arquivo')).toBeDefined();
      expect(button('Baixar esta rodada')!.disabled).toBeTrue();
    });

    it('lets the admin download any company, and a company login has no such button', () => {
      api.getCompanyAccounts.and.returnValue(
        of([{ slug: 'cnpj-1', name: 'Acme Ltda', username: 'a@acme.com', email: 'a@acme.com', held: 3 }]),
      );
      const admin = signIn('internal');
      const saved = spyOn(admin as any, 'saveFile');
      api.downloadAccountResults.and.returnValue(of(file('resultados-cnpj-1-todas-as-rodadas.xlsx')));
      button('Baixar resultados')!.click();
      expect(api.downloadAccountResults).toHaveBeenCalledWith('clearance', 'cnpj-1', 'pt-BR');
      expect(saved.calls.mostRecent().args[1]).toBe('resultados-cnpj-1-todas-as-rodadas.xlsx');

      fixture.destroy();
      api.getCompanyAccounts.calls.reset();
      signIn('hse-it');
      expect(button('Baixar resultados')).toBeUndefined();
    });
  });

  describe('closing the round', () => {
    function signIn(slug: string): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Empresa', company_slug: slug }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'someone';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    function button(text: string): HTMLButtonElement | undefined {
      return Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button')).find((item) =>
        item.textContent?.includes(text),
      ) as HTMLButtonElement | undefined;
    }

    const nextRounds = [
      {
        label: 'rodada-2',
        opened_on: '2026-11-30',
        closed_on: null,
        invited: 0,
        responded_percent: null,
        waiting_percent: null,
        latest_response_on: null,
      },
      {
        label: 'rodada-1',
        opened_on: '2026-08-03',
        closed_on: '2026-11-30',
        invited: 10,
        responded_percent: 100,
        waiting_percent: 0,
        latest_response_on: '2026-11-20',
      },
    ];

    it('asks first, then closes the admin round and shows the new one', () => {
      const component = signIn('internal');
      const root = fixture.nativeElement as HTMLElement;
      expect(root.querySelector('.close-box')).toBeNull();

      button('Encerrar a rodada atual')!.click();
      fixture.detectChanges();
      expect(root.querySelector('.close-box')?.textContent).toContain('Encerrar a rodada rodada-1 e abrir a próxima?');
      expect(api.closeCompanyRound).not.toHaveBeenCalled();

      button('Cancelar')!.click();
      fixture.detectChanges();
      expect(root.querySelector('.close-box')).toBeNull();
      expect(api.closeCompanyRound).not.toHaveBeenCalled();

      button('Encerrar a rodada atual')!.click();
      fixture.detectChanges();
      api.closeCompanyRound.and.returnValue(of({ closed_label: 'rodada-1', opened_label: 'rodada-2' }));
      api.getCompanyRounds.and.returnValue(of(nextRounds));
      button('Sim, encerrar')!.click();
      fixture.detectChanges();

      expect(api.closeCompanyRound).toHaveBeenCalledOnceWith('clearance');
      expect(component.selectedRound).toBe('rodada-2');
      expect(component.openRoundLabel()).toBe('rodada-2');
      expect(root.querySelector('.close-box')).toBeNull();
      expect(root.querySelector('.close-done')?.textContent).toContain('Rodada rodada-1 encerrada. A rodada rodada-2 está aberta.');
      expect(root.querySelector('#rounds-title')?.closest('section')?.textContent).toContain('rodada-2');
    });

    it('closes the round of one company from the accounts list', () => {
      api.getCompanyAccounts.and.returnValue(
        of([{ slug: 'cnpj-1', name: 'Acme Ltda', username: 'a@acme.com', email: 'a@acme.com', held: 0 }]),
      );
      signIn('internal');
      const root = fixture.nativeElement as HTMLElement;
      api.getCompanyAccounts.calls.reset();

      button('Encerrar rodada')!.click();
      fixture.detectChanges();
      expect(root.querySelector('.accounts .close-box')?.textContent).toContain('Encerrar a rodada aberta de Acme Ltda');

      api.closeAccountRound.and.returnValue(of({ closed_label: '3', opened_label: '4' }));
      button('Sim, encerrar')!.click();
      fixture.detectChanges();
      expect(api.closeAccountRound).toHaveBeenCalledOnceWith('clearance', 'cnpj-1');
      expect(api.closeCompanyRound).not.toHaveBeenCalled();
      expect(api.getCompanyAccounts).toHaveBeenCalledTimes(1);
      expect(root.querySelector('.accounts .close-done')?.textContent).toContain('Rodada 3 encerrada. A rodada 4 está aberta.');
    });

    it('says why a round cannot close yet, and leaves the question open', () => {
      const component = signIn('internal');
      const root = fixture.nativeElement as HTMLElement;
      button('Encerrar a rodada atual')!.click();
      api.closeCompanyRound.and.returnValue(
        throwError(
          () => new HttpErrorResponse({ status: 409, error: { detail: { code: 'unsent_invitations', count: 3 } } }),
        ),
      );
      component.confirmClose();
      fixture.detectChanges();
      expect(root.querySelector('.close-box [role="alert"]')?.textContent).toContain(
        'Ainda há 3 formulário(s) colocado(s) que não foram enviados',
      );
      expect(component.closeAsk).toBe('own');
      expect(component.closing).toBeFalse();
      expect(component.openRoundLabel()).toBe('rodada-1');
    });

    it('signs out on 401, and does not close twice while one is running', () => {
      const component = signIn('internal');
      component.askClose('own');
      api.closeCompanyRound.and.returnValue(NEVER_CLOSES);
      component.confirmClose();
      component.confirmClose();
      expect(api.closeCompanyRound).toHaveBeenCalledTimes(1);
      expect(component.closing).toBeTrue();

      component.closing = false;
      api.closeCompanyRound.and.returnValue(throwError(() => new HttpErrorResponse({ status: 401 })));
      component.confirmClose();
      expect(sessionStorage.getItem(PASSAGE_KEY)).toBeNull();
    });

    it('gives a company login no way to close a round', () => {
      signIn('hse-it');
      expect(button('Encerrar a rodada atual')).toBeUndefined();
      expect(button('Encerrar rodada')).toBeUndefined();
      expect((fixture.nativeElement as HTMLElement).querySelector('.close-box')).toBeNull();
    });
  });

  it('hides the company list from a company login', () => {
    api.loginCompany.and.returnValue(
      of({ success: true, passage: 'clearance', company_name: 'HSE-IT', company_slug: 'hse-it' }),
    );
    const component = create();
    fixture.detectChanges();
    component.username = 'artigo';
    component.password = 'secret';
    component.login();
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelector('#accounts-title')).toBeNull();
    expect(api.getCompanyAccounts).not.toHaveBeenCalled();
  });
});
