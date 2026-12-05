"""Metadatos MySQL y objetos ORM transitorios: no se crea un engine."""
from datetime import date, datetime, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable, CreateIndex
from app.core.database import Base
import app.models as models
import app.schemas as schemas
# Expectativas V2, salvo notificacion_correo V3 aprobado y aún sin aplicación manual; no se ejecuta SQL.
COLUMNAS = {'rol': {'id_rol': 'TINYINT UNSIGNED', 'nombre': 'VARCHAR(30)', 'descripcion': 'VARCHAR(150)'},
 'usuario': {'id_usuario': 'INTEGER UNSIGNED',
             'id_rol': 'TINYINT UNSIGNED',
             'nombres': 'VARCHAR(80)',
             'apellidos': 'VARCHAR(80)',
             'correo': 'VARCHAR(120)',
             'nombre_usuario': 'VARCHAR(40)',
             'password_hash': 'VARCHAR(255)',
             'activo': 'TINYINT(1)',
             'ultimo_acceso': 'DATETIME',
             'fecha_creacion': 'DATETIME',
             'fecha_actualizacion': 'DATETIME'},
 'auditoria': {'id_auditoria': 'BIGINT UNSIGNED',
               'id_usuario': 'INTEGER UNSIGNED',
               'accion': 'VARCHAR(30)',
               'entidad': 'VARCHAR(50)',
               'id_entidad': 'BIGINT UNSIGNED',
               'detalle': 'JSON',
               'direccion_ip': 'VARCHAR(45)',
               'fecha': 'DATETIME'},
 'empresa': {'id_empresa': 'INTEGER UNSIGNED',
             'ruc': 'CHAR(11)',
             'razon_social': 'VARCHAR(150)',
             'nombre_contacto': 'VARCHAR(100)',
             'correo_contacto': 'VARCHAR(120)',
             'telefono': 'VARCHAR(20)',
             'direccion': 'VARCHAR(200)',
             'activo': 'TINYINT(1)',
             'fecha_creacion': 'DATETIME',
             'fecha_actualizacion': 'DATETIME'},
 'trabajador': {'id_trabajador': 'INTEGER UNSIGNED',
                'id_empresa': 'INTEGER UNSIGNED',
                'tipo_documento': 'ENUM',
                'nombres': 'VARCHAR(80)',
                'apellidos': 'VARCHAR(80)',
                'numero_documento': 'VARCHAR(15)',
                'fecha_nacimiento': 'DATE',
                'sexo': 'ENUM',
                'correo': 'VARCHAR(120)',
                'correo_verificado': 'TINYINT(1)',
                'fecha_verificacion_correo': 'DATETIME',
                'telefono': 'VARCHAR(20)',
                'cargo': 'VARCHAR(80)',
                'area': 'VARCHAR(80)',
                'activo': 'TINYINT(1)',
                'fecha_creacion': 'DATETIME',
                'fecha_actualizacion': 'DATETIME'},
 'verificacion_correo': {'id_verificacion': 'BIGINT UNSIGNED',
                         'id_trabajador': 'INTEGER UNSIGNED',
                         'correo_destino': 'VARCHAR(120)',
                         'codigo_hash': 'CHAR(64) CHARACTER SET ascii COLLATE ascii_bin',
                         'estado': 'ENUM',
                         'intentos': 'TINYINT UNSIGNED',
                         'fecha_creacion': 'DATETIME',
                         'fecha_expiracion': 'DATETIME',
                         'fecha_verificacion': 'DATETIME'},
 'autorizacion_salto_vertical': {'id_autorizacion': 'BIGINT UNSIGNED',
                                 'id_trabajador': 'INTEGER UNSIGNED',
                                 'id_medico': 'INTEGER UNSIGNED',
                                 'estado': 'ENUM',
                                 'observacion': 'VARCHAR(500)',
                                 'fecha_decision': 'DATETIME',
                                 'fecha_vencimiento': 'DATETIME'},
 'tipo_evaluacion': {'id_tipo_evaluacion': 'TINYINT UNSIGNED',
                     'codigo': 'VARCHAR(20)',
                     'nombre': 'VARCHAR(60)',
                     'descripcion': 'VARCHAR(150)'},
 'clasificacion_imc': {'id_clasificacion': 'TINYINT UNSIGNED',
                       'nombre': 'VARCHAR(40)',
                       'imc_minimo': 'DECIMAL(5, 2)',
                       'imc_maximo': 'DECIMAL(5, 2)',
                       'orden': 'TINYINT UNSIGNED'},
 'evaluacion': {'id_evaluacion': 'BIGINT UNSIGNED',
                'id_trabajador': 'INTEGER UNSIGNED',
                'id_tipo_evaluacion': 'TINYINT UNSIGNED',
                'id_usuario_registro': 'INTEGER UNSIGNED',
                'fecha_evaluacion': 'DATETIME',
                'observaciones': 'VARCHAR(255)',
                'fecha_registro': 'DATETIME'},
 'evaluacion_imc': {'id_evaluacion': 'BIGINT UNSIGNED',
                    'peso_kg': 'DECIMAL(5, 2)',
                    'talla_m': 'DECIMAL(3, 2)',
                    'imc': 'DECIMAL(5, 2)',
                    'id_clasificacion': 'TINYINT UNSIGNED'},
 'evaluacion_salto_vertical': {'id_evaluacion': 'BIGINT UNSIGNED',
                               'id_autorizacion': 'BIGINT UNSIGNED',
                               'peso_kg': 'DECIMAL(5, 2)',
                               'alcance_pie_cm': 'DECIMAL(5, 1)',
                               'alcance_salto_cm': 'DECIMAL(5, 1)',
                               'altura_salto_cm': 'DECIMAL(5, 1)',
                               'potencia_pico_w': 'DECIMAL(8, 2)'},
 'notificacion_correo': {'id_notificacion': 'BIGINT UNSIGNED',
                         'id_evaluacion': 'BIGINT UNSIGNED',
                         'correo_destino': 'VARCHAR(120)',
                         'asunto': 'VARCHAR(150)',
                         'tipo': 'ENUM',
                         'estado': 'ENUM',
                         'intentos': 'TINYINT UNSIGNED',
                         'mensaje_error': 'VARCHAR(255)',
                         'fecha_creacion': 'DATETIME',
                         'fecha_envio': 'DATETIME',
                         'fecha_ultimo_intento': 'DATETIME',
                         'reserva_token': 'CHAR(32) CHARACTER SET ascii COLLATE ascii_bin',
                         'tipo_error': 'ENUM'}}
