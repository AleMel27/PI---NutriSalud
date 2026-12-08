export interface EstadoConteo { activos: number; inactivos: number; }
export interface Muestra { evaluaciones: number; trabajadores_unicos: number; }
export interface EvaluacionesPeriodo extends Muestra { desde: string; hasta: string; }
export interface DashboardGeneral extends Muestra {
  fecha_corte: string;
  actuales: {
    id_empresa: number | null;
    empresas: EstadoConteo;
    trabajadores: EstadoConteo;
    correos: { verificados: number; no_verificados: number };
  };
  filtros_historicos: { desde: string | null; hasta: string | null };
  por_tipo: (Muestra & { tipo_evaluacion: 'IMC' | 'SALTO_VERTICAL' })[];
  por_periodo: EvaluacionesPeriodo[];
  notificaciones: { porcentaje_cumplimiento: number | null; meta_porcentaje: number } | null;
  evaluaciones_sin_evidencia: number;
}
