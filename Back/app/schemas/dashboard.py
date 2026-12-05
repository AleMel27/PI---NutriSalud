"""Contratos estadísticos sin consultas ni permisos; clínica provisionalmente médica."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BeforeValidator, ConfigDict, Field, model_validator

from app.models.enums import Sexo, TipoEvaluacionCodigo
from app.schemas._common import Respuesta, Fecha, IdInt, IdBig, IdTiny, Peso, Decimal52, AlturaSalto, Decimal82, Texto40, Texto150, sin_booleano
from app.schemas.filtros import _Periodo, IdIntHTTP
from app.utils.estadisticas import calcular_variacion, normalizar_json


Cantidad = Annotated[int, Field(strict=True, ge=0)]
Numero = Annotated[float, BeforeValidator(sin_booleano), Field(allow_inf_nan=False), AfterValidator(normalizar_json)]
Porcentaje = Annotated[Numero, Field(ge=0, le=100)]


class DashboardFiltros(_Periodo):
    id_empresa: IdIntHTTP | None = None
    id_trabajador: IdIntHTTP | None = None
    sexo: Sexo | None = None
    tipo_evaluacion: TipoEvaluacionCodigo | None = None
    modo: Literal['HISTORIAL', 'ULTIMA_EN_PERIODO', 'ULTIMA_HASTA_CORTE'] = 'HISTORIAL'

    @model_validator(mode='after')
    def validar_corte(self):
        if self.modo == 'ULTIMA_HASTA_CORTE' and (self.hasta is None or self.desde is not None):
            raise ValueError('Última histórica exige hasta exclusivo y no admite desde')
        return self


class _Contrato(Respuesta):
    model_config = ConfigDict(extra='forbid')


class _Muestra(_Contrato):
    evaluaciones: Cantidad = 0
    trabajadores_unicos: Cantidad = 0

    @model_validator(mode='after')
    def validar_muestra(self):
        if self.trabajadores_unicos > self.evaluaciones or (self.evaluaciones > 0 and self.trabajadores_unicos == 0):
            raise ValueError('Cantidad de trabajadores únicos incompatible con evaluaciones')
        return self


class ConteoEstados(_Contrato):
    activos: Cantidad = 0
    inactivos: Cantidad = 0


class ConteoCorreos(_Contrato):
    verificados: Cantidad = 0
    no_verificados: Cantidad = 0


class EstadoAdministrativo(_Contrato):
    id_empresa: IdInt | None = None  # Único alcance administrativo, sin filtros clínicos.
    empresas: ConteoEstados = Field(default_factory=ConteoEstados)
    trabajadores: ConteoEstados = Field(default_factory=ConteoEstados)
    correos: ConteoCorreos = Field(default_factory=ConteoCorreos)

    @model_validator(mode='after')
    def validar_verificacion(self):
        if self.correos.verificados + self.correos.no_verificados != self.trabajadores.activos + self.trabajadores.inactivos:
            raise ValueError('Verificación debe cubrir trabajadores activos e inactivos')
        return self


class EvaluacionesTipo(_Muestra):
    tipo_evaluacion: TipoEvaluacionCodigo


class EvaluacionesPeriodo(_Periodo, _Muestra):
    desde: Fecha
    hasta: Fecha

    @model_validator(mode='after')
    def validar_intervalo_vacio(self):
        if self.desde == self.hasta and self.evaluaciones:
            raise ValueError('Un período vacío no puede contener evaluaciones')
        return self


class CumplimientoNotificaciones(_Contrato):
    evaluaciones_registradas: Cantidad = 0
    evaluaciones_elegibles: Cantidad = 0
    plazo_vencido: Cantidad = 0
    plazo_abierto: Cantidad = 0
    notificadas_en_plazo: Cantidad = 0
    notificadas_en_plazo_abierto: Cantidad = 0
    incumplidas: Cantidad = 0
    porcentaje_cumplimiento: Porcentaje | None = None
    meta_porcentaje: Literal[95] = 95

    @model_validator(mode='after')
    def validar_cohorte(self):
        maduras_notificadas = self.notificadas_en_plazo - self.notificadas_en_plazo_abierto
        if (self.evaluaciones_elegibles > self.evaluaciones_registradas
            or self.plazo_vencido + self.plazo_abierto != self.evaluaciones_elegibles
            or self.notificadas_en_plazo_abierto > self.plazo_abierto
            or not 0 <= maduras_notificadas <= self.plazo_vencido
            or self.incumplidas != self.plazo_vencido - maduras_notificadas):
            raise ValueError('Conteos de cumplimiento incoherentes')
        esperado = normalizar_json(maduras_notificadas / self.plazo_vencido * 100) if self.plazo_vencido else None
        if self.porcentaje_cumplimiento != esperado:
            raise ValueError('Cumplimiento debe usar exclusivamente evaluaciones con plazo vencido')
        return self


class DashboardGeneral(_Muestra):
    fecha_corte: Fecha
    actuales: EstadoAdministrativo = Field(default_factory=EstadoAdministrativo)
    filtros_historicos: DashboardFiltros = Field(default_factory=DashboardFiltros)
    por_tipo: list[EvaluacionesTipo] = Field(default_factory=list)
    por_periodo: list[EvaluacionesPeriodo] = Field(default_factory=list)
    # Cohorte por fecha_registro; los totales históricos usan fecha_evaluacion.
    notificaciones: CumplimientoNotificaciones = Field(default_factory=CumplimientoNotificaciones)

    @model_validator(mode='after')
    def validar_tipos(self):
        tipos = [fila.tipo_evaluacion for fila in self.por_tipo]
        if len(set(tipos)) != len(tipos) or sum(f.evaluaciones for f in self.por_tipo) != self.evaluaciones:
            raise ValueError('Distribución por tipo debe ser única y cubrir evaluaciones')
        if any(f.trabajadores_unicos > self.trabajadores_unicos for f in self.por_tipo):
            raise ValueError('Trabajadores por tipo no pueden superar el total único')
        return self


class ResumenEstadistico(_Contrato):
    cantidad: Cantidad = 0
    promedio: Numero | None = None
    mediana: Numero | None = None
    minimo: Numero | None = None
    maximo: Numero | None = None
    desviacion_estandar: Annotated[Numero, Field(ge=0)] | None = None
    percentil_25: Numero | None = None
    percentil_50: Numero | None = None
    percentil_75: Numero | None = None

    @model_validator(mode='after')
    def validar_resumen(self):
        valores = [v for k, v in self.model_dump().items() if k != 'cantidad']
        if self.cantidad == 0:
            if any(v is not None for v in valores):
                raise ValueError('Sin observaciones todas las estadísticas deben ser null')
        elif any(v is None for v in valores):
            raise ValueError('Una muestra no vacía exige estadísticas completas')
        elif not (self.minimo <= self.percentil_25 <= self.mediana == self.percentil_50 <= self.percentil_75 <= self.maximo
                  and self.minimo <= self.promedio <= self.maximo):
            raise ValueError('Orden estadístico incoherente')
        elif self.cantidad == 1 and (self.desviacion_estandar != 0 or self.minimo != self.maximo):
            raise ValueError('Una observación exige dispersión cero y un único valor')
        return self


class DistribucionIMC(_Contrato):
    id_clasificacion: IdTiny
    nombre: Texto40
    cantidad: Cantidad = 0
    porcentaje: Porcentaje | None = None


class PuntoEstadistico(EvaluacionesPeriodo):
    resumen: ResumenEstadistico

    @model_validator(mode='after')
    def validar_observaciones(self):
        if self.resumen.cantidad != self.evaluaciones:
            raise ValueError('La muestra debe identificar todas las observaciones del período')
        return self


class ComparacionEmpresa(_Muestra):
    id_empresa: IdInt
    razon_social: Texto150
    resumen: ResumenEstadistico

    @model_validator(mode='after')
    def validar_observaciones(self):
        if self.resumen.cantidad != self.evaluaciones:
            raise ValueError('La comparación debe identificar el tamaño de la muestra')
        return self


class DashboardIMC(_Muestra):
    filtros: DashboardFiltros = Field(default_factory=DashboardFiltros)
    peso_kg: ResumenEstadistico = Field(default_factory=ResumenEstadistico)
    imc: ResumenEstadistico = Field(default_factory=ResumenEstadistico)
    clasificaciones: list[DistribucionIMC] = Field(default_factory=list)
    evolucion_peso: list[PuntoEstadistico] = Field(default_factory=list)
    evolucion_imc: list[PuntoEstadistico] = Field(default_factory=list)
    empresas_peso: list[ComparacionEmpresa] = Field(default_factory=list)
    empresas_imc: list[ComparacionEmpresa] = Field(default_factory=list)

    @model_validator(mode='after')
    def validar_imc(self):
        if self.filtros.tipo_evaluacion not in (None, TipoEvaluacionCodigo.IMC):
            raise ValueError('Dashboard IMC no admite otro tipo')
        if self.peso_kg.cantidad != self.evaluaciones or self.imc.cantidad != self.evaluaciones:
            raise ValueError('Resumen IMC debe cubrir la muestra seleccionada')
        ids = [f.id_clasificacion for f in self.clasificaciones]
        if len(set(ids)) != len(ids) or sum(f.cantidad for f in self.clasificaciones) != self.evaluaciones:
            raise ValueError('Clasificaciones únicas deben cubrir evaluaciones IMC')
        for fila in self.clasificaciones:
            esperado = normalizar_json(fila.cantidad / self.evaluaciones * 100) if self.evaluaciones else None
            if fila.porcentaje != esperado:
                raise ValueError('Porcentaje de clasificación incoherente')
        return self


class DashboardSaltoVertical(_Muestra):
    filtros: DashboardFiltros = Field(default_factory=DashboardFiltros)
    altura_salto_cm: ResumenEstadistico = Field(default_factory=ResumenEstadistico)
    potencia_pico_w: ResumenEstadistico = Field(default_factory=ResumenEstadistico)
    evolucion_altura: list[PuntoEstadistico] = Field(default_factory=list)
    evolucion_potencia: list[PuntoEstadistico] = Field(default_factory=list)
    empresas_altura: list[ComparacionEmpresa] = Field(default_factory=list)
    empresas_potencia: list[ComparacionEmpresa] = Field(default_factory=list)

    @model_validator(mode='after')
    def validar_salto(self):
        if self.filtros.tipo_evaluacion not in (None, TipoEvaluacionCodigo.SALTO_VERTICAL):
            raise ValueError('Dashboard salto no admite otro tipo')
        if self.altura_salto_cm.cantidad != self.evaluaciones or self.potencia_pico_w.cantidad != self.evaluaciones:
            raise ValueError('Resumen salto debe cubrir la muestra seleccionada')
        return self


class MedicionIMC(_Contrato):
    id_evaluacion: IdBig
    fecha_evaluacion: Fecha
    peso_kg: Peso
    imc: Decimal52


class MedicionSalto(_Contrato):
    id_evaluacion: IdBig
    fecha_evaluacion: Fecha
    peso_kg: Peso
    altura_salto_cm: AlturaSalto
    potencia_pico_w: Decimal82


class Variacion(_Contrato):
    absoluta: Numero | None = None
    porcentual: Numero | None = None


class SeguimientoIndividual(_Contrato):
    id_trabajador: IdInt
    filtros: DashboardFiltros = Field(default_factory=DashboardFiltros)
    serie_imc: list[MedicionIMC] = Field(default_factory=list)
    serie_salto: list[MedicionSalto] = Field(default_factory=list)
    primera_imc: MedicionIMC | None = None
    ultima_imc: MedicionIMC | None = None
    primera_salto: MedicionSalto | None = None
    ultima_salto: MedicionSalto | None = None
    peso_imc: Variacion = Field(default_factory=Variacion)
    peso_salto: Variacion = Field(default_factory=Variacion)
    imc: Variacion = Field(default_factory=Variacion)
    altura_salto: Variacion = Field(default_factory=Variacion)
    potencia_pico: Variacion = Field(default_factory=Variacion)

    @model_validator(mode='after')
    def validar_series(self):
        if self.filtros.id_trabajador not in (None, self.id_trabajador):
            raise ValueError('El filtro debe corresponder al trabajador del seguimiento')
        if self.filtros.modo != 'HISTORIAL':
            raise ValueError('Seguimiento individual exige historial del período')
        ids_imc, ids_salto = {f.id_evaluacion for f in self.serie_imc}, {f.id_evaluacion for f in self.serie_salto}
        if ids_imc & ids_salto:
            raise ValueError('Una evaluación no puede pertenecer a ambas series')
        for serie, primera, ultima, tipo, campos in (
            (self.serie_imc, self.primera_imc, self.ultima_imc, TipoEvaluacionCodigo.IMC, [('peso_kg', self.peso_imc), ('imc', self.imc)]),
            (self.serie_salto, self.primera_salto, self.ultima_salto, TipoEvaluacionCodigo.SALTO_VERTICAL,
             [('peso_kg', self.peso_salto), ('altura_salto_cm', self.altura_salto), ('potencia_pico_w', self.potencia_pico)])):
            claves = [(f.fecha_evaluacion, f.id_evaluacion) for f in serie]
            if claves != sorted(claves) or len({f.id_evaluacion for f in serie}) != len(serie):
                raise ValueError('Serie debe ordenar por fecha/ID sin repetir evaluaciones')
            if serie and self.filtros.tipo_evaluacion not in (None, tipo):
                raise ValueError('La serie no corresponde al tipo filtrado')
            if any((self.filtros.desde is not None and f.fecha_evaluacion < self.filtros.desde)
                   or (self.filtros.hasta is not None and f.fecha_evaluacion >= self.filtros.hasta) for f in serie):
                raise ValueError('Medición fuera del período [desde,hasta)')
            if (primera, ultima) != ((serie[0], serie[-1]) if serie else (None, None)):
                raise ValueError('Primera y última deben corresponder a los extremos de la serie')
            for campo, variacion in campos:
                esperado = calcular_variacion(getattr(primera, campo) if primera else None, getattr(ultima, campo) if ultima else None)
                if variacion.model_dump() != esperado:
                    raise ValueError('Variación no corresponde a primera y última medición')
        return self
