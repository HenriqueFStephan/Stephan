import { HttpErrorResponse, HttpHeaders, HttpResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { Observable, of, throwError } from 'rxjs';

import { ApiService } from '../../core/api.service';
import { I18nService } from '../../core/i18n';
import { CompanyOverview, InvitationRoster, RoundClosed, StepState } from '../../core/models';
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

function stepState(partial: Partial<StepState> = {}): StepState {
  return { waiting: 0, sent: 0, unplanned: 3, ready: 0, next_at: null, earliest: null, ...partial };
}

/** The open round as the server reports it: three people, a payment and the three steps. */
function roster(options: {
  payment: 'pending' | 'ready';
  video?: Partial<StepState>;
  form?: Partial<StepState>;
  reminder?: Partial<StepState>;
}): InvitationRoster {
  return {
    round_label: 'rodada-1',
    invited: 3,
    responded_percent: null,
    waiting_percent: null,
    unsent: [],
    payment: { status: options.payment, forms: 3, unit_cents: 1000, total_cents: 3000 },
    steps: {
      total: 3,
      video: stepState({ ready: 3, ...options.video }),
      form: stepState(options.form),
      reminder: stepState(options.reminder),
    },
  };
}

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
      'planCompanyStep',
      'cancelCompanyStep',
      'getTutorialVideo',
      'uploadCompanyInvitations',
      'quoteCompanyInvitations',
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
    expect(root.querySelector('#invite-title')?.textContent).toContain('1. Participantes');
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

  describe('the company page header', () => {
    function signIn(slug = 'hse-it'): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Acme Ltda', company_slug: slug }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'admin';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    it('shows the company name as the title, and nothing else in its place', () => {
      signIn();
      const root = fixture.nativeElement as HTMLElement;
      expect(root.querySelector('h1')?.textContent?.trim()).toBe('Acme Ltda');
      expect(root.textContent).not.toContain('Resultados do grupo');
    });

    it('no longer carries the long paragraph about how each line of the list is read', () => {
      signIn();
      expect((fixture.nativeElement as HTMLElement).textContent).not.toContain('Cada linha da lista');
    });
  });

  describe('step 1: the participants', () => {
    function signIn(slug = 'hse-it'): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Acme Ltda', company_slug: slug }),
      );
      const component = create();
      fixture.detectChanges();
      component.username = 'admin';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    const quote = {
      forms: 2,
      unit_cents: 1000,
      total_cents: 2000,
      provisional: true,
      methods: ['pix', 'boleto'],
      ignored_empty: 0,
      duplicates_in_file: [],
      already_invited: [],
      invalid: [],
      sections: [{ name: 'Vendas', contacts: 2 }],
      outside_section: 0,
      issues: [],
    };

    it('opens on step 1 with the title, the text and the way to the instructions', () => {
      const component = signIn();
      const root = fixture.nativeElement as HTMLElement;
      expect(component.inviteStep).toBe(1);
      const panel = root.querySelector('#step-one') as HTMLElement;
      expect(panel.getAttribute('aria-hidden')).toBe('false');
      expect(panel.querySelector('#invite-title')?.textContent?.trim()).toBe('1. Participantes');
      expect(panel.textContent).toContain('Faça o upload do arquivo com o contato por e-mail ou telefone');
      expect(panel.textContent).toContain('Veja as instruções para formatos aceitos.');
      expect(root.querySelector('#step-two')?.getAttribute('aria-hidden')).toBe('true');
      // The help button sits at the top right, in the same line as the title.
      const head = panel.querySelector('.flow__head') as HTMLElement;
      expect(head.querySelector('#invite-title')).not.toBeNull();
      const help = head.querySelector('.help-button') as HTMLElement;
      expect(help).not.toBeNull();
      expect(
        (head.querySelector('#invite-title') as Node).compareDocumentPosition(help) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    });

    it('shows no payment here: the count, the departments and the save button', () => {
      const component = signIn();
      component.preview = quote;
      fixture.detectChanges();
      const root = fixture.nativeElement as HTMLElement;
      const panel = root.querySelector('#step-one') as HTMLElement;
      expect(panel.textContent).toContain('Participantes por departamento');
      expect(panel.textContent).not.toContain('Seções do arquivo');
      expect(panel.textContent).toContain('2 participantes neste arquivo.');
      expect(panel.textContent).toContain('Salvar lista');
      expect(panel.textContent).not.toContain('Confirmar pagamento');
      expect(panel.textContent).not.toContain('Pular pagamento');
    });

    it('opens the formats window, explains every format, and closes it with Escape', () => {
      signIn();
      const root = fixture.nativeElement as HTMLElement;
      expect(root.querySelector('#help-overlay')).toBeNull();
      (root.querySelector('.help-button') as HTMLButtonElement).click();
      fixture.detectChanges();
      const dialog = root.querySelector('#help-overlay') as HTMLElement;
      expect(dialog.getAttribute('role')).toBe('dialog');
      expect(dialog.getAttribute('aria-modal')).toBe('true');
      for (const text of ['Excel (.xlsx)', 'CSV (.csv)', 'JSON (.json)', 'Departamentos']) {
        expect(dialog.textContent).toContain(text);
      }
      expect(dialog.textContent).toContain('+55 19 99999-0000');
      expect(dialog.textContent).toContain('5.000 linhas');
      expect(document.body.style.overflow).toBe('hidden');

      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      fixture.detectChanges();
      expect(root.querySelector('#help-overlay')).toBeNull();
      expect(document.body.style.overflow).toBe('');
    });

    it('has a single way into the formats window: no second button in the text', () => {
      signIn();
      const root = fixture.nativeElement as HTMLElement;
      expect(root.querySelectorAll('#step-one .help-button').length).toBe(1);
      expect(root.querySelector('#step-one .link')).toBeNull();
      expect(root.querySelector('#step-one')?.textContent).toContain('Veja as instruções para formatos aceitos.');
    });

    it('saves the list, and the card rolls on to step 2', () => {
      const component = signIn('internal');
      api.uploadCompanyInvitations.and.returnValue(
          of({
            round_label: 'rodada-1',
            accepted: 2,
            ignored_empty: 0,
            duplicates_in_file: [],
            already_invited: [],
            invalid: [],
            not_sent: [],
            not_configured: [],
            quote: {
              charge_id: 'c',
              forms: 2,
              unit_cents: 1000,
              total_cents: 2000,
              provisional: true,
              methods: ['pix'],
              method: '',
              charged: false,
            },
          }),
        );
      api.getCompanyInvitations.and.returnValue(of(roster({ payment: 'ready' })));
      const file = new File(['email\na@x.com\n'], 'lista.csv', { type: 'text/csv' });
      component.inviteFile = file;
      component.preview = quote;
      component.saveInvites(document.createElement('input'));
      fixture.detectChanges();
      expect(api.uploadCompanyInvitations).toHaveBeenCalledWith('clearance', file, '', true);
      expect(component.inviteStep).toBe(2);
      const root = fixture.nativeElement as HTMLElement;
      expect(root.querySelector('.flow__track')?.classList).toContain('flow__track--two');
      expect(root.querySelector('#step-two')?.getAttribute('aria-hidden')).toBe('false');
    });

    it('does not save a list with nobody in it', () => {
      const component = signIn();
      component.inviteFile = new File(['x'], 'lista.csv');
      component.preview = { ...quote, forms: 0 };
      component.saveInvites(document.createElement('input'));
      expect(api.uploadCompanyInvitations).not.toHaveBeenCalled();
    });
  });

  describe('step 2: sending', () => {
    function inDays(days: number): string {
      const when = new Date(Date.now() + days * 24 * 3600 * 1000);
      const pad = (value: number) => String(value).padStart(2, '0');
      return `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}T10:00`;
    }

    function signIn(data: InvitationRoster): CompanyComponent {
      api.loginCompany.and.returnValue(
        of({ success: true, passage: 'clearance', company_name: 'Acme Ltda', company_slug: 'hse-it' }),
      );
      api.getCompanyInvitations.and.returnValue(of(data));
      api.planCompanyStep.and.returnValue(
        of({ step: 'video', people: 3, at: '2026-12-07T12:00:00Z', immediate: true }),
      );
      api.cancelCompanyStep.and.returnValue(of({ step: 'video', people: 3 }));
      api.getTutorialVideo.and.returnValue(of(new Blob(['x'], { type: 'video/mp4' })));
      const component = create();
      fixture.detectChanges();
      component.username = 'admin';
      component.password = 'secret';
      component.login();
      fixture.detectChanges();
      return component;
    }

    function row(id: string): HTMLElement {
      return (fixture.nativeElement as HTMLElement).querySelector(`.step[data-step="${id}"]`) as HTMLElement;
    }

    function button(id: string, cls: string): HTMLButtonElement {
      return row(id).querySelector(cls) as HTMLButtonElement;
    }

    it('opens on step 2 when a list is already saved, and shows three rows in order', () => {
      const component = signIn(roster({ payment: 'ready' }));
      expect(component.inviteStep).toBe(2);
      const root = fixture.nativeElement as HTMLElement;
      expect(root.querySelector('#send-title')?.textContent?.trim()).toBe('2. Envio');
      const titles = Array.from(root.querySelectorAll('.step__title strong')).map((item) => item.textContent?.trim());
      expect(titles).toEqual(['1 - Vídeo tutorial', '2 - Formulário', '3 - Lembrete (opcional)']);
    });

    it('waits for payment: red dot, a way to pay, and every button off', () => {
      signIn(roster({ payment: 'pending' }));
      const root = fixture.nativeElement as HTMLElement;
      const status = root.querySelector('#pay-status') as HTMLElement;
      expect(status.textContent).toContain('Aguardando pagamento');
      expect(status.querySelector('.dot--red')).not.toBeNull();
      expect(status.querySelector('.dot--green')).toBeNull();
      expect(status.textContent).toContain('Efetuar Pagamento');
      for (const id of ['video', 'form', 'reminder']) {
        expect(button(id, '.step__send').disabled).toBeTrue();
        expect(button(id, '.step__plan').disabled).toBeTrue();
      }
    });

    it('opens the payment window from "Efetuar Pagamento"; it only shows the amount and the ways', () => {
      signIn(roster({ payment: 'pending' }));
      const root = fixture.nativeElement as HTMLElement;
      (root.querySelector('.status__pay') as HTMLButtonElement).click();
      fixture.detectChanges();
      const dialog = root.querySelector('#pay-overlay') as HTMLElement;
      expect(dialog.textContent).toContain('Pagamento');
      expect(dialog.textContent).toContain('3 formulários');
      expect(dialog.textContent).toContain('Pix');
      expect((dialog.querySelector('.button') as HTMLButtonElement).disabled).toBeTrue();
      (dialog.querySelector('.overlay__close') as HTMLButtonElement).click();
      fixture.detectChanges();
      expect(root.querySelector('#pay-overlay')).toBeNull();
    });

    it('goes green when paid: ready, no pay link, and the video row can go', () => {
      signIn(roster({ payment: 'ready' }));
      const root = fixture.nativeElement as HTMLElement;
      const status = root.querySelector('#pay-status') as HTMLElement;
      expect(status.textContent).toContain('Pronto para envio');
      expect(status.querySelector('.dot--green')).not.toBeNull();
      expect(status.querySelector('.status__pay')).toBeNull();
      expect(button('video', '.step__send').disabled).toBeFalse();
      expect(button('video', '.step__plan').disabled).toBeFalse();
    });

    it('keeps the form off until the video is planned, and the reminder off until the form is', () => {
      signIn(roster({ payment: 'ready' }));
      expect(button('form', '.step__send').disabled).toBeTrue();
      expect(button('reminder', '.step__send').disabled).toBeTrue();
      expect(row('form').textContent).toContain('Envie ou programe o vídeo primeiro.');
      expect(row('reminder').textContent).toContain('Envie ou programe o formulário primeiro.');
    });

    it('puts the "send the video first" warning in red, in the same line as the row state', () => {
      signIn(roster({ payment: 'ready' }));
      const state = row('form').querySelector('.step__state') as HTMLElement;
      const warning = state.querySelector('.step__block') as HTMLElement;
      expect(warning.textContent?.trim()).toBe('Envie ou programe o vídeo primeiro.');
      expect(state.textContent).toContain('Ainda não enviado.');
      expect(row('form').querySelector('.step__hint')).toBeNull();
      expect(getComputedStyle(warning).color).not.toBe(getComputedStyle(state).color);
    });

    it('lets only the admin simulate "waiting for payment" to try the flow', () => {
      const component = signIn(roster({ payment: 'ready' }));
      const root = fixture.nativeElement as HTMLElement;
      // A company login has no such switch, and setting it does nothing.
      expect(root.querySelector('.simulate')).toBeNull();
      component.simulatePending = true;
      expect(component.payReady).toBeTrue();

      component.companySlug = 'internal';
      fixture.detectChanges();
      const toggle = root.querySelector('.simulate input') as HTMLInputElement;
      expect(toggle).not.toBeNull();
      expect(component.payReady).toBeFalse();
      const status = root.querySelector('#pay-status') as HTMLElement;
      expect(status.textContent).toContain('Aguardando pagamento');
      expect(status.querySelector('.dot--red')).not.toBeNull();
      expect(button('video', '.step__send').disabled).toBeTrue();

      component.simulatePending = false;
      fixture.detectChanges();
      expect(status.textContent).toContain('Pronto para envio');
      expect(button('video', '.step__send').disabled).toBeFalse();
    });

    it('lets the form go once the video is planned', () => {
      signIn(
        roster({
          payment: 'ready',
          video: { waiting: 3, unplanned: 0, next_at: '2099-01-01T12:00:00Z' },
          form: { ready: 3, earliest: '2099-01-01T12:00:00Z' },
        }),
      );
      expect(button('form', '.step__send').disabled).toBeFalse();
      expect(row('form').textContent).not.toContain('Envie ou programe o vídeo primeiro.');
    });

    it('sends the video now', () => {
      const component = signIn(roster({ payment: 'ready' }));
      button('video', '.step__send').click();
      fixture.detectChanges();
      expect(api.planCompanyStep).toHaveBeenCalledWith('clearance', { step: 'video', mode: 'now' });
      expect(component.stepBusy).toBe('');
    });

    it('programs a send for a chosen time, and asks for one first', () => {
      const component = signIn(roster({ payment: 'ready' }));
      button('video', '.step__plan').click();
      fixture.detectChanges();
      expect(row('video').querySelector('.step__plan-form')).not.toBeNull();

      component.stepAt = '';
      component.confirmSchedule('video');
      expect(component.stepErrorKey).toBe('company.stepNeedTime');
      expect(api.planCompanyStep).not.toHaveBeenCalled();

      component.stepAt = '2020-01-01T09:00';
      component.confirmSchedule('video');
      expect(component.stepErrorKey).toBe('company.sendPast');

      component.stepAt = inDays(3);
      component.confirmSchedule('video');
      fixture.detectChanges();
      expect(api.planCompanyStep).toHaveBeenCalledWith('clearance', {
        step: 'video',
        mode: 'schedule',
        at: new Date(inDays(3)).toISOString(),
      });
      expect(component.stepOpen).toBe('');
    });

    it('turns the schedule button into a cancel once the send is scheduled', () => {
      signIn(
        roster({ payment: 'ready', video: { waiting: 3, unplanned: 0, next_at: '2099-01-05T12:00:00Z' } }),
      );
      expect(row('video').querySelector('.step__plan')).toBeNull();
      expect(row('video').textContent).toContain('Programado para');
      const cancel = button('video', '.step__cancel');
      expect(cancel.textContent).toContain('Cancelar programação');
      cancel.click();
      fixture.detectChanges();
      expect(api.cancelCompanyStep).toHaveBeenCalledWith('clearance', 'video');
    });

    it('says a row is sent once everyone has it, and offers nothing more there', () => {
      signIn(roster({ payment: 'ready', video: { sent: 3, unplanned: 0 } }));
      expect(row('video').textContent).toContain('Enviado para 3 participantes.');
      expect(button('video', '.step__send').disabled).toBeTrue();
      expect(button('video', '.step__cancel') ?? null).toBeNull();
    });

    it('refuses a reminder sooner than two days after the form, and takes one after', () => {
      const component = signIn(
        roster({
          payment: 'ready',
          video: { sent: 3, unplanned: 0 },
          form: { waiting: 3, unplanned: 0, next_at: new Date().toISOString() },
          reminder: { ready: 3, earliest: new Date(Date.now() + 2 * 24 * 3600 * 1000).toISOString() },
        }),
      );
      expect(button('reminder', '.step__plan').disabled).toBeFalse();
      expect(row('reminder').textContent).toContain('O lembrete só pode sair a partir de');
      component.openSchedule('reminder');
      component.stepAt = inDays(1);
      component.confirmSchedule('reminder');
      expect(component.stepErrorKey).toBe('company.stepTooSoon');
      expect(api.planCompanyStep).not.toHaveBeenCalled();

      component.stepAt = inDays(5);
      component.confirmSchedule('reminder');
      expect(api.planCompanyStep).toHaveBeenCalledTimes(1);
      expect((api.planCompanyStep as jasmine.Spy).calls.mostRecent().args[1].step).toBe('reminder');
    });

    it('explains what the server refused, in plain words', () => {
      const cases: Array<[string, string]> = [
        ['payment_pending', 'company.stepPaymentPending'],
        ['video_first', 'company.stepNeedVideo'],
        ['too_soon', 'company.stepTooSoon'],
        ['later_step_planned', 'company.stepLaterPlanned'],
        ['video_not_configured', 'company.sendNoVideo'],
      ];
      const component = signIn(roster({ payment: 'ready' }));
      for (const [code, key] of cases) {
        (api.planCompanyStep as jasmine.Spy).and.returnValue(
          throwError(() => new HttpErrorResponse({ status: 409, error: { detail: { code } } })),
        );
        component.sendStepNow('video');
        expect(component.stepErrorKey).withContext(code).toBe(key);
        expect(component.stepBusy).toBe('');
      }
    });

    it('signs out on 401', () => {
      const component = signIn(roster({ payment: 'ready' }));
      (api.planCompanyStep as jasmine.Spy).and.returnValue(throwError(() => new HttpErrorResponse({ status: 401 })));
      component.sendStepNow('video');
      expect(component.phase).toBe('login');
    });

    it('expands a row with its text: the video, the form brief and the reminder previews', () => {
      const component = signIn(roster({ payment: 'ready' }));
      expect(row('video').querySelector('.step__body')).toBeNull();

      (button('video', '.step__toggle')).click();
      fixture.detectChanges();
      expect(api.getTutorialVideo).toHaveBeenCalledWith('clearance');
      expect(row('video').querySelector('video')).not.toBeNull();
      expect(row('video').textContent).toContain(
        'Enviamos um curto vídeo tutorial para os participantes, para informá-los sobre o processo.',
      );
      expect(button('video', '.step__toggle').getAttribute('aria-expanded')).toBe('true');

      button('form', '.step__toggle').click();
      fixture.detectChanges();
      expect(row('video').querySelector('.step__body')).toBeNull();
      expect(row('form').textContent).toContain('35 perguntas');
      expect(row('form').textContent).toContain('Não pode ser enviado antes do vídeo.');

      button('reminder', '.step__toggle').click();
      fixture.detectChanges();
      const body = row('reminder').querySelector('.step__body') as HTMLElement;
      expect(body.querySelector('.mail')).not.toBeNull();
      expect(body.querySelector('.wa')).not.toBeNull();
      expect(body.textContent).toContain('Este lembrete vai para todos os participantes');
      expect(body.textContent).toContain('Não pode ser enviado menos de 2 dias depois do formulário.');
      expect(component.expandedRow).toBe('reminder');
    });

    it('says when the video cannot be shown, instead of an empty player', () => {
      signIn(roster({ payment: 'ready' }));
      (api.getTutorialVideo as jasmine.Spy).and.returnValue(
        throwError(() => new HttpErrorResponse({ status: 404 })),
      );
      button('video', '.step__toggle').click();
      fixture.detectChanges();
      expect(row('video').querySelector('video')).toBeNull();
      expect(row('video').textContent).toContain('Não foi possível mostrar o vídeo agora.');
    });

    it('can go back to step 1 and forward again', () => {
      const component = signIn(roster({ payment: 'ready' }));
      const root = fixture.nativeElement as HTMLElement;
      // The way back sits at the bottom of the card, with its note.
      const back = root.querySelector('#step-two .flow__back') as HTMLElement;
      expect(back.textContent).toContain('Após efetuado o pagamento, não é possível trocar a lista.');
      expect(back.querySelector('#back-to-list')).not.toBeNull();
      (back.querySelector('#back-to-list') as HTMLButtonElement).click();
      fixture.detectChanges();
      expect(component.inviteStep).toBe(1);
      // A fresh read of the round does not pull the company back once it chose.
      component.goToStep(1);
      expect(component.inviteStep).toBe(1);
      (root.querySelector('#go-send') as HTMLButtonElement).click();
      fixture.detectChanges();
      expect(component.inviteStep).toBe(2);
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
      expect(report.textContent).toContain('Fora de qualquer departamento');
      expect(report.textContent).toContain('2 contatos estão antes da primeira seção');
    });

    it('explains a malformed section row and stores nothing', () => {
      const component = signIn();
      (component as unknown as { applyInviteError(err: HttpErrorResponse): void }).applyInviteError(
        new HttpErrorResponse({ status: 400, error: { detail: { code: 'bad_section', columns: ['[Loja'] } } }),
      );
      fixture.detectChanges();
      const alert = (fixture.nativeElement as HTMLElement).querySelector('#step-one [role="alert"]');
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
