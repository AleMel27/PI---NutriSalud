import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { ChartModule } from 'primeng/chart';
import type { ChartData, ChartOptions } from 'chart.js';

export type PanelChartType = 'bar' | 'line' | 'doughnut';
export interface ChartPanel {
  title: string;
  subtitle: string;
  type: PanelChartType;
  data: ChartData<PanelChartType, (number | null)[], string>;
  horizontal?: boolean;
  percentage?: boolean;
  unit?: string;
  decimals?: number;
  empty: boolean;
  emptyMessage?: string;
}

@Component({
  selector: 'app-chart-panel', standalone: true, imports: [ChartModule],
  templateUrl: './chart-panel.component.html', styleUrl: './chart-panel.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChartPanelComponent {
  readonly panel = input.required<ChartPanel>();
  readonly options = computed<ChartOptions<PanelChartType>>(() => {
    const p = this.panel();
    const reduced = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    return {
      responsive: true, maintainAspectRatio: false, locale: 'es-PE',
      animation: reduced ? false : { duration: 450 },
      indexAxis: p.horizontal ? 'y' : 'x',
      plugins: {
        legend: { position: 'bottom', labels: { usePointStyle: true, padding: 16, color: '#35594d' } },
        tooltip: { padding: 12, callbacks: { label: ctx => `${ctx.dataset.label ?? ''}${ctx.dataset.label ? ': ' : ''}${ctx.formattedValue}${p.percentage ? ' %' : p.unit ? ' '+p.unit : ''}` } },
      },
      ...(p.type === 'doughnut' ? { cutout: '70%' } : {
        scales: {
          x: { grid: { display: p.horizontal === true }, ...(p.horizontal ? { beginAtZero: true, ...(p.percentage ? { max: 100 } : {}), ticks: { precision: p.decimals ?? 0 } } : {}) },
          y: { grid: { display: !p.horizontal }, ...(!p.horizontal ? { beginAtZero: true, ticks: { precision: p.decimals ?? 0 } } : {}) },
        },
      }),
    };
  });
}
