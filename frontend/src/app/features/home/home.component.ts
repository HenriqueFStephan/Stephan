import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n';

/** Research trajectory citations (home research section, issue #20). */
export const HOME_RESEARCH_LINKS = {
  thesis: 'https://repositorio.unicamp.br/acervo/detalhe/947379',
  rbmt2017: 'https://rbmt.org.br/Content/pdf/v15n1a08.pdf',
  rbmt2018:
    'https://www.rbmt.org.br/details/292/pt-BR/burnout-e-a-organizacao-do-trabalho-na-enfermagem',
  site: 'https://www.renatasobralpsicologa.com.br',
} as const;

type MethodStep = {
  index: string;
  image: string;
  layout: 'text-first' | 'image-first';
  titleKey: string;
  bodyKey: string;
};

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [CommonModule, RouterLink, TranslatePipe],
  templateUrl: './home.component.html',
  styleUrls: ['./home.component.scss'],
})
export class HomeComponent implements OnInit, OnDestroy {
  ngOnInit(): void {
    if (typeof document !== 'undefined') {
      document.documentElement.dataset['page'] = 'landing';
    }
  }

  ngOnDestroy(): void {
    if (typeof document !== 'undefined') {
      delete document.documentElement.dataset['page'];
    }
  }

  readonly dimensions = [1, 2, 3, 4, 5, 6, 7] as const;
  readonly stats = [1, 2, 3] as const;
  readonly statSources = {
    1: 'https://www.gov.br/previdencia/pt-br/noticias/2026/janeiro/previdencia-social-concede-546-254-beneficios-por-incapacidade-temporaria-por-transtornos-mentais-e-comportamentais',
    2: 'https://www.ilo.org/resource/news/840000-deaths-year-linked-psychosocial-risks-work',
    3: 'https://www.anamt.org.br/portal/2026/01/27/levantamento-anamt-com-dados-oficiais-do-inss-revela-crescimento-dos-afastamentos-decorrentes-de-problemas-de-saude-mental-entre-2023-e-2025/',
  } as const;
  readonly gains = [1, 2, 3, 4, 5, 6] as const;
  readonly researchLinks = HOME_RESEARCH_LINKS;
  readonly deliverables = [1, 2, 3, 4, 5, 6] as const;
  readonly diffReasons = [1, 2] as const;
  readonly diffReturns = [1, 2, 3, 4] as const;

  readonly methodSteps: MethodStep[] = [
    {
      index: '01',
      image: 'assets/method/method-hse.jpg',
      layout: 'text-first',
      titleKey: 'home.method.step1.title',
      bodyKey: 'home.method.step1.body',
    },
    {
      index: '02',
      image: 'assets/method/method-reading.jpg',
      layout: 'image-first',
      titleKey: 'home.method.step2.title',
      bodyKey: 'home.method.step2.body',
    },
    {
      index: '03',
      image: 'assets/method/method-listen.jpg',
      layout: 'text-first',
      titleKey: 'home.method.step3.title',
      bodyKey: 'home.method.step3.body',
    },
  ];

  dimensionKey(index: number, field: 'title' | 'body'): string {
    return `home.dim.${index}.${field}`;
  }

  statKey(index: number, field: 'value' | 'label' | 'body' | 'source'): string {
    return `home.stat.${index}.${field}`;
  }

  statSource(index: 1 | 2 | 3): string {
    return this.statSources[index];
  }

  gainKey(index: number, field: 'title' | 'body'): string {
    return `home.gain.${index}.${field}`;
  }

  deliverKey(index: number): string {
    return `home.deliver.item.${index}`;
  }

  diffReasonKey(index: number, field: 'title' | 'body'): string {
    return `home.method.diffWhy.${index}.${field}`;
  }

  diffReturnKey(index: number, field: 'title' | 'body'): string {
    return `home.method.diffRoi.${index}.${field}`;
  }
}