NULOS = {'rol': {'descripcion'},
 'usuario': {'ultimo_acceso'},
 'auditoria': {'id_entidad', 'direccion_ip', 'entidad', 'detalle', 'id_usuario'},
 'empresa': {'telefono', 'nombre_contacto', 'correo_contacto', 'direccion'},
 'trabajador': {'telefono', 'area', 'cargo', 'fecha_verificacion_correo'},
 'verificacion_correo': {'fecha_verificacion'},
 'autorizacion_salto_vertical': {'fecha_vencimiento'},
 'tipo_evaluacion': {'descripcion'},
 'clasificacion_imc': set(),
 'evaluacion': {'observaciones'},
 'evaluacion_imc': set(),
 'evaluacion_salto_vertical': set(),
 'notificacion_correo': {'fecha_envio', 'mensaje_error', 'fecha_ultimo_intento', 'reserva_token', 'tipo_error'}}
ENUMS = {('trabajador', 'tipo_documento'): ['DNI', 'CE', 'PASAPORTE'],
 ('trabajador', 'sexo'): ['M', 'F'],
 ('verificacion_correo', 'estado'): ['PENDIENTE',
                                     'VERIFICADO',
                                     'EXPIRADO',
                                     'CANCELADO',
                                     'BLOQUEADO'],
 ('autorizacion_salto_vertical', 'estado'): ['AUTORIZADO', 'NO_AUTORIZADO'],
 ('notificacion_correo', 'tipo'): ['RESULTADO', 'CORRECCION'],
 ('notificacion_correo', 'estado'): ['PENDIENTE', 'ENVIADO', 'ERROR', 'PROCESANDO', 'CANCELADO'],
 ('notificacion_correo', 'tipo_error'): ['RECUPERABLE', 'PERMANENTE', 'INCIERTO']}

