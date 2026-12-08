import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { DataTableComponent } from './data-table.component';
import { providePrimeNG } from 'primeng/config';
import Aura from '@primeuix/themes/aura';

@Component({ standalone: true, imports: [DataTableComponent], template: `
  <app-data-table [rows]="rows" [columns]="1" [server]="true" [page]="2" [total]="35" (pageChange)="next = $event">
    <ng-template #tableHeader><tr><th>Nombre</th></tr></ng-template>
    <ng-template #tableBody let-row><tr><td>{{ row.name }}</td></tr></ng-template>
  </app-data-table>` })
class HostComponent { rows = [{ name: 'NutriSalud' }]; next = 0; }

describe('DataTableComponent', () => {
  it('presenta los registros de la página del servidor sin volver a paginarlos', async () => {
    await TestBed.configureTestingModule({ imports: [HostComponent], providers: [providePrimeNG({ theme: { preset: Aura } })] }).compileComponents();
    const fixture = TestBed.createComponent(HostComponent);
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('NutriSalud');
    expect(fixture.nativeElement.textContent).toContain('35 registros');
    const table = fixture.debugElement.query(By.directive(DataTableComponent)).componentInstance as DataTableComponent<{ name: string }>;
    table.changePage({ first: 10, rows: 10 });
    expect(fixture.componentInstance.next).toBe(0);
    table.changePage({ first: 20, rows: 10 });
    expect(fixture.componentInstance.next).toBe(3);
  });
});
