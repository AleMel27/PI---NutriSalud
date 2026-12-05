from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.clasificacion_imc import ClasificacionIMC
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.notificacion_correo import NotificacionCorreo
from app.models.usuario import Usuario
from app.repositories import auditoria_repository, notificacion_correo_repository
from app.schemas.filtros import EvaluacionFiltros
from app.schemas.paginacion import PaginacionParams
from app.services import evaluacion_service as comun, evaluacion_imc_service as imc, evaluacion_salto_vertical_service as salto
from tests.integration.evaluaciones_datos import entorno_evaluaciones, roles_rbac, entrada_evaluacion, correccion_evaluacion


def contar(session, modelo, e):
    if modelo is Evaluacion:
        return session.scalar(select(func.count()).select_from(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador))
    if modelo is Auditoria:
        return session.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.entidad == 'evaluacion', Auditoria.id_usuario.in_(e.actores.values())))
    return session.scalar(select(func.count()).select_from(NotificacionCorreo).join(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador))


@pytest.mark.parametrize('modulo', [imc, salto])
def test_registro_real_cabecera_detalle_auditoria_notificacion(db, entorno_evaluaciones, motor_pruebas, modulo):
    e = entorno_evaluaciones
    salida = modulo.registrar(db, entrada_evaluacion(e, modulo), actor=db.get(Usuario, e.actores['EVALUADOR']))
    assert not db.in_transaction() and salida.evaluacion.observaciones is None
    with Session(motor_pruebas) as lector:
        cab = lector.get(Evaluacion, salida.id_evaluacion)
        assert cab.id_usuario_registro == e.actores['EVALUADOR'] and cab.id_trabajador == e.trabajador
        assert cab.observaciones == 'Nota clínica reservada'
        if modulo is imc:
            detalle = lector.get(EvaluacionIMC, salida.id_evaluacion)
            assert detalle.imc == Decimal('24.49') and detalle.id_clasificacion == e.clases[1]
        else:
            detalle = lector.get(EvaluacionSaltoVertical, salida.id_evaluacion)
            assert detalle.id_autorizacion == e.decision
            assert detalle.altura_salto_cm == Decimal('40.0') and detalle.potencia_pico_w == Decimal('3770.50')
        noti = lector.scalar(select(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion == salida.id_evaluacion))
        assert (noti.tipo, noti.estado, noti.intentos, noti.fecha_envio, noti.correo_destino) == ('RESULTADO', 'PENDIENTE', 0, None, e.correo)
        assert contar(lector, Auditoria, e) == 1


@pytest.mark.parametrize('modulo', [imc, salto])
def test_administrador_no_registra_ni_corrige(db, entorno_evaluaciones, modulo):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['ADMINISTRADOR'])
    with pytest.raises(AppError) as error:
        modulo.registrar(db, entrada_evaluacion(e, modulo), actor=actor)
    assert error.value.code == 'ACCESO_DENEGADO'
    with pytest.raises(AppError) as error:
        modulo.corregir(db, 1, correccion_evaluacion(modulo, peso_kg='80.00'), actor=actor)
    assert error.value.code == 'ACCESO_DENEGADO'


@pytest.mark.parametrize('problema', ['ausente', 'solapada'])
def test_clasificacion_real_invalida_no_deja_evaluacion_parcial(db, entorno_evaluaciones, motor_pruebas, problema):
    e = entorno_evaluaciones
    if problema == 'ausente':
        db.execute(delete(ClasificacionIMC).where(ClasificacionIMC.id_clasificacion.in_(e.clases)))
    else:
        db.add(ClasificacionIMC(id_clasificacion=e.libre_clase, nombre=f'Extra {e.marca}', imc_minimo=20, imc_maximo=27, orden=7))
        e.clases.append(e.libre_clase)
    db.commit()
    with pytest.raises(AppError) as error:
        imc.registrar(db, entrada_evaluacion(e, imc), actor=db.get(Usuario, e.actores['EVALUADOR']))
    assert error.value.code == 'CLASIFICACION_NO_DISPONIBLE'
    with Session(motor_pruebas) as lector:
        assert all(contar(lector, m, e) == 0 for m in [Evaluacion, Auditoria, NotificacionCorreo])