def test_base_unica_y_mappers():
    configure_mappers()
    assert len(Base.metadata.tables) == 13
    assert set(Base.metadata.tables) == set(COLUMNAS)
    assert len(Base.registry.mappers) == 13
    for name in models.__all__:
        cls = getattr(models, name)
        assert cls.metadata is Base.metadata and issubclass(cls, Base)

@pytest.mark.parametrize('tabla', COLUMNAS)
def test_columnas_y_nulabilidad(tabla):
    esperadas = COLUMNAS[tabla]
    table = Base.metadata.tables[tabla]
    assert set(table.c.keys()) == set(esperadas)
    assert {c.name for c in table.c if c.nullable} == NULOS[tabla]
    for nombre, tipo in esperadas.items():
        col = table.c[nombre]
        if tipo == 'ENUM':
            assert col.type.enums == ENUMS[tabla, nombre]
        else:
            assert str(col.type.compile(dialect=mysql.dialect())) == tipo
    assert table.dialect_options['mysql']['engine'] == 'InnoDB'
    assert str(CreateTable(table).compile(dialect=mysql.dialect()))
    for idx in table.indexes:
        assert str(CreateIndex(idx).compile(dialect=mysql.dialect()))

@pytest.mark.parametrize(
    'tabla,pk,nombre',
    [('trabajador', 'id_trabajador', 'pk_trabajador'),
     ('verificacion_correo', 'id_verificacion', 'pk_verificacion_correo'),
     ('autorizacion_salto_vertical', 'id_autorizacion', 'pk_autorizacion_salto'),
     ('evaluacion_salto_vertical', 'id_evaluacion', 'pk_evaluacion_salto'),
     ('notificacion_correo', 'id_notificacion', 'pk_notificacion')]
)
def test_pk_y_autoincremento(tabla, pk, nombre):
    table = Base.metadata.tables[tabla]
    assert table.primary_key.name == nombre
    assert [c.name for c in table.primary_key] == [pk]
    assert table.c[pk].autoincrement is (tabla != 'evaluacion_salto_vertical')

@pytest.mark.parametrize(
    'tabla,esperados',
    [('trabajador', {'fk_trabajador_empresa': ('id_empresa', 'empresa.id_empresa', None)}),
     ('verificacion_correo',
      {'fk_verificacion_trabajador': ('id_trabajador', 'trabajador.id_trabajador', None)}),
     ('autorizacion_salto_vertical',
      {'fk_autorizacion_trabajador': ('id_trabajador', 'trabajador.id_trabajador', None),
       'fk_autorizacion_medico': ('id_medico', 'usuario.id_usuario', None)}),
     ('evaluacion_salto_vertical',
      {'fk_salto_evaluacion': ('id_evaluacion', 'evaluacion.id_evaluacion', 'CASCADE'),
       'fk_salto_autorizacion': ('id_autorizacion',
                                 'autorizacion_salto_vertical.id_autorizacion',
                                 None)}),
     ('notificacion_correo',
      {'fk_notificacion_evaluacion': ('id_evaluacion',
                                      'evaluacion.id_evaluacion',
                                      'CASCADE')})]
)
def test_claves_foraneas(tabla, esperados):
    assert {fk.name: (fk.parent.name, fk.target_fullname, fk.ondelete) for fk in Base.metadata.tables[tabla].foreign_keys} == esperados

