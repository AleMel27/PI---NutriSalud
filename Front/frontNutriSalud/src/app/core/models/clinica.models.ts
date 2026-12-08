export type DecimalApi = string | number;
export type EstadoAutorizacion = 'PENDIENTE' | 'AUTORIZADO' | 'NO_AUTORIZADO' | 'VENCIDO';
export interface SolicitudOtp { id_trabajador: number; correo_destino: string; }
export interface Verificacion extends SolicitudOtp {
  id_verificacion: number; estado: 'PENDIENTE' | 'VERIFICADO' | 'EXPIRADO' | 'CANCELADO' | 'BLOQUEADO';
  intentos: number; fecha_creacion: string; fecha_expiracion: string; fecha_verificacion: string | null;
}
export interface DecisionDatos {
  id_trabajador: number; estado: 'AUTORIZADO' | 'NO_AUTORIZADO'; observacion: string; fecha_vencimiento: string | null;
}
export interface Decision extends DecisionDatos { id_autorizacion: number; id_medico: number; fecha_decision: string; }
export interface EstadoMedico { id_trabajador: number; estado: EstadoAutorizacion; ultima_decision?: Decision | null; }
export interface TipoEvaluacion { id_tipo_evaluacion: number; codigo: 'IMC' | 'SALTO_VERTICAL'; nombre: string; descripcion: string | null; }
export interface Clasificacion { id_clasificacion: number; nombre: string; imc_minimo: DecimalApi; imc_maximo: DecimalApi; orden: number; }
export interface EvaluacionBase { id_trabajador: number; fecha_evaluacion: string; observaciones?: string | null; }
export interface Evaluacion extends EvaluacionBase { id_evaluacion: number; id_tipo_evaluacion: number; id_usuario_registro: number; fecha_registro: string; }
export interface ImcDatos extends EvaluacionBase { peso_kg: DecimalApi; talla_m: DecimalApi; }
export interface SaltoDatos extends EvaluacionBase { peso_kg: DecimalApi; alcance_pie_cm: DecimalApi; alcance_salto_cm: DecimalApi; }
export interface ImcDetalle { id_evaluacion: number; evaluacion: Evaluacion; peso_kg: DecimalApi; talla_m: DecimalApi; imc: DecimalApi; id_clasificacion: number; clasificacion: Clasificacion; }
export interface SaltoDetalle { id_evaluacion: number; id_autorizacion: number; evaluacion: Evaluacion; peso_kg: DecimalApi; alcance_pie_cm: DecimalApi; alcance_salto_cm: DecimalApi; altura_salto_cm: DecimalApi; potencia_pico_w: DecimalApi; }
export type Detalle = ImcDetalle | SaltoDetalle;
export type Correccion<T> = Partial<Omit<T, 'id_trabajador'>> & { motivo_correccion: string };
export interface FiltroEvaluacion { page: number; size: number; id_trabajador?: number; id_empresa?: number; id_tipo_evaluacion?: number; desde?: string; hasta?: string; }
