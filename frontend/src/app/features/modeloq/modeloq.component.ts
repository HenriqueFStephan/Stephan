import { CommonModule } from '@angular/common';
import { Component, HostListener, OnDestroy } from '@angular/core';
import {
  Band,
  DIMENSIONS,
  DimensionId,
  DimensionScore,
  HSE_ITEMS,
  HseItem,
  SCALE_LABELS,
  formatMean,
  scoreHse,
} from '../tool/hse-it';
import { BRAZIL_STATES, SOCIO_FIELDS, SocioField } from './socio';
import { TCLE_BLOCKS, TcleBlock, tclePlainText } from './tcle';

type Phase = 'consent' | 'declined' | 'socio' | 'ask' | 'results';
type Consent = '' | 'agree' | 'decline';

const ADVANCE_MS = 180;

/**
 * UNICAMP revalidation of the HSE-IT at /modeloq.
 * The 35 items are the same instrument as /tool. This page is not a company
 * campaign: it does not take an invitation token and it does not post.
 */
@Component({
  selector: 'app-modeloq',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './modeloq.component.html',
  styleUrls: ['../tool/tool.component.scss', './modeloq.component.scss'],
})
export class ModeloqComponent implements OnDestroy {
  readonly tcle = TCLE_BLOCKS;
  readonly fields = SOCIO_FIELDS;
  readonly states = BRAZIL_STATES;
  readonly items = HSE_ITEMS;

  phase: Phase = 'consent';
  consent: Consent = '';
  socio: Record<string, string> = {};
  socioTried = false;
  index = 0;
  answers: (number | null)[] = Array(HSE_ITEMS.length).fill(null);
  scores: DimensionScore[] = [];
  copied = false;
  summaryText = '';

  private advanceTimer: number | null = null;

  ngOnDestroy(): void {
    this.clearAdvance();
  }

  isWeb(href: string): boolean {
    return href.startsWith('http');
  }

  onConsent(event: Event): void {
    const input = event.target as HTMLInputElement | null;
    this.consent = input?.value === 'decline' ? 'decline' : 'agree';
  }

  continueFromTerm(): void {
    if (this.consent === 'agree') {
      this.phase = 'socio';
      this.reveal();
      return;
    }
    if (this.consent === 'decline') {
      this.phase = 'declined';
      this.reveal();
    }
  }

  backToTerm(): void {
    this.phase = 'consent';
    this.reveal();
  }

  setText(id: string, event: Event): void {
    const input = event.target as HTMLInputElement | HTMLSelectElement | null;
    this.socio[id] = input?.value ?? '';
  }

  setChoice(id: string, value: string): void {
    this.socio[id] = value;
  }

  errorFor(field: SocioField): string {
    const value = (this.socio[field.id] || '').trim();
    if (!value) {
      return 'Responda este item para continuar.';
    }
    if (field.kind === 'number') {
      if (!/^\d+$/.test(value)) {
        return 'Use um número inteiro.';
      }
      const number = Number(value);
      if (
        (field.min != null && number < field.min) ||
        (field.max != null && number > field.max)
      ) {
        return 'Confira este número.';
      }
    }
    if (field.kind === 'state' && !this.states.some((state) => state.id === value)) {
      return 'Escolha um estado.';
    }
    if (
      field.kind === 'choice' &&
      !field.options?.some((option) => option.id === value)
    ) {
      return 'Escolha uma opção.';
    }
    return '';
  }

  continueSocio(): void {
    this.socioTried = true;
    if (this.fields.some((field) => this.errorFor(field))) {
      return;
    }
    this.phase = 'ask';
    this.index = 0;
    this.reveal();
  }

  backFromAsk(): void {
    this.clearAdvance();
    if (this.index > 0) {
      this.index -= 1;
    } else {
      this.phase = 'socio';
    }
    this.reveal();
  }

  get current(): HseItem {
    return this.items[this.index];
  }

  choose(value: number): void {
    this.answers[this.index] = value;
    this.copied = false;
    if (this.index >= this.items.length - 1) {
      this.clearAdvance();
      return;
    }
    this.clearAdvance();
    this.advanceTimer = window.setTimeout(() => {
      this.advanceTimer = null;
      if (this.index < this.items.length - 1) {
        this.index += 1;
        this.reveal();
      }
    }, ADVANCE_MS);
  }

  finish(): void {
    if (this.answers.some((value) => value == null)) {
      return;
    }
    this.clearAdvance();
    this.scores = scoreHse(this.answers as number[]);
    this.phase = 'results';
    this.copied = false;
    this.summaryText = '';
    this.reveal();
  }

  async copySummary(): Promise<void> {
    const lines = ['HSE-IT — revalidação', ''];
    for (const score of this.scores) {
      lines.push(`${DIMENSIONS[score.id].pt}: ${formatMean(score.mean, 'pt-BR')}`);
    }
    const text = lines.join('\n');
    this.summaryText = '';
    try {
      await navigator.clipboard.writeText(text);
      this.copied = true;
    } catch {
      this.copied = false;
      this.summaryText = text;
    }
  }

  scaleLabels(item: HseItem): readonly string[] {
    return SCALE_LABELS[item.scale]['pt-BR'];
  }

  dimensionName(id: DimensionId): string {
    return DIMENSIONS[id].pt;
  }

  dimensionAbout(id: DimensionId): string {
    return DIMENSIONS[id].aboutPt;
  }

  meanText(mean: number): string {
    return formatMean(mean, 'pt-BR');
  }

  stripeName(band: Band): string {
    const names: Record<Band, string> = {
      urgent: 'Preto',
      improve: 'Vermelho',
      good: 'Amarelo',
      maintain: 'Verde',
    };
    return names[band];
  }

  saveTerm(): void {
    const blob = new Blob(['\uFEFF', tclePlainText()], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'TCLE-revalidacao-HSE-IT.txt';
    link.click();
    URL.revokeObjectURL(url);
  }

  trackBlock(index: number, item: TcleBlock): string {
    return `${item.kind}-${index}`;
  }

  @HostListener('window:beforeunload', ['$event'])
  onLeave(event: BeforeUnloadEvent): void {
    if (this.phase === 'ask') {
      event.preventDefault();
      event.returnValue = '';
      return;
    }
    if (this.phase === 'socio' && Object.values(this.socio).some((value) => value.trim())) {
      event.preventDefault();
      event.returnValue = '';
    }
  }

  @HostListener('window:keydown', ['$event'])
  onKey(event: KeyboardEvent): void {
    if (this.phase !== 'ask') {
      return;
    }
    const target = event.target as HTMLElement | null;
    if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT')) {
      return;
    }
    if (event.key >= '1' && event.key <= '5') {
      event.preventDefault();
      this.choose(Number(event.key));
      return;
    }
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      this.backFromAsk();
      return;
    }
    if (
      event.key === 'ArrowRight' &&
      this.answers[this.index] != null &&
      this.index < this.items.length - 1
    ) {
      event.preventDefault();
      this.clearAdvance();
      this.index += 1;
      this.reveal();
    }
  }

  private reveal(): void {
    if (typeof window === 'undefined') {
      return;
    }
    window.scrollTo(0, 0);
  }

  private clearAdvance(): void {
    if (this.advanceTimer != null) {
      window.clearTimeout(this.advanceTimer);
      this.advanceTimer = null;
    }
  }
}