@pytest.mark.parametrize(
    'tabla,esperados',
    [('trabajador',
      {'idx_trabajador_empresa': ('id_empresa',),
       'idx_trabajador_apellidos': ('apellidos', 'nombres')}),
     ('verificacion_correo',
      {'idx_verificacion_trabajador_estado': ('id_trabajador', 'estado'),
       'idx_verificacion_estado_expiracion': ('estado', 'fecha_expiracion')}),
     ('autorizacion_salto_vertical',
      {'idx_autorizacion_trabajador_fecha': ('id_trabajador',
                                             'fecha_decision',
                                             'id_autorizacion')}),
     ('evaluacion_salto_vertical', {}),
     ('notificacion_correo',
      {'idx_notificacion_procesamiento': ('estado', 'fecha_ultimo_intento'),
       'idx_notificacion_evaluacion': ('id_evaluacion',)})]
)
def test_indices_exactos(tabla, esperados):
    assert {i.name: tuple((c.name for c in i.columns)) for i in Base.metadata.tables[tabla].indexes} == esperados
    assert all((not i.unique for i in Base.metadata.tables[tabla].indexes))

@pytest.mark.parametrize(
    'tabla,esperados',
    [('trabajador',
      {'ck_trabajador_correo_verificado': '(correo_verificado = 0 AND '
                                          'fecha_verificacion_correo IS NULL) OR '
                                          '(correo_verificado = 1 AND '
                                          'fecha_verificacion_correo IS NOT NULL)'}),
     ('verificacion_correo',
      {'ck_verificacion_expiracion': 'fecha_expiracion > fecha_creacion',
       'ck_verificacion_estado_fecha': "(estado = 'VERIFICADO' AND fecha_verificacion IS "
                                       "NOT NULL) OR (estado <> 'VERIFICADO' AND "
                                       'fecha_verificacion IS NULL)',
       'ck_verificacion_fecha': 'fecha_verificacion IS NULL OR (fecha_verificacion >= '
                                'fecha_creacion AND fecha_verificacion < '
                                'fecha_expiracion)'}),
     ('autorizacion_salto_vertical',
      {'ck_autorizacion_observacion': 'CHAR_LENGTH(TRIM(observacion)) > 0',
       'ck_autorizacion_vencimiento': "fecha_vencimiento IS NULL OR (estado = 'AUTORIZADO' "
                                      'AND fecha_vencimiento > fecha_decision)'}),
     ('evaluacion_salto_vertical',
      {'ck_salto_peso': 'peso_kg BETWEEN 20 AND 300',
       'ck_salto_alcances': 'alcance_salto_cm > alcance_pie_cm',
       'ck_salto_altura': 'alcance_salto_cm - alcance_pie_cm <= 150'}),
     ('notificacion_correo',
      {'ck_notificacion_estado_fecha': "(estado = 'ENVIADO' AND fecha_envio IS NOT NULL) "
                                       "OR (estado <> 'ENVIADO' AND fecha_envio IS NULL)",
       'ck_notificacion_reserva': "(estado = 'PROCESANDO' AND reserva_token IS NOT NULL AND fecha_ultimo_intento IS NOT NULL AND intentos > 0) OR (estado <> 'PROCESANDO' AND reserva_token IS NULL)",
       'ck_notificacion_tipo_error': "tipo_error IS NULL OR estado = 'ERROR'"})]
)
def test_checks_exactos(tabla, esperados):
    assert {c.name: str(c.sqltext) for c in Base.metadata.tables[tabla].constraints if isinstance(c, CheckConstraint)} == esperados
    unicos = [c for c in Base.metadata.tables[tabla].constraints if isinstance(c, UniqueConstraint)]
    assert len(unicos) == (1 if tabla == 'trabajador' else 0)
    if unicos:
        assert unicos[0].name == 'uq_trabajador_documento' and tuple((c.name for c in unicos[0])) == ('tipo_documento', 'numero_documento')

