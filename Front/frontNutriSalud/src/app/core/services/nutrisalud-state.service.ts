import { Injectable, computed, signal } from '@angular/core';
import {
  AvatarColor,
  CompanyCoverage,
  EvaluationRecord,
  EvaluationType,
  HealthStatus,
  MonthlyStat,
  ReportCardItem,
  Worker,
} from '../models/nutrisalud.models';

const INITIAL_WORKERS: Worker[] = [
  {
    id: 'maria-gonzalez',
    name: 'María González',
    initials: 'MG',
    email: 'maria.gonzalez@andina.pe',
    company: 'Andina Textiles',
    role: 'Operaciones',
    imc: 22.4,
    jump: 38,
    status: 'Saludable',
    date: '24 jun 2025',
    color: 'blue',
  },
  {
    id: 'carlos-mendoza',
    name: 'Carlos Mendoza',
    initials: 'CM',
    email: 'carlos.mendoza@logisticanorte.pe',
    company: 'Logística Norte',
    role: 'Conductor',
    imc: 27.8,
    jump: 31,
    status: 'Seguimiento',
    date: '23 jun 2025',
    color: 'orange',
  },
  {
    id: 'lucia-ramirez',
    name: 'Lucía Ramírez',
    initials: 'LR',
    email: 'lucia.ramirez@andina.pe',
    company: 'Andina Textiles',
    role: 'Administración',
    imc: 20.9,
    jump: 42,
    status: 'Saludable',
    date: '21 jun 2025',
    color: 'purple',
  },
  {
    id: 'diego-torres',
    name: 'Diego Torres',
    initials: 'DT',
    email: 'diego.torres@minerahorizonte.pe',
    company: 'Minera Horizonte',
    role: 'Supervisor',
    imc: 31.2,
    jump: 28,
    status: 'Prioritario',
    date: '20 jun 2025',
    color: 'green',
  },
  {
    id: 'ana-perez',
    name: 'Ana Pérez',
    initials: 'AP',
    email: 'ana.perez@minerahorizonte.pe',
    company: 'Minera Horizonte',
    role: 'Seguridad',
    imc: 23.6,
    jump: 36,
    status: 'Saludable',
    date: '18 jun 2025',
    color: 'pink',
  },
];

const INITIAL_MONTHLY_DATA: MonthlyStat[] = [
  { month: 'Ene', imc: 76, jump: 54 },
  { month: 'Feb', imc: 91, jump: 68 },
  { month: 'Mar', imc: 84, jump: 72 },
  { month: 'Abr', imc: 112, jump: 88 },
  { month: 'May', imc: 106, jump: 82 },
  { month: 'Jun', imc: 124, jump: 96 },
];

const INITIAL_HISTORY: EvaluationRecord[] = [
  {
    id: 'ev-1',
    workerId: 'maria-gonzalez',
    workerName: 'María González',
    type: 'imc',
    value: 22.4,
    classification: 'Rango saludable',
    notes: 'Control periódico sin observaciones clínicas.',
    notified: true,
    date: '24 jun 2025',
  },
  {
    id: 'ev-2',
    workerId: 'maria-gonzalez',
    workerName: 'María González',
    type: 'jump',
    value: 38,
    classification: 'Buen rendimiento',
    notes: 'Prueba de potencia de tren inferior.',
    notified: true,
    date: '24 jun 2025',
  },
  {
    id: 'ev-3',
    workerId: 'carlos-mendoza',
    workerName: 'Carlos Mendoza',
    type: 'imc',
    value: 27.8,
    classification: 'Sobrepeso',
    notes: 'Se recomienda seguimiento nutricional en 30 días.',
    notified: true,
    date: '23 jun 2025',
  },
  {
    id: 'ev-4',
    workerId: 'diego-torres',
    workerName: 'Diego Torres',
    type: 'imc',
    value: 31.2,
    classification: 'Obesidad',
    notes: 'Derivación prioritaria a consulta médica ocupacional.',
    notified: true,
    date: '20 jun 2025',
  },
];

const INITIAL_REPORTS: ReportCardItem[] = [
  {
    id: 'ejecutivo',
    title: 'Reporte ejecutivo mensual',
    text: 'Resumen de cobertura, distribución de IMC y rendimiento físico.',
    icon: 'chart',
    tone: 'blue',
    meta: 'Actualizado hoy',
  },
  {
    id: 'prioritarios',
    title: 'Seguimientos prioritarios',
    text: 'Trabajadores con indicadores que requieren revisión médica.',
    icon: 'heart',
    tone: 'orange',
    meta: '14 trabajadores',
  },
  {
    id: 'comparativo',
    title: 'Comparativo por empresa',
    text: 'Evolución y comparación de indicadores entre organizaciones.',
    icon: 'team',
    tone: 'purple',
    meta: '3 empresas',
  },
];

const INITIAL_COVERAGE: CompanyCoverage[] = [
  { name: 'Andina Textiles', progress: 92, countLabel: '92 de 100' },
  { name: 'Logística Norte', progress: 74, countLabel: '63 de 85' },
  { name: 'Minera Horizonte', progress: 61, countLabel: '34 de 55' },
];

/** Central reactive state store for NutriSalud occupational health views. */
@Injectable({ providedIn: 'root' })
export class NutriSaludStateService {
  private toastTimerId: number | undefined;

