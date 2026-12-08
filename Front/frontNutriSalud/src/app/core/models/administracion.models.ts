import { Role, UsuarioResponse } from './api.models';

export interface Rol { id_rol: number; nombre: Role; descripcion: string | null; }
export interface UsuarioDatos {
  id_rol: number; nombres: string; apellidos: string; correo: string; nombre_usuario: string;
}
export interface UsuarioRegistro extends UsuarioDatos { password: string; }
export type Usuario = UsuarioResponse;
export interface EmpresaDatos {
  ruc: string; razon_social: string; nombre_contacto: string | null;
  correo_contacto: string | null; telefono: string | null; direccion: string | null;
}
export interface Empresa extends EmpresaDatos {
  id_empresa: number; activo: boolean; fecha_creacion: string; fecha_actualizacion: string;
}
export type TipoDocumento = 'DNI' | 'CE' | 'PASAPORTE';
export interface TrabajadorDatos {
  id_empresa: number; tipo_documento: TipoDocumento; numero_documento: string;
  nombres: string; apellidos: string; fecha_nacimiento: string; sexo: 'M' | 'F';
  correo: string; telefono: string | null; cargo: string | null; area: string | null;
}
export interface Trabajador extends TrabajadorDatos {
  id_trabajador: number; activo: boolean; correo_verificado: boolean;
  fecha_verificacion_correo: string | null; fecha_creacion: string; fecha_actualizacion: string;
}
export interface FiltroPagina { page: number; size: number; activo?: boolean; }
export interface FiltroUsuario extends FiltroPagina { id_rol?: number; }
export interface FiltroEmpresa extends FiltroPagina { busqueda?: string; }
export interface FiltroTrabajador extends FiltroEmpresa { id_empresa?: number; correo_verificado?: boolean; }