def test_relaciones_bidireccionales_sin_delete_orm():
    configure_mappers()
    assert sum((len(m.relationships) for m in Base.registry.mappers)) == 28
    for m in Base.registry.mappers:
        for rel in m.relationships:
            assert rel.back_populates
            inverse = rel.mapper.relationships[rel.back_populates]
            assert inverse.mapper is m and inverse.back_populates == rel.key
            assert not rel.cascade.delete and (not rel.cascade.delete_orphan)
            if rel.uselist:
                assert rel.passive_deletes == 'all'
    for cls, rel in [(models.Trabajador, 'verificaciones_correo'), (models.Trabajador, 'autorizaciones_salto_vertical'), (models.Usuario, 'autorizaciones_salto_vertical'), (models.AutorizacionSaltoVertical, 'evaluaciones_salto_vertical')]:
        assert inspect(cls).relationships[rel].uselist
    assert not inspect(models.EvaluacionSaltoVertical).relationships['autorizacion'].uselist
    medico = models.Usuario()
    trabajador = models.Trabajador()
    autorizacion = models.AutorizacionSaltoVertical(medico=medico, trabajador=trabajador)
    primero = models.EvaluacionSaltoVertical(autorizacion=autorizacion)
    segundo = models.EvaluacionSaltoVertical(autorizacion=autorizacion)
    assert autorizacion in medico.autorizaciones_salto_vertical
    assert autorizacion in trabajador.autorizaciones_salto_vertical
    assert autorizacion.evaluaciones_salto_vertical == [primero, segundo]
FECHA = datetime(2026, 11, 29, 12)

def entidades():
    rol = models.Rol(id_rol=1, nombre='MEDICO_OCUPACIONAL', descripcion=None)
    usuario = models.Usuario(
        id_usuario=1,
        id_rol=1,
        nombres='Ana',
        apellidos='Pérez',
        correo='ana@empresa.pe',
        nombre_usuario='ana',
        password_hash='no-exponer',
        activo=1,
        ultimo_acceso=None,
        fecha_creacion=FECHA,
        fecha_actualizacion=FECHA
    )
    auditoria = models.Auditoria(
        id_auditoria=1,
        id_usuario=1,
        accion='CREAR',
        entidad=None,
        id_entidad=None,
        detalle={},
        direccion_ip=None,
        fecha=FECHA
    )
    empresa = models.Empresa(
        id_empresa=1,
        ruc='12345678901',
        razon_social='Empresa',
        nombre_contacto=None,
        correo_contacto=None,
        telefono=None,
        direccion=None,
        activo=1,
        fecha_creacion=FECHA,
        fecha_actualizacion=FECHA
    )
    trabajador = models.Trabajador(
        id_trabajador=1,
        id_empresa=1,
        tipo_documento='DNI',
        numero_documento='12345678',
        nombres='Ana María',
        apellidos='De la Cruz',
        fecha_nacimiento=date(1990, 1, 1),
        sexo='F',
        correo='ana@empresa.pe',
        correo_verificado=1,
        fecha_verificacion_correo=FECHA,
        telefono=None,
        cargo=None,
        area=None,
        activo=1,
        fecha_creacion=FECHA,
        fecha_actualizacion=FECHA
    )
    tipo = models.TipoEvaluacion(id_tipo_evaluacion=1, codigo='IMC', nombre='IMC', descripcion=None)
    clasificacion = models.ClasificacionIMC(
        id_clasificacion=1,
        nombre='Ejemplo técnico',
        imc_minimo=Decimal('18'),
        imc_maximo=Decimal('25'),
        orden=1
    )
    evaluacion = models.Evaluacion(
        id_evaluacion=1,
        id_trabajador=1,
        id_tipo_evaluacion=1,
        id_usuario_registro=1,
        fecha_evaluacion=FECHA,
        observaciones=None,
        fecha_registro=FECHA
    )
    imc = models.EvaluacionIMC(
        id_evaluacion=1,
        peso_kg=Decimal('70'),
        talla_m=Decimal('1.70'),
        imc=Decimal('24.22'),
        id_clasificacion=1,
        evaluacion=evaluacion,
        clasificacion=clasificacion
    )
    salto = models.EvaluacionSaltoVertical(
        id_evaluacion=2,
        id_autorizacion=1,
        peso_kg=Decimal('70'),
        alcance_pie_cm=Decimal('200'),
        alcance_salto_cm=Decimal('250'),
        altura_salto_cm=Decimal('50'),
        potencia_pico_w=Decimal('4151'),
        evaluacion=models.Evaluacion(id_evaluacion=2, id_trabajador=1, id_tipo_evaluacion=2, id_usuario_registro=1, fecha_evaluacion=FECHA, observaciones=None, fecha_registro=FECHA)
    )
    notificacion = models.NotificacionCorreo(
        id_notificacion=1,
        id_evaluacion=1,
        correo_destino='ana@empresa.pe',
        asunto='Resultados',
        tipo='RESULTADO',
        estado='PENDIENTE',
        intentos=0,
        mensaje_error=None,
        fecha_creacion=FECHA,
        fecha_envio=None
    )
    verificacion = models.VerificacionCorreo(
        id_verificacion=1,
        id_trabajador=1,
        correo_destino='ana@empresa.pe',
        codigo_hash='a' * 64,
        estado='PENDIENTE',
        intentos=0,
        fecha_creacion=FECHA,
        fecha_expiracion=FECHA + timedelta(minutes=10),
        fecha_verificacion=None
    )
    autorizacion = models.AutorizacionSaltoVertical(
        id_autorizacion=1,
        id_trabajador=1,
        id_medico=1,
        estado='AUTORIZADO',
        observacion='Revisión médica',
        fecha_decision=FECHA,
        fecha_vencimiento=None
    )
    return [rol, usuario, auditoria, empresa, trabajador, tipo, clasificacion, evaluacion, imc, salto, notificacion, verificacion, autorizacion]

