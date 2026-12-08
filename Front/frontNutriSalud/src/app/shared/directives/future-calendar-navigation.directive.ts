import { Directive, OnDestroy, OnInit, inject, input } from '@angular/core';
import { DOCUMENT } from '@angular/common';

// The overlay is appended to body. Keep this guard scoped to the expiration calendar.
@Directive({ selector: 'p-datepicker[nsFutureCalendarNavigation]', standalone: true })
export class FutureCalendarNavigationDirective implements OnInit, OnDestroy {
  readonly minimum = input.required<Date>({ alias: 'nsFutureCalendarNavigation' });
  private readonly doc = inject(DOCUMENT);
  private observer?: MutationObserver;
  private frame = 0;
  private readonly selector = '.ns-expiry-calendar';
  private panels(): HTMLElement[] { return Array.from(this.doc.querySelectorAll<HTMLElement>(this.selector)); }
  private boundary(panel: HTMLElement): boolean {
    const header = panel.querySelector('.p-datepicker-header');
    if (!header) return false;
    const years = (header.textContent ?? '').match(/\b\d{4}\b/g)?.map(Number) ?? [];
    if (!years.length) return false;
    const min = this.minimum();
    const prev = this.previous(panel);
    const label = prev?.getAttribute('aria-label')?.toLowerCase() ?? '';
    if (/década|decade/.test(label) || years.length > 1) return years[0] <= min.getFullYear();
    if (/año|year/.test(label)) return years[0] <= min.getFullYear();
    // In day view, prevent moving before the current month, not merely before the current year.
    if (years[0] < min.getFullYear()) return true;
    if (years[0] > min.getFullYear()) return false;
    const month = header.querySelector('.p-datepicker-select-month')?.textContent?.trim().toLowerCase();
    const names = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
    const index = names.indexOf(month ?? '');
    return index < 0 || index <= min.getMonth();
  }
  private previous(panel: HTMLElement): HTMLButtonElement | null {
    return panel.querySelector<HTMLButtonElement>('.p-datepicker-prev-button, .p-datepicker-prev, button[aria-label="Mes anterior"], button[aria-label="Año anterior"], button[aria-label="Década anterior"], button[aria-label="Previous Month"], button[aria-label="Previous Year"], button[aria-label="Previous Decade"]');
  }
  private sync(): void {
    for (const panel of this.panels()) {
      const button = this.previous(panel);
      if (!button) continue;
      const blocked = this.boundary(panel);
      if (blocked) { if (!button.disabled) { button.dataset['nsBlocked'] = 'true'; button.disabled = true; } }
      else if (button.dataset['nsBlocked'] === 'true') { delete button.dataset['nsBlocked']; button.disabled = false; }
    }
  }
  private schedule = (): void => {
    const win = this.doc.defaultView;
    if (!win || this.frame) return;
    this.frame = win.requestAnimationFrame(() => { this.frame = 0; this.sync(); });
  };
  private guard = (event: Event): void => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const panel = target.closest<HTMLElement>(this.selector);
    if (!panel || !this.boundary(panel)) return;
    const prev = this.previous(panel);
    const key = event instanceof KeyboardEvent ? event.key : '';
    if ((prev && prev.contains(target)) || key === 'PageUp') {
      event.preventDefault(); event.stopImmediatePropagation();
    }
  };
  ngOnInit(): void {
    if (!this.doc.defaultView) return;
    this.observer = new MutationObserver(this.schedule);
    this.observer.observe(this.doc.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['aria-label'] });
    this.doc.addEventListener('click', this.guard, true);
    this.doc.addEventListener('keydown', this.guard, true);
    this.schedule();
  }
  ngOnDestroy(): void {
    this.observer?.disconnect();
    this.doc.removeEventListener('click', this.guard, true);
    this.doc.removeEventListener('keydown', this.guard, true);
    if (this.frame) this.doc.defaultView?.cancelAnimationFrame(this.frame);
    for (const panel of this.panels()) { const button = this.previous(panel); if (button?.dataset['nsBlocked'] === 'true') { delete button.dataset['nsBlocked']; button.disabled = false; } }
  }
}