@pytest.mark.parametrize('modulo', [imc, salto])
def test_correccion_real_recalcula_conserva_identidad_y_notificaciones(db, entorno_evaluaciones, motor_pruebas, modulo):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    primera = modulo.registrar(db, entrada_evaluacion(e, modulo), actor=actor)
    salida = modulo.corregir(db, primera.id_evaluacion, correccion_evaluacion(modulo, peso_kg='80.00'), actor=actor)
    assert salida.id_evaluacion == primera.id_evaluacion and salida.evaluacion.id_usuario_registro == actor.id_usuario
    assert salida.peso_kg == Decimal('80.00')
    if modulo is imc:
        assert salida.imc == Decimal('26.12') and salida.id_clasificacion == e.clases[2]
        assert salida.clasificacion.id_clasificacion == salida.id_clasificacion
    else:
        assert salida.potencia_pico_w == Decimal('3997.00') and salida.id_autorizacion == e.decision
    with Session(motor_pruebas) as lector:
        filas = lector.scalars(select(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion == salida.id_evaluacion).order_by(NotificacionCorreo.id_notificacion)).all()
        assert [n.tipo for n in filas] == ['RESULTADO', 'RESULTADO']
        assert [n.estado for n in filas] == ['CANCELADO', 'PENDIENTE']
        assert all(n.fecha_envio is None for n in filas)
        evento = lector.scalar(select(Auditoria).where(Auditoria.entidad == 'evaluacion', Auditoria.id_entidad == salida.id_evaluacion,
            Auditoria.accion == 'CORREGIR_EVALUACION'))
        assert evento.detalle['cambios']['peso_kg'] == {'antes': '75.00', 'despues': '80.00'}
        assert 'reservada' not in str(evento.detalle)


def test_correccion_historica_no_exige_autorizacion_nueva(db, entorno_evaluaciones):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    primera = salto.registrar(db, entrada_evaluacion(e, salto), actor=actor)
    db.add(AutorizacionSaltoVertical(id_trabajador=e.trabajador, id_medico=e.actores['MEDICO_OCUPACIONAL'], estado='NO_AUTORIZADO',
        observacion='Restricción sintética posterior', fecha_decision=e.reloj.ahora))
    db.commit()
    salida = salto.corregir(db, primera.id_evaluacion, correccion_evaluacion(salto, alcance_salto_cm='265.0'), actor=actor)
    assert salida.id_autorizacion == e.decision and salida.altura_salto_cm == Decimal('45.0')
    with pytest.raises(AppError) as error:
        salto.registrar(db, entrada_evaluacion(e, salto), actor=actor)
    assert error.value.code == 'SALTO_NO_AUTORIZADO'


@pytest.mark.parametrize('fecha', ['valida', 'anterior', 'vencida'])
def test_correccion_fecha_salto_conserva_autorizacion_aplicable(db, entorno_evaluaciones, fecha):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    primera = salto.registrar(db, entrada_evaluacion(e, salto), actor=actor)
    if fecha == 'anterior': nueva = e.fecha - timedelta(days=2)
    else: nueva = e.fecha + timedelta(minutes=1)
    if fecha == 'vencida':
        db.get(AutorizacionSaltoVertical, e.decision).fecha_vencimiento = nueva
        db.commit()
    if fecha == 'valida':
        salida = salto.corregir(db, primera.id_evaluacion, correccion_evaluacion(salto, fecha_evaluacion=nueva), actor=actor)
        assert salida.id_autorizacion == e.decision and salida.evaluacion.fecha_evaluacion == nueva
    else:
        with pytest.raises(AppError) as error:
            salto.corregir(db, primera.id_evaluacion, correccion_evaluacion(salto, fecha_evaluacion=nueva), actor=actor)
        assert error.value.code == ('AUTORIZACION_VENCIDA' if fecha == 'vencida' else 'AUTORIZACION_NO_VIGENTE')


