import { ChangeDetectionStrategy, Component, TemplateRef, contentChild, input, output } from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { TableModule } from 'primeng/table';
import { PaginatorModule } from 'primeng/paginator';
import { InputTextModule } from 'primeng/inputtext';

@Component({
  selector: 'app-data-table', standalone: true,
  imports: [TableModule, PaginatorModule, InputTextModule, NgTemplateOutlet],
  templateUrl: './data-table.component.html', styleUrl: './data-table.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DataTableComponent<T> {
  readonly rows = input.required<T[]>();
  readonly columns = input.required<number>();
  readonly label = input('Registros');
  readonly empty = input('No se encontraron registros.');
  readonly loading = input(false);
  readonly server = input(false);
  readonly page = input(1);
  readonly size = input(10);
  readonly total = input(0);
  readonly disabled = input(false);
  readonly localPagination = input(true);
  readonly searchFields = input<string[]>([]);
  readonly pageChange = output<number>();
  readonly headerTemplate = contentChild.required<TemplateRef<unknown>>('tableHeader');
  readonly bodyTemplate = contentChild.required<TemplateRef<{ $implicit: T }>>('tableBody');

  pageCount(): number { return Math.max(1, Math.ceil(this.total() / this.size())); }

  changePage(event: { first?: number; rows?: number }): void {
    const next = Math.floor((event.first ?? 0) / (event.rows || this.size())) + 1;
    if (!this.disabled() && !this.loading() && next !== this.page()) this.pageChange.emit(next);
  }
}
