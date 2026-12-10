import { ComponentFixture, TestBed, fakeAsync, tick } from '@angular/core/testing';

import { ModeloqComponent } from './modeloq.component';
import { tclePlainText } from './tcle';

describe('ModeloqComponent', () => {
  let fixture: ComponentFixture<ModeloqComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ModeloqComponent],
    }).compileComponents();
    fixture = TestBed.createComponent(ModeloqComponent);
    fixture.detectChanges();
  });

  function text(): string {
    return fixture.nativeElement.textContent as string;
  }

  it('keeps the saved term aligned with the page, including both choices', () => {
    const saved = tclePlainText();
    expect(saved).toContain('03550126.0.0000.5404');
    expect(saved).toContain('Celso Stephan e Renata Cristina Sobral Stephan');
    expect(saved).toContain('( ) Concordo em participar desta pesquisa');
    expect(saved).toContain('( ) Não concordo em participar da pesquisa');
    expect(saved).toContain('Celso Stephan.');
    expect(text()).toContain('03550126.0.0000.5404');
    expect(text()).toContain('SALVAR');
  });

  it('stops when the person does not agree, and returns to the term', () => {
    const decline = fixture.nativeElement.querySelector('input[value="decline"]') as HTMLInputElement;
    decline.click();
    fixture.detectChanges();
    const next = fixture.nativeElement.querySelector('.button') as HTMLButtonElement;
    expect(next.textContent).toContain('Confirmar');
    next.click();
    fixture.detectChanges();
    expect(text()).toContain('Você decidiu não participar desta pesquisa.');

    const back = fixture.nativeElement.querySelector('.text') as HTMLButtonElement;
    back.click();
    fixture.detectChanges();
    expect(text()).toContain('TERMO DE CONSENTIMENTO LIVRE E ESCLARECIDO');
  });

  it('opens Anexo B after agreement, then the first HSE item', fakeAsync(() => {
    const next = fixture.nativeElement.querySelector('.button') as HTMLButtonElement;
    expect(next.disabled).toBeTrue();

    const agree = fixture.nativeElement.querySelector('input[value="agree"]') as HTMLInputElement;
    agree.click();
    fixture.detectChanges();
    next.click();
    fixture.detectChanges();

    expect(text()).toContain('Anexo B — Questionário Sociodemográfico e Ocupacional');
    expect(text()).toContain('Idade (em anos completos)');
    expect(text()).toContain('Prefiro não responder');
    expect(text()).toContain('Modelo híbrido');
    expect(text()).not.toContain('Sei claramente o que é esperado de mim no trabalho.');

    const proceed = fixture.nativeElement.querySelector('button[type="submit"]') as HTMLButtonElement;
    proceed.click();
    fixture.detectChanges();
    expect(text()).toContain('Responda este item para continuar.');

    const host: HTMLElement = fixture.nativeElement;
    (host.querySelector('input[name="age_years"]') as HTMLInputElement).value = '42';
    host.querySelector('input[name="age_years"]')?.dispatchEvent(new Event('input'));
    (host.querySelector('input[name="education_years"]') as HTMLInputElement).value = '16';
    host.querySelector('input[name="education_years"]')?.dispatchEvent(new Event('input'));
    (host.querySelector('input[name="tenure_months"]') as HTMLInputElement).value = '24';
    host.querySelector('input[name="tenure_months"]')?.dispatchEvent(new Event('input'));
    const state = host.querySelector('select[name="state"]') as HTMLSelectElement;
    state.value = 'SP';
    state.dispatchEvent(new Event('change'));
    for (const [name, value] of [
      ['gender', 'female'],
      ['sector', 'education'],
      ['contract', 'clt'],
      ['remote', 'hybrid'],
    ] as const) {
      const radio = host.querySelector(`input[name="${name}"][value="${value}"]`) as HTMLInputElement;
      radio.click();
    }
    fixture.detectChanges();
    proceed.click();
    fixture.detectChanges();

    expect(text()).toContain('1 de 35');
    expect(text()).toContain('Sei claramente o que é esperado de mim no trabalho.');
    expect(text()).toContain('Nunca');

    const choice = host.querySelector('.choice') as HTMLButtonElement;
    choice.click();
    tick(200);
    fixture.detectChanges();
    expect(text()).toContain('2 de 35');
  }));
});
