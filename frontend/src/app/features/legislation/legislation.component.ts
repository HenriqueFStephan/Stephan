import { CommonModule } from '@angular/common';
import {
  AfterViewInit,
  ChangeDetectorRef,
  Component,
  ElementRef,
  HostListener,
  NgZone,
  OnDestroy,
  QueryList,
  ViewChild,
  ViewChildren,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { I18nService, Lang, TranslatePipe } from '../../core/i18n';
import updatesFile from './law-updates.json';
import { NR1_NORM_PDF_URL, Nr1Cite, nr1SectionUrl } from './nr1';

interface LawCopy {
  title: string;
  body: string;
}

export interface LawUpdate {
  id: string;
  date: string;
  url: string;
  pt: LawCopy;
  en: LawCopy;
}

interface NormItem {
  bodyKey: string;
  cites: readonly Nr1Cite[];
}

@Component({
  selector: 'app-legislation',
  standalone: true,
  imports: [CommonModule, RouterLink, TranslatePipe],
  templateUrl: './legislation.component.html',
  styleUrls: ['./legislation.component.scss'],
})
export class LegislationComponent implements AfterViewInit, OnDestroy {
  readonly nr1NormPdfUrl = NR1_NORM_PDF_URL;
  readonly updates = (updatesFile.updates as LawUpdate[]).slice();
  readonly checked = typeof updatesFile.checked === 'string' ? updatesFile.checked : '';
  selected = 0;
  dragging = false;

  private position = 0;
  private goal = 0;
  private velocity = 0;
  private radiusPx = 384;
  private stepPx = 248;
  private raf = 0;
  private running = false;
  private lastFrame = 0;
  private snapTimer = 0;
  private dragLastY = 0;
  private dragLastTime = 0;
  private dragMoved = 0;
  private lastWheel = 0;
  private resizeObserver?: ResizeObserver;

  @ViewChild('wheel') private wheel?: ElementRef<HTMLElement>;
  @ViewChild('arc') private arc?: ElementRef<HTMLElement>;
  @ViewChildren('entry') private entries?: QueryList<ElementRef<HTMLElement>>;
  readonly normItems: readonly NormItem[] = [
    { bodyKey: 'home.norm.item.1.body', cites: [{ label: '1.5.3.1.4º', page: 5, top: 265 }] },
    { bodyKey: 'home.norm.item.2.body', cites: [{ label: '1.5.3.2.1', page: 5, top: 506 }] },
    {
      bodyKey: 'home.norm.item.3.body',
      cites: [
        { label: '1.5.4.4.2.1', page: 7, top: 148 },
        { label: '1.5.4.4.2.2', page: 7, top: 191 },
      ],
    },
    {
      bodyKey: 'home.norm.item.4.body',
      cites: [
        { label: '1.5.7.1', page: 10, top: 262 },
        { label: '1.5.7.3.2º', page: 10, top: 523 },
      ],
    },
    { bodyKey: 'home.norm.item.5.body', cites: [{ label: '1.5.5.2', page: 8, top: 603 }] },
    {
      bodyKey: 'home.norm.item.6.body',
      cites: [
        { label: '1.5.3.3', page: 5, top: 550 },
        { label: '1.5.7.2.1', page: 10, top: 391 },
      ],
    },
  ];

  constructor(
    private readonly i18n: I18nService,
    private readonly cd: ChangeDetectorRef,
    private readonly zone: NgZone,
  ) {}

  ngAfterViewInit(): void {
    this.readMetrics();
    this.paint();
    this.wheel?.nativeElement.addEventListener('wheel', this.onWheel, { passive: false });
    if (this.wheel && typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => this.readMetrics());
      this.resizeObserver.observe(this.wheel.nativeElement);
    }
  }

  ngOnDestroy(): void {
    this.wheel?.nativeElement.removeEventListener('wheel', this.onWheel);
    this.resizeObserver?.disconnect();
    cancelAnimationFrame(this.raf);
    window.clearTimeout(this.snapTimer);
  }

  @HostListener('window:resize')
  onResize(): void {
    this.readMetrics();
  }

  trackUpdate(_index: number, item: LawUpdate): string {
    return item.id;
  }

  itemTransform(index: number): string {
    const angle = (index - this.position) * this.angleStep();
    const x = this.radiusPx * (Math.cos(angle) - 1);
    const y = this.radiusPx * Math.sin(angle);
    return `translate3d(${x}px, calc(${y}px - var(--anchor)), 0)`;
  }

  itemOpacity(index: number): number {
    const distance = Math.abs(index - this.position);
    return Math.max(0, 1 - distance * 0.52);
  }

  itemPointer(index: number): string {
    return Math.abs(index - this.position) > 1.4 ? 'none' : 'auto';
  }

  step(direction: number): void {
    window.clearTimeout(this.snapTimer);
    this.velocity = 0;
    this.seek(Math.round(this.position) + direction);
  }

  onKeydown(event: KeyboardEvent): void {
    const max = this.updates.length - 1;
    if (event.key === 'ArrowDown' || event.key === 'PageDown') {
      event.preventDefault();
      this.step(1);
    } else if (event.key === 'ArrowUp' || event.key === 'PageUp') {
      event.preventDefault();
      this.step(-1);
    } else if (event.key === 'Home') {
      event.preventDefault();
      this.seek(0);
    } else if (event.key === 'End') {
      event.preventDefault();
      this.seek(max);
    }
  }

  onPointerDown(event: PointerEvent): void {
    if (event.button !== 0) {
      return;
    }
    const target = event.target as HTMLElement | null;
    if (target?.closest('a, button')) {
      return;
    }
    this.dragging = true;
    this.dragMoved = 0;
    this.dragLastY = event.clientY;
    this.dragLastTime = performance.now();
    this.velocity = 0;
    window.clearTimeout(this.snapTimer);
    cancelAnimationFrame(this.raf);
    this.running = false;
    this.wheel?.nativeElement.setPointerCapture(event.pointerId);
  }

  onPointerMove(event: PointerEvent): void {
    if (!this.dragging) {
      return;
    }
    const now = performance.now();
    const dy = event.clientY - this.dragLastY;
    const dt = Math.max(0.008, (now - this.dragLastTime) / 1000);
    this.dragLastY = event.clientY;
    this.dragLastTime = now;
    this.dragMoved += Math.abs(dy);
    const next = this.clamp(this.position - dy / this.stepPx);
    this.velocity = Math.max(-14, Math.min(14, (next - this.position) / dt));
    this.position = next;
    this.goal = next;
    this.paint();
  }

  onPointerUp(event: PointerEvent): void {
    if (!this.dragging) {
      return;
    }
    this.dragging = false;
    if (this.dragMoved < 8) {
      const item = (event.target as HTMLElement | null)?.closest('.wheel__item');
      const index = Number(item?.getAttribute('data-index'));
      this.seek(Number.isFinite(index) ? index : this.selected);
      return;
    }
    this.goal = this.clamp(this.position + this.velocity * 0.11);
    this.armSettle();
    this.kick();
  }

  private readonly onWheel = (event: WheelEvent): void => {
    const delta = this.wheelDelta(event);
    const atStart = this.goal <= 0.001 && delta < 0;
    const atEnd = this.goal >= this.updates.length - 1 - 0.001 && delta > 0;
    if (atStart || atEnd) {
      return;
    }
    event.preventDefault();
    this.goal = this.clamp(this.goal + delta);
    this.armSettle();
    this.kick();
  };

  private wheelDelta(event: WheelEvent): number {
    const now = performance.now();
    const burst = now - this.lastWheel < 50;
    this.lastWheel = now;
    if (event.deltaMode === 1) {
      return Math.sign(event.deltaY) * Math.min(2, Math.abs(event.deltaY));
    }
    if (event.deltaMode === 2) {
      return Math.sign(event.deltaY);
    }
    if (!burst && Math.abs(event.deltaY) >= 40) {
      return Math.sign(event.deltaY) * Math.min(2, Math.max(1, Math.round(Math.abs(event.deltaY) / 100)));
    }
    return event.deltaY / Math.max(180, this.stepPx);
  }

  private seek(index: number): void {
    this.goal = this.clamp(index);
    if (this.prefersReducedMotion()) {
      this.position = this.goal;
      this.velocity = 0;
      this.paint();
      return;
    }
    this.kick();
  }

  private armSettle(): void {
    window.clearTimeout(this.snapTimer);
    this.snapTimer = window.setTimeout(() => {
      this.goal = this.clamp(Math.round(this.goal));
      this.kick();
    }, 160);
  }

  private kick(): void {
    if (this.running) {
      return;
    }
    this.running = true;
    this.lastFrame = performance.now();
    this.zone.runOutsideAngular(() => {
      this.raf = requestAnimationFrame(this.frame);
    });
  }

  private readonly frame = (now: number): void => {
    const dt = Math.min(0.034, Math.max(0.001, (now - this.lastFrame) / 1000));
    this.lastFrame = now;
    const omega = 13;
    const delta = this.goal - this.position;
    const accel = omega * omega * delta - 2 * omega * this.velocity;
    this.velocity += accel * dt;
    this.position += this.velocity * dt;
    if (Math.abs(delta) < 0.0008 && Math.abs(this.velocity) < 0.01) {
      this.position = this.goal;
      this.velocity = 0;
      this.running = false;
      this.paint();
      return;
    }
    this.paint();
    this.raf = requestAnimationFrame(this.frame);
  };

  private paint(): void {
    const nodes = this.entries?.toArray() ?? [];
    nodes.forEach((ref, index) => {
      const el = ref.nativeElement;
      el.style.transform = this.itemTransform(index);
      el.style.opacity = String(this.itemOpacity(index));
      el.style.pointerEvents = this.itemPointer(index);
    });
    const next = Math.round(this.clamp(this.position));
    if (next === this.selected) {
      return;
    }
    this.zone.run(() => {
      this.selected = next;
      this.cd.detectChanges();
    });
  }

  private readMetrics(): void {
    const arc = this.arc?.nativeElement;
    const wheel = this.wheel?.nativeElement;
    if (!arc || !wheel) {
      return;
    }
    const radius = arc.offsetWidth / 2;
    const step = parseFloat(getComputedStyle(wheel).getPropertyValue('--step'));
    if (radius > 0) {
      this.radiusPx = radius;
    }
    if (step > 0) {
      this.stepPx = step;
    }
    this.paint();
  }

  private angleStep(): number {
    if (this.radiusPx <= 0) {
      return 0.6;
    }
    return Math.asin(Math.min(0.92, this.stepPx / this.radiusPx));
  }

  private clamp(value: number): number {
    return Math.min(this.updates.length - 1, Math.max(0, value));
  }

  private prefersReducedMotion(): boolean {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  sectionUrl(cite: Nr1Cite): string {
    return nr1SectionUrl(cite);
  }

  copy(item: LawUpdate, field: keyof LawCopy): string {
    const lang = this.i18n.lang();
    const text = lang === 'en' ? item.en : item.pt;
    return text[field];
  }

  get checkedWhen(): { lead: string; year: string } {
    const full = this.formatDate(this.checked);
    const match = /^(.*)\s(\d{4})$/.exec(full);
    if (!match) {
      return { lead: full, year: '' };
    }
    return { lead: match[1].replace(/\sde$/i, ''), year: match[2] };
  }

  formatDate(iso: string): string {
    const lang: Lang = this.i18n.lang();
    const [year, month, day] = iso.split('-').map((part) => Number(part));
    if (!year || !month || !day) {
      return iso;
    }
    return new Intl.DateTimeFormat(lang === 'en' ? 'en-GB' : 'pt-BR', {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      timeZone: 'UTC',
    }).format(new Date(Date.UTC(year, month - 1, day)));
  }
}