@pytest.mark.parametrize('modulo', [imc, salto])
def test_noop_y_ajena_no_agregan_eventos(db, entorno_evaluaciones, motor_pruebas, modulo):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    salida = modulo.registrar(db, entrada_evaluacion(e, modulo), actor=actor)
    for quien, codigo in [(actor, 'EVALUACION_SIN_CAMBIOS'), (db.get(Usuario, e.actores['otro_evaluador']), 'EVALUACION_AJENA')]:
        with pytest.raises(AppError) as error:
            modulo.corregir(db, salida.id_evaluacion, correccion_evaluacion(modulo, peso_kg='75.00'), actor=quien)
        assert error.value.code == codigo
    with Session(motor_pruebas) as lector:
        assert contar(lector, Auditoria, e) == contar(lector, NotificacionCorreo, e) == 1


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('corregir', [False, True])
@pytest.mark.parametrize('paso', ['auditoria', 'notificacion'])
def test_atomicidad_fallo_mysql_real_revierte_cuatro_partes(db, entorno_evaluaciones, motor_pruebas, monkeypatch, modulo, corregir, paso):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    anterior = modulo.registrar(db, entrada_evaluacion(e, modulo), actor=actor) if corregir else None
    repo = auditoria_repository if paso == 'auditoria' else notificacion_correo_repository
    original = repo.registrar
    def fallar(session, entidad):
        if paso == 'auditoria': entidad.accion = None
        else: entidad.asunto = None
        return original(session, entidad)
    monkeypatch.setattr(repo, 'registrar', fallar)
    with pytest.raises(IntegrityError) as error:
        if corregir: modulo.corregir(db, anterior.id_evaluacion, correccion_evaluacion(modulo, peso_kg='80.00'), actor=actor)
        else: modulo.registrar(db, entrada_evaluacion(e, modulo), actor=actor)
    assert error.value.orig.args[0] == 1048 and not db.in_transaction()
    with Session(motor_pruebas) as lector:
        assert all(contar(lector, m, e) == (1 if corregir else 0) for m in [Evaluacion, Auditoria, NotificacionCorreo])
        if corregir:
            modelo = EvaluacionIMC if modulo is imc else EvaluacionSaltoVertical
            assert lector.get(modelo, anterior.id_evaluacion).peso_kg == Decimal('75.00')


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('rol', ['MEDICO_OCUPACIONAL', 'EVALUADOR'])
def test_detalle_privado_con_dos_select_y_serializacion_sin_n_mas_uno(db, entorno_evaluaciones, motor_pruebas, consultas, modulo, rol):
    e = entorno_evaluaciones
    salida = modulo.registrar(db, entrada_evaluacion(e, modulo), actor=db.get(Usuario, e.actores['EVALUADOR']))
    with Session(motor_pruebas, info={'clases_evaluacion': e.clases}) as nueva:
        actor = nueva.get(Usuario, e.actores[rol])
        consultas.clear()
        detalle = modulo.buscar_por_id(nueva, salida.id_evaluacion, actor=actor)
        assert len(consultas) == 2
        assert ('observaciones' in consultas[-1]) == (rol == 'MEDICO_OCUPACIONAL')
    detalle.model_dump_json()
    assert len(consultas) == 2
    assert (detalle.evaluacion.observaciones is None) == (rol == 'EVALUADOR')


@pytest.mark.parametrize('size', [1, 10, 50])
@pytest.mark.parametrize('rol', ['MEDICO_OCUPACIONAL', 'EVALUADOR'])
def test_listar_historial_filtros_propiedad_y_tres_select(db, entorno_evaluaciones, motor_pruebas, consultas, size, rol):
    e = entorno_evaluaciones
    for nombre in ['EVALUADOR'] * 3 + ['otro_evaluador'] * 2:
        imc.registrar(db, entrada_evaluacion(e, imc), actor=db.get(Usuario, e.actores[nombre]))
    filtros = EvaluacionFiltros(id_trabajador=e.trabajador, id_empresa=e.empresa, id_tipo_evaluacion=e.tipo_imc,
        desde=e.fecha, hasta=e.fecha + timedelta(seconds=1))
    with Session(motor_pruebas, info={'clases_evaluacion': e.clases}) as nueva:
        actor = nueva.get(Usuario, e.actores[rol])
        consultas.clear()
        salida = comun.listar(nueva, filtros, PaginacionParams(size=size), actor=actor)
        assert salida.total == (3 if rol == 'EVALUADOR' else 5)
        assert len(salida.items) == min(size, salida.total) and len(consultas) == 3
        assert (all(c.observaciones is None for c in salida.items)) == (rol == 'EVALUADOR')
    salida.model_dump_json()
    assert len(consultas) == 3
    assert comun.historial(db, e.trabajador, PaginacionParams(page=20, size=5), actor=db.get(Usuario, e.actores[rol])).items == []


@pytest.mark.parametrize('modulo,registro,correccion', [(imc, 7, 9), (salto, 9, 8)])
def test_select_reales_de_registro_y_correccion(db, entorno_evaluaciones, motor_pruebas, consultas, modulo, registro, correccion):
    e = entorno_evaluaciones
    with Session(motor_pruebas, info={'clases_evaluacion': e.clases}, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores['EVALUADOR'])
        consultas.clear()
        salida = modulo.registrar(nueva, entrada_evaluacion(e, modulo), actor=actor)
        assert len(consultas) == registro, ' | '.join(q.split('FROM ', 1)[-1].split('WHERE')[0].strip() for q in consultas[-3:])
        consultas.clear()
        salida = modulo.corregir(nueva, salida.id_evaluacion, correccion_evaluacion(modulo, peso_kg='80.00'), actor=actor)
        # La carga del actor expirado se hace dentro de la autorización actual, sin SELECT previo.
        # Guardia activa, historia confirmada/incierta y dos lecturas de lote cancelable.
        assert len(consultas) == correccion + 4
        assert len([q for q in consultas if "FROM notificacion_correo" in q]) == 4
    salida.model_dump_json()
    assert len(consultas) == correccion + 4


