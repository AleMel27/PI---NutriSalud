import { Muestra, EvaluacionesPeriodo } from './dashboard.models';
import { DecimalApi } from './clinica.models';
export type TipoReporte = 'general' | 'imc' | 'salto-vertical';
export interface FiltrosAnalitica {
  id_empresa?: number; desde?: string; hasta?: string;
  modo?: 'HISTORIAL' | 'ULTIMA_EN_PERIODO'; periodo?: 'dia' | 'mes';
}
export interface ResumenEstadistico {
  cantidad: number; promedio: number | null; mediana: number | null;
  minimo: number | null; maximo: number | null; desviacion_estandar: number | null;
  percentil_25: number | null; percentil_50: number | null; percentil_75: number | null;
}
export interface PuntoEstadistico extends EvaluacionesPeriodo { resumen: ResumenEstadistico; }
export interface ComparacionEmpresa extends Muestra { id_empresa: number; razon_social: string; resumen: ResumenEstadistico; }
export interface DashboardImc extends Muestra {
  filtros: FiltrosAnalitica; peso_kg: ResumenEstadistico; imc: ResumenEstadistico;
  clasificaciones: { id_clasificacion: number; nombre: string; cantidad: number; porcentaje: number | null }[];
  evolucion_peso: PuntoEstadistico[]; evolucion_imc: PuntoEstadistico[];
  empresas_peso: ComparacionEmpresa[]; empresas_imc: ComparacionEmpresa[];
}
export interface DashboardSalto extends Muestra {
  filtros: FiltrosAnalitica; altura_salto_cm: ResumenEstadistico; potencia_pico_w: ResumenEstadistico;
  evolucion_altura: PuntoEstadistico[]; evolucion_potencia: PuntoEstadistico[];
  empresas_altura: ComparacionEmpresa[]; empresas_potencia: ComparacionEmpresa[];
}
export interface MedicionImc { id_evaluacion: number; fecha_evaluacion: string; peso_kg: DecimalApi; imc: DecimalApi; }
export interface MedicionSalto { id_evaluacion: number; fecha_evaluacion: string; peso_kg: DecimalApi; altura_salto_cm: DecimalApi; potencia_pico_w: DecimalApi; }
export interface Variacion { absoluta: number | null; porcentual: number | null; }
export interface Seguimiento {
  id_trabajador: number; filtros: FiltrosAnalitica; serie_imc: MedicionImc[]; serie_salto: MedicionSalto[];
  primera_imc: MedicionImc | null; ultima_imc: MedicionImc | null; primera_salto: MedicionSalto | null; ultima_salto: MedicionSalto | null;
  peso_imc: Variacion; peso_salto: Variacion; imc: Variacion; altura_salto: Variacion; potencia_pico: Variacion;
}
export interface NotificacionResumen {
  id_notificacion: number; id_evaluacion: number; tipo: 'RESULTADO' | 'CORRECCION';
  estado: 'PENDIENTE' | 'ENVIADO' | 'ERROR' | 'PROCESANDO' | 'CANCELADO'; intentos: number;
  fecha_creacion: string; fecha_envio: string | null; fecha_ultimo_intento: string | null;
  tipo_error: 'RECUPERABLE' | 'PERMANENTE' | 'INCIERTO' | null;
}
export interface AuditoriaResumen {
  id_auditoria: number; id_usuario: number | null; accion: string; entidad: string | null;
  id_entidad: number | null; fecha: string; detalle: null; direccion_ip: string | null;
}
