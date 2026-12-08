import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import type { Seguimiento } from '../../core/models/analitica.models';
import { ChartPanelComponent } from './chart-panel.component';
import { individualCharts } from './clinical-charts';
@Component({selector:'app-individual-charts',standalone:true,imports:[ChartPanelComponent],changeDetection:ChangeDetectionStrategy.OnPush,
  template: `<div class="charts">@for (p of panels(); track p.title) { <app-chart-panel [panel]="p" /> }</div>`,
  styles:[`:host{display:block;margin:16px 0}.charts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}@media(max-width:900px){.charts{grid-template-columns:1fr}}`]})
export class IndividualChartsComponent {
  readonly data = input.required<Seguimiento>();
  readonly panels = computed(()=>individualCharts(this.data()));
}