@pytest.mark.parametrize('indice', range(13))
def test_serializacion_orm_sin_secretos(indice):
    obj = entidades()[indice]
    contrato = getattr(schemas, type(obj).__name__ + 'Response')
    respuesta = contrato.model_validate(obj)
    salida = respuesta.model_dump_json()
    assert 'password_hash' not in salida and 'codigo_hash' not in salida
    assert 'no-exponer' not in salida and 'a' * 64 not in salida

@pytest.mark.parametrize('tabla', ['verificacion_correo', 'autorizacion_salto_vertical'])
@pytest.mark.parametrize('estado', ['VENCIDO', 'SIN_DECISION'])
def test_enum_rechaza_estados_ajenos_al_persistir(tabla, estado):
    procesar = Base.metadata.tables[tabla].c.estado.type.bind_processor(mysql.dialect())
    with pytest.raises(LookupError):
        procesar(estado)

def test_autorizacion_enum_no_persistir_pendiente():
    procesar = Base.metadata.tables['autorizacion_salto_vertical'].c.estado.type.bind_processor(mysql.dialect())
    with pytest.raises(LookupError):
        procesar('PENDIENTE')

@pytest.mark.parametrize('tabla', COLUMNAS)
def test_defaults_exactos(tabla):
    esperados = {}
    if tabla in {'usuario', 'empresa', 'trabajador'}:
        esperados.update(activo='1', fecha_creacion='CURRENT_TIMESTAMP', fecha_actualizacion='CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP')
    if tabla == 'trabajador':
        esperados.update(tipo_documento="'DNI'", correo_verificado='0')
    if tabla == 'auditoria':
        esperados['fecha'] = 'CURRENT_TIMESTAMP'
    if tabla == 'evaluacion':
        esperados['fecha_registro'] = 'CURRENT_TIMESTAMP'
    if tabla == 'autorizacion_salto_vertical':
        esperados['fecha_decision'] = 'CURRENT_TIMESTAMP'
    if tabla in {'verificacion_correo', 'notificacion_correo'}:
        esperados.update(estado="'PENDIENTE'", intentos='0', fecha_creacion='CURRENT_TIMESTAMP')
    if tabla == 'notificacion_correo':
        esperados['tipo'] = "'RESULTADO'"
    table = Base.metadata.tables[tabla]
    assert {c.name: str(c.server_default.arg) for c in table.c if c.server_default is not None} == esperados
    assert all((c.default is None and c.onupdate is None for c in table.c))
    for c in table.c:
        assert (c.server_onupdate is not None) == (c.name == 'fecha_actualizacion')