  readonly workers = signal<Worker[]>(INITIAL_WORKERS);
  readonly monthlyData = signal<MonthlyStat[]>(INITIAL_MONTHLY_DATA);
  readonly evaluationHistory = signal<EvaluationRecord[]>(INITIAL_HISTORY);
  readonly reports = signal<ReportCardItem[]>(INITIAL_REPORTS);
  readonly companyCoverage = signal<CompanyCoverage[]>(INITIAL_COVERAGE);
  readonly toastMessage = signal<string>('');
  readonly globalSearchQuery = signal<string>('');
  readonly monthlyEvaluationsCount = signal<number>(248);
  readonly pendingFollowUpsCount = signal<number>(14);

  readonly companies = computed(() =>
    Array.from(new Set(this.workers().map((worker) => worker.company))),
  );

  readonly notifications = computed(() =>
    this.workers().filter((worker) => worker.status !== 'Saludable'),
  );

  readonly evaluatedWorkersCount = computed(() => 181 + this.workers().length);

  readonly healthyPercentage = computed(() => {
    const list = this.workers();
    if (list.length === 0) return 0;
    const healthy = list.filter((w) => w.status === 'Saludable').length;
    return Math.round((healthy / list.length) * 100);
  });

  notify(message: string): void {
    this.toastMessage.set(message);
    if (this.toastTimerId !== undefined) {
      window.clearTimeout(this.toastTimerId);
    }
    this.toastTimerId = window.setTimeout(() => {
      this.toastMessage.set('');
      this.toastTimerId = undefined;
    }, 4500);
  }

  clearToast(): void {
    if (this.toastTimerId !== undefined) {
      window.clearTimeout(this.toastTimerId);
      this.toastTimerId = undefined;
    }
    this.toastMessage.set('');
  }

  statusClass(status: HealthStatus): 'healthy' | 'priority' | 'follow' {
    if (status === 'Saludable') return 'healthy';
    if (status === 'Prioritario') return 'priority';
    return 'follow';
  }

  saveEvaluation(payload: {
    workerId: string;
    type: EvaluationType;
    value: number;
    classification: string;
    notes: string;
    sendEmail: boolean;
  }): void {
    const worker = this.workers().find((w) => w.id === payload.workerId);
    if (!worker) return;

    const todayLabel = '24 jun 2025';
    const nextStatus = this.deriveHealthStatus(payload.type, payload.value, worker.status);

    this.workers.update((list) =>
      list.map((item) =>
        item.id === worker.id
          ? {
              ...item,
              imc: payload.type === 'imc' ? Number(payload.value.toFixed(1)) : item.imc,
              jump: payload.type === 'jump' ? Math.round(payload.value) : item.jump,
              status: nextStatus,
              date: todayLabel,
            }
          : item,
      ),
    );

    const newRecord: EvaluationRecord = {
      id: `ev-${Date.now()}`,
      workerId: worker.id,
      workerName: worker.name,
      type: payload.type,
      value:
        payload.type === 'imc' ? Number(payload.value.toFixed(1)) : Math.round(payload.value),
      classification: payload.classification,
      notes: payload.notes.trim() || 'Evaluación registrada en jornada ocupacional.',
      notified: payload.sendEmail,
      date: todayLabel,
    };

    this.evaluationHistory.update((history) => [newRecord, ...history]);
    this.monthlyEvaluationsCount.update((count) => count + 1);

    const emailNote = payload.sendEmail
      ? `Correo simulado enviado a ${worker.name}.`
      : 'Sin envío de correo.';
    this.notify(
      `Evaluación de ${payload.type === 'imc' ? 'IMC' : 'salto vertical'} guardada. ${emailNote}`,
    );
  }

  addWorker(input: {
    name: string;
    company: string;
    role: string;
    email: string;
    imc: number;
    jump: number;
  }): void {
    const cleanName = input.name.trim();
    if (!cleanName) return;

    const parts = cleanName.split(/\s+/);
    const initials = parts
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? '')
      .join('');

    const colors: AvatarColor[] = ['blue', 'orange', 'purple', 'green', 'pink'];
    const color = colors[this.workers().length % colors.length];
    const status = this.deriveHealthStatus('imc', input.imc, 'Saludable');

    const newWorker: Worker = {
      id: `${cleanName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${Date.now()}`,
      name: cleanName,
      initials: initials || 'TR',
      email: input.email.trim() || 'correo@empresa.pe',
      company: input.company.trim() || 'Andina Textiles',
      role: input.role.trim() || 'Operaciones',
      imc: Number(input.imc.toFixed(1)),
      jump: Math.round(input.jump),
      status,
      date: '24 jun 2025',
      color,
    };

    this.workers.update((list) => [newWorker, ...list]);
    this.notify(`Trabajador ${newWorker.name} agregado al directorio.`);
  }

  historyForWorker(workerId: string): EvaluationRecord[] {
    return this.evaluationHistory().filter((entry) => entry.workerId === workerId);
  }

  private deriveHealthStatus(
    type: EvaluationType,
    value: number,
    fallback: HealthStatus,
  ): HealthStatus {
    if (type === 'imc') {
      if (value >= 30 || value < 18.5) return 'Prioritario';
      if (value >= 25) return 'Seguimiento';
      return 'Saludable';
    }
    if (value < 25) return 'Seguimiento';
    return fallback === 'Prioritario' ? 'Seguimiento' : 'Saludable';
  }
}
