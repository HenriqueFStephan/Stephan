import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { I18nService } from '../../core/i18n';
import { LegislationComponent } from './legislation.component';
import { NR1_NORM_PDF_URL, nr1SectionUrl } from './nr1';

describe('LegislationComponent', () => {
  let fixture: ComponentFixture<LegislationComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LegislationComponent],
      providers: [provideRouter([])],
    }).compileComponents();

    TestBed.inject(I18nService).setLang('pt-BR');
    fixture = TestBed.createComponent(LegislationComponent);
    fixture.detectChanges();
  });

  it('keeps the former home text as the introduction and lists the NR-1 chronology', () => {
    const root = fixture.nativeElement as HTMLElement;
    expect(root.querySelector('h1')?.textContent?.trim()).toBe('Acompanhe a legislação');
    expect(root.textContent).toContain('Portaria MTE nº 1.419, de 27 de agosto de 2024');
    expect(root.textContent).toContain('1.5.3.1.4º');
    expect(root.textContent).toContain('Portaria MTE nº 1.419/2024');
    expect(root.textContent).toContain('Portaria SEPRT nº 915/2019');

    const intro = root.querySelector('section:not(.updates)');
    const introLinks = Array.from(intro?.querySelectorAll('a') ?? []).map((anchor) =>
      anchor.getAttribute('href'),
    );
    expect(introLinks.length).toBe(10);
    expect(introLinks[0]).toBe(NR1_NORM_PDF_URL);
    expect(intro?.querySelectorAll('a.cite').length).toBe(9);
    expect(introLinks[1]).toBe(nr1SectionUrl({ page: 5, top: 265 }));
    expect(introLinks[7]).toBe(nr1SectionUrl({ page: 8, top: 603 }));
    expect(introLinks.slice(1).every((href) => href?.includes('#page='))).toBe(true);

    const updateLinks = Array.from(root.querySelectorAll('.updates a')).map((anchor) =>
      anchor.getAttribute('href'),
    );
    expect(updateLinks).toContain(
      'https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/seguranca-e-saude-no-trabalho/sst-portarias/2024/portaria-mte-no-1-419-nr-01-gro-nova-redacao.pdf',
    );
  });
});