@pytest.mark.parametrize(
    'tabla,pk,nombre',
    [('rol', 'id_rol', 'pk_rol'),
     ('usuario', 'id_usuario', 'pk_usuario'),
     ('auditoria', 'id_auditoria', 'pk_auditoria'),
     ('empresa', 'id_empresa', 'pk_empresa'),
     ('tipo_evaluacion', 'id_tipo_evaluacion', 'pk_tipo_evaluacion'),
     ('clasificacion_imc', 'id_clasificacion', 'pk_clasificacion_imc'),
     ('evaluacion', 'id_evaluacion', 'pk_evaluacion'),
     ('evaluacion_imc', 'id_evaluacion', 'pk_evaluacion_imc')]
)
def test_claves_primarias_originales(tabla, pk, nombre):
    table = Base.metadata.tables[tabla]
    assert table.primary_key.name == nombre
    assert [c.name for c in table.primary_key] == [pk]
    assert table.c[pk].autoincrement is (tabla != "evaluacion_imc")


@pytest.mark.parametrize(
    'tabla,esperadas',
    [('rol', {}),
     ('usuario', {'fk_usuario_rol': ('id_rol', 'rol.id_rol', None)}),
     ('auditoria',
      {'fk_auditoria_usuario': ('id_usuario', 'usuario.id_usuario', 'SET NULL')}),
     ('empresa', {}),
     ('tipo_evaluacion', {}),
     ('clasificacion_imc', {}),
     ('evaluacion',
      {'fk_evaluacion_trabajador': ('id_trabajador', 'trabajador.id_trabajador', None),
       'fk_evaluacion_tipo': ('id_tipo_evaluacion',
                              'tipo_evaluacion.id_tipo_evaluacion',
                              None),
       'fk_evaluacion_usuario': ('id_usuario_registro', 'usuario.id_usuario', None)}),
     ('evaluacion_imc',
      {'fk_imc_evaluacion': ('id_evaluacion', 'evaluacion.id_evaluacion', 'CASCADE'),
       'fk_imc_clasificacion': ('id_clasificacion',
                                'clasificacion_imc.id_clasificacion',
                                None)})]
)
def test_claves_foraneas_originales(tabla, esperadas):
    tabla_orm = Base.metadata.tables[tabla]
    reales = {fk.name: (fk.parent.name, fk.target_fullname, fk.ondelete) for fk in tabla_orm.foreign_keys}
    assert reales == esperadas


@pytest.mark.parametrize(
    'tabla,esperados',
    [('rol', {'uq_rol_nombre': ('nombre',)}),
     ('usuario',
      {'uq_usuario_correo': ('correo',), 'uq_usuario_nombre_usuario': ('nombre_usuario',)}),
     ('auditoria', {}),
     ('empresa', {'uq_empresa_ruc': ('ruc',)}),
     ('tipo_evaluacion', {'uq_tipo_evaluacion_codigo': ('codigo',)}),
     ('clasificacion_imc', {'uq_clasificacion_imc_nombre': ('nombre',)}),
     ('evaluacion', {}),
     ('evaluacion_imc', {})]
)
def test_unique_originales(tabla, esperados):
    restricciones = Base.metadata.tables[tabla].constraints
    reales = {c.name: tuple(col.name for col in c.columns) for c in restricciones if isinstance(c, UniqueConstraint)}
    assert reales == esperados


