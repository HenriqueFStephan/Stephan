import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { I18nService } from '../../core/i18n';
import { HeaderComponent } from './header.component';

describe('HeaderComponent', () => {
  let fixture: ComponentFixture<HeaderComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [HeaderComponent],
      providers: [provideRouter([])],
    }).compileComponents();

    TestBed.inject(I18nService).setLang('pt-BR');
    fixture = TestBed.createComponent(HeaderComponent);
    fixture.detectChanges();
  });

  it('shows the request proposal CTA linking to contact (issue #23)', () => {
    const root = fixture.nativeElement as HTMLElement;
    const cta = root.querySelector('.header__button');
    expect(cta?.textContent?.trim()).toBe('Solicitar proposta');
    expect(cta?.getAttribute('href')).toBe('/contato');
  });

  it('shows the Campinas reach note beside the CTA (issue #23)', () => {
    const root = fixture.nativeElement as HTMLElement;
    const reach = root.querySelector('.header__reach');
    expect(reach?.textContent?.trim()).toBe(
      'Campinas/SP e online para empresas em todo o Brasil.',
    );
  });
});