@pytest.mark.parametrize('problema', ['ausente', 'solapada'])
def test_correccion_imc_sin_clasificacion_valida_conserva_anterior(db, entorno_evaluaciones, motor_pruebas, problema):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    anterior = imc.registrar(db, entrada_evaluacion(e, imc), actor=actor)
    if problema == 'ausente':
        db.execute(delete(ClasificacionIMC).where(ClasificacionIMC.id_clasificacion == e.clases[2]))
    else:
        db.add(ClasificacionIMC(id_clasificacion=e.libre_clase, nombre=f'Extra {e.marca}', imc_minimo=25, imc_maximo=29, orden=7))
        e.clases.append(e.libre_clase)
    db.commit()
    with pytest.raises(AppError) as error:
        imc.corregir(db, anterior.id_evaluacion, correccion_evaluacion(imc, peso_kg='80.00'), actor=actor)
    assert error.value.code == 'CLASIFICACION_NO_DISPONIBLE'
    with Session(motor_pruebas) as lector:
        assert lector.get(EvaluacionIMC, anterior.id_evaluacion).peso_kg == Decimal('75.00')
        assert contar(lector, Auditoria, e) == contar(lector, NotificacionCorreo, e) == 1


def test_correccion_salto_mezcla_invalida_no_deja_cambios(db, entorno_evaluaciones, motor_pruebas):
    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    anterior = salto.registrar(db, entrada_evaluacion(e, salto), actor=actor)
    with pytest.raises(AppError) as error:
        salto.corregir(db, anterior.id_evaluacion, correccion_evaluacion(salto, alcance_pie_cm='270.0'), actor=actor)
    assert error.value.code == 'ERROR_VALIDACION'
    with Session(motor_pruebas) as lector:
        assert lector.get(EvaluacionSaltoVertical, anterior.id_evaluacion).alcance_pie_cm == Decimal('220.0')
        assert contar(lector, NotificacionCorreo, e) == 1


def test_correo_actual_verificado_en_correccion_y_notificaciones_historicas(db, entorno_evaluaciones):
    from app.schemas.trabajador import TrabajadorUpdate
    from app.models.trabajador import Trabajador
    from app.services import trabajador_service

    e = entorno_evaluaciones
    actor = db.get(Usuario, e.actores['EVALUADOR'])
    anterior = imc.registrar(db, entrada_evaluacion(e, imc), actor=actor)
    trabajador_service.actualizar(db, e.trabajador, TrabajadorUpdate(correo='actual-evaluacion@example.com'), actor=actor)
    with pytest.raises(AppError) as error:
        imc.corregir(db, anterior.id_evaluacion, correccion_evaluacion(imc, peso_kg='80.00'), actor=actor)
    assert error.value.code == 'CORREO_NO_VERIFICADO'
    worker = db.get(Trabajador, e.trabajador)
    worker.correo_verificado, worker.fecha_verificacion_correo = True, e.reloj.ahora
    db.commit()  # Verificación sintética; sin correo real.
    imc.corregir(db, anterior.id_evaluacion, correccion_evaluacion(imc, peso_kg='80.00'), actor=actor)
    correos = db.scalars(select(NotificacionCorreo.correo_destino).where(
        NotificacionCorreo.id_evaluacion == anterior.id_evaluacion).order_by(NotificacionCorreo.id_notificacion)).all()
    assert correos == [e.correo, 'actual-evaluacion@example.com']


@pytest.mark.parametrize('modulo', [comun, imc, salto])
def test_consulta_ajena_o_administrativa_denegada(db, entorno_evaluaciones, modulo):
    e = entorno_evaluaciones
    original_modulo = salto if modulo is salto else imc
    salida = original_modulo.registrar(db, entrada_evaluacion(e, original_modulo), actor=db.get(Usuario, e.actores['EVALUADOR']))
    for rol in ['otro_evaluador', 'ADMINISTRADOR']:
        with pytest.raises(AppError) as error:
            modulo.buscar_por_id(db, salida.id_evaluacion, actor=db.get(Usuario, e.actores[rol]))
        assert error.value.code == 'ACCESO_DENEGADO'