@pytest.mark.parametrize(
    'tabla,esperados',
    [('rol', {}),
     ('usuario', {}),
     ('auditoria',
      {'idx_auditoria_usuario_fecha': ('id_usuario', 'fecha'),
       'idx_auditoria_entidad': ('entidad', 'id_entidad')}),
     ('empresa', {}),
     ('tipo_evaluacion', {}),
     ('clasificacion_imc', {}),
     ('evaluacion',
      {'idx_evaluacion_trabajador_fecha': ('id_trabajador', 'fecha_evaluacion'),
       'idx_evaluacion_tipo_fecha': ('id_tipo_evaluacion', 'fecha_evaluacion')}),
     ('evaluacion_imc', {})]
)
def test_indices_originales(tabla, esperados):
    indices = Base.metadata.tables[tabla].indexes
    assert {i.name: tuple(c.name for c in i.columns) for i in indices} == esperados
    assert all(not i.unique for i in indices)


@pytest.mark.parametrize(
    'tabla,esperados',
    [('rol', {}),
     ('usuario', {}),
     ('auditoria', {}),
     ('empresa', {'ck_empresa_ruc': "ruc REGEXP '^[0-9]{11}$'"}),
     ('tipo_evaluacion', {}),
     ('clasificacion_imc', {'ck_clasificacion_imc_rango': 'imc_minimo < imc_maximo'}),
     ('evaluacion', {}),
     ('evaluacion_imc',
      {'ck_imc_peso': 'peso_kg BETWEEN 20 AND 300',
       'ck_imc_talla': 'talla_m BETWEEN 1.00 AND 2.50'})]
)
def test_checks_originales(tabla, esperados):
    restricciones = Base.metadata.tables[tabla].constraints
    assert {c.name: str(c.sqltext) for c in restricciones if isinstance(c, CheckConstraint)} == esperados


def test_hash_ascii_bin_y_json_nullable():
    codigo = Base.metadata.tables["verificacion_correo"].c.codigo_hash.type
    assert codigo.length == 64 and codigo.charset == "ascii" and codigo.collation == "ascii_bin"
    assert Base.metadata.tables["auditoria"].c.detalle.type.none_as_null is True


@pytest.mark.parametrize(
    'clase,relacion,coleccion',
    [(models.Rol, 'usuarios', True), (models.Usuario, 'rol', False), (models.Usuario, 'auditorias', True), (models.Usuario, 'evaluaciones', True), (models.Usuario, 'autorizaciones_salto_vertical', True), (models.Auditoria, 'usuario', False), (models.Empresa, 'trabajadores', True), (models.Trabajador, 'empresa', False), (models.Trabajador, 'evaluaciones', True), (models.Trabajador, 'verificaciones_correo', True), (models.Trabajador, 'autorizaciones_salto_vertical', True), (models.VerificacionCorreo, 'trabajador', False), (models.AutorizacionSaltoVertical, 'trabajador', False), (models.AutorizacionSaltoVertical, 'medico', False), (models.AutorizacionSaltoVertical, 'evaluaciones_salto_vertical', True), (models.TipoEvaluacion, 'evaluaciones', True), (models.ClasificacionIMC, 'evaluaciones_imc', True), (models.Evaluacion, 'trabajador', False), (models.Evaluacion, 'tipo_evaluacion', False), (models.Evaluacion, 'usuario_registro', False), (models.Evaluacion, 'detalle_imc', False), (models.Evaluacion, 'detalle_salto_vertical', False), (models.Evaluacion, 'notificaciones', True), (models.EvaluacionIMC, 'evaluacion', False), (models.EvaluacionIMC, 'clasificacion', False), (models.EvaluacionSaltoVertical, 'evaluacion', False), (models.EvaluacionSaltoVertical, 'autorizacion', False), (models.NotificacionCorreo, 'evaluacion', False)]
)
def test_cardinalidades_completas(clase, relacion, coleccion):
    assert inspect(clase).relationships[relacion].uselist is coleccion
