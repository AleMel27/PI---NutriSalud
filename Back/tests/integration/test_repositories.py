from datetime import timedelta
from decimal import Decimal

from app.models.clasificacion_imc import ClasificacionIMC
from app.models.empresa import Empresa
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import (
    auditoria_repository as aud, autorizacion_salto_vertical_repository as aut,
    clasificacion_imc_repository as cla, empresa_repository as emp,
    evaluacion_repository as eva, evaluacion_imc_repository as imc,
    evaluacion_salto_vertical_repository as salto, notificacion_correo_repository as noti,
    rol_repository as rol, tipo_evaluacion_repository as tipo,
    trabajador_repository as tra, usuario_repository as usu, verificacion_correo_repository as ver,
)
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from tests.integration.datos import (
    auditoria, autorizacion, detalle_imc, detalle_salto, evaluacion, notificacion, verificacion,
)


def test_rol_y_catalogos(db, catalogos):
    medico = rol.buscar_por_id(db, catalogos.rol)
    assert rol.buscar_por_nombre(db, "MEDICO_OCUPACIONAL") is medico
    assert medico in rol.listar(db)
    assert rol.buscar_por_nombre(db, "ROL_INEXISTENTE_PRUEBA") is None
    assert tipo.buscar_por_codigo(db, "IMC").id_tipo_evaluacion == catalogos.imc
    assert tipo.buscar_por_id(db, catalogos.salto).codigo == "SALTO_VERTICAL"
    assert {t.codigo for t in tipo.listar(db)} >= {"IMC", "SALTO_VERTICAL"}
    clases = cla.listar(db)
    assert [(c.orden, c.id_clasificacion) for c in clases] == sorted((c.orden, c.id_clasificacion) for c in clases)
    assert cla.buscar_por_id(db, catalogos.clases[0]) in clases


def test_usuarios(db, datos):
    usuario = Usuario(id_rol=datos.catalogos.rol, nombres="Registro", apellidos="Sintético",
                      correo=f"nuevo-{datos.marca}@example.com", nombre_usuario=f"nuevo-{datos.marca}", password_hash="hash-ficticio")
    assert usu.registrar(db, usuario) is usuario
    assert usu.buscar_por_id(db, usuario.id_usuario) is usuario
    assert usu.buscar_por_nombre_usuario(db, usuario.nombre_usuario).password_hash == "hash-ficticio"
    assert usu.buscar_por_correo(db, usuario.correo) is usuario
    assert usu.buscar_por_nombre_usuario(db, f"ausente-{datos.marca}") is None
    usuario.activo = False
    usuario.nombres = "Modificado"
    usu.actualizar(db, usuario)
    filtros = dict(id_rol=datos.catalogos.rol, activo=False)
    assert usuario in usu.listar(db, **filtros, limit=10000)
    assert usu.contar(db, **filtros) >= 1
    db.expire(usuario)
    assert usuario.nombres == "Modificado" and usuario.activo == 0


def test_empresas_filtros_paginacion_y_autoescape(db, datos):
    segunda = Empresa(ruc=str((int(datos.empresa.ruc) + 1) % 10**11).zfill(11), razon_social=f"Prueba {datos.marca} 50XY/", activo=0)
    emp.registrar(db, segunda)
    assert emp.buscar_por_id(db, segunda.id_empresa) is segunda
    assert emp.buscar_por_ruc(db, segunda.ruc) is segunda
    filtros = dict(busqueda=datos.marca)
    assert emp.contar(db, **filtros) == 2
    assert emp.contar(db, **filtros, activo=False) == 1
    assert emp.contar(db, **filtros, activo=True) == 1
    assert emp.listar(db, **filtros, offset=1, limit=1) == [segunda]
    assert emp.listar(db, **filtros, offset=9, limit=1) == []
    for termino in ["50%", "_/", "50%_/"]:
        assert datos.empresa in emp.listar(db, busqueda=termino, limit=10000)
        assert segunda not in emp.listar(db, busqueda=termino, limit=10000)
    segunda.razon_social = "Prueba actualizada"
    emp.actualizar(db, segunda)
    db.expire(segunda)
    assert segunda.razon_social == "Prueba actualizada"


def test_trabajadores_filtros_documento_y_actualizacion(db, datos):
    otro = Trabajador(id_empresa=datos.empresa.id_empresa, tipo_documento="CE", numero_documento=datos.marca[:15],
                      nombres="50%_/", apellidos=datos.marca, fecha_nacimiento=datos.trabajador.fecha_nacimiento,
                      sexo="M", correo=datos.trabajador.correo, activo=0)
    tra.registrar(db, otro)
    assert tra.buscar_por_id(db, otro.id_trabajador) is otro
    assert tra.buscar_por_documento(db, "CE", otro.numero_documento) is otro
    assert tra.buscar_por_documento(db, "DNI", otro.numero_documento) is None
    datos.trabajador.nombres = "50XY/"
    tra.actualizar(db, datos.trabajador)
    filtros = dict(id_empresa=datos.empresa.id_empresa)
    assert tra.contar(db, **filtros) == 2
    assert tra.contar(db, **filtros, activo=False) == 1
    assert tra.contar(db, **filtros, activo=True) == 1
    assert tra.contar(db, **filtros, correo_verificado=False) == 2
    assert tra.contar(db, **filtros, correo_verificado=True) == 0
    assert tra.listar(db, **filtros, busqueda="50%_/") == [otro]
    assert len(tra.listar(db, **filtros, offset=1, limit=1)) == 1
    otro.correo_verificado = 1
    otro.fecha_verificacion_correo = datos.fecha
    tra.actualizar(db, otro)
    assert tra.listar(db, **filtros, correo_verificado=True) == [otro]


def test_auditoria_historial_conteo_y_limites(db, datos):
    cabecera = evaluacion(db, datos)
    primero = auditoria(db, datos, cabecera)
    ultimo = auditoria(db, datos, cabecera)
    filtros = dict(id_usuario=datos.usuario.id_usuario, accion="REGISTRAR", entidad="evaluacion",
                   id_entidad=cabecera.id_evaluacion, desde=datos.fecha, hasta=datos.fecha + timedelta(seconds=1))
    assert aud.buscar_por_id(db, primero.id_auditoria) is primero
    assert aud.listar(db, **filtros) == [ultimo, primero]
    assert aud.contar(db, **filtros) == 2
    assert aud.listar(db, **filtros, offset=1, limit=1) == [primero]
    assert aud.contar(db, id_usuario=datos.usuario.id_usuario, hasta=datos.fecha) == 0


def test_verificaciones_ultima_pendientes_actualizacion_y_bloqueo(db, datos):
    primera = verificacion(db, datos)
    ultima = verificacion(db, datos)
    trabajador = datos.trabajador.id_trabajador
    assert ver.buscar_por_id(db, primera.id_verificacion, bloquear=True) is primera
    assert ver.obtener_ultima(db, trabajador, correo_destino=ultima.correo_destino) is ultima
    assert ver.listar_pendientes(db, trabajador) == [ultima, primera]
    assert ver.listar_pendientes(db, trabajador, offset=1, limit=1) == [primera]
    assert ver.contar_en_periodo(db, trabajador, datos.fecha, datos.fecha + timedelta(seconds=1), correo_destino=ultima.correo_destino) == 2
    assert ver.contar_en_periodo(db, trabajador, datos.fecha - timedelta(seconds=1), datos.fecha) == 0
    ver.actualizar(db, ultima, estado="VERIFICADO", intentos=1, fecha_verificacion=datos.fecha)
    db.expire(ultima)
    assert ultima.intentos == 1 and ultima.estado == "VERIFICADO"
    assert ver.listar_pendientes(db, trabajador) == [primera]


def test_autorizaciones_conservan_decision_negativa_y_desempate(db, datos):
    primera = autorizacion(db, datos)
    negativa = autorizacion(db, datos, "NO_AUTORIZADO")
    posterior = autorizacion(db, datos, fecha=datos.fecha + timedelta(days=1))
    trabajador = datos.trabajador.id_trabajador
    assert aut.buscar_por_id(db, negativa.id_autorizacion) is negativa
    assert aut.obtener_ultima(db, trabajador) is posterior
    assert aut.obtener_ultima(db, trabajador, hasta=datos.fecha) is negativa
    assert aut.listar_historial(db, trabajador) == [posterior, negativa, primera]
    assert aut.listar_historial(db, trabajador, offset=1, limit=1) == [negativa]


def test_evaluaciones_historial_y_mediciones_independientes(db, datos):
    primera = evaluacion(db, datos)
    detalle_imc(db, datos, primera)
    segunda = evaluacion(db, datos, fecha=datos.fecha + timedelta(days=1))
    detalle_imc(db, datos, segunda)
    filtros = dict(id_trabajador=datos.trabajador.id_trabajador, id_empresa=datos.empresa.id_empresa,
                   id_tipo_evaluacion=datos.catalogos.imc, desde=datos.fecha, hasta=datos.fecha + timedelta(days=2))
    assert eva.buscar_por_id(db, primera.id_evaluacion) is primera
    assert eva.listar(db, **filtros) == [segunda, primera]
    assert eva.contar(db, **filtros) == 2
    assert eva.listar(db, **filtros, offset=1, limit=1) == [primera]
    assert eva.contar(db, id_trabajador=datos.trabajador.id_trabajador, hasta=datos.fecha) == 0
    eva.actualizar(db, segunda, fecha_evaluacion=segunda.fecha_evaluacion, observaciones="Corrección sintética")
    assert primera.observaciones is None and segunda.observaciones == "Corrección sintética"


def test_regresion_imc_fk_relacion_dto_y_relectura(db, datos):
    cabecera = evaluacion(db, datos)
    detalle = detalle_imc(db, datos, cabecera)
    cargado = imc.buscar_por_evaluacion(db, cabecera.id_evaluacion)
    anterior = cargado.clasificacion
    nueva = db.get(ClasificacionIMC, datos.catalogos.clases[1])
    imc.actualizar(db, cargado, peso_kg=Decimal("71.00"), talla_m=Decimal("1.75"),
                   imc=Decimal("23.18"), clasificacion=nueva)
    db.flush()
    dto = EvaluacionIMCResponse.model_validate(cargado)
    assert dto.id_clasificacion == dto.clasificacion.id_clasificacion == nueva.id_clasificacion
    assert cargado.clasificacion is nueva and anterior is not nueva
    db.expire_all()
    persistido = imc.buscar_por_evaluacion(db, cabecera.id_evaluacion)
    assert persistido.id_clasificacion == nueva.id_clasificacion
    assert persistido.clasificacion.nombre == nueva.nombre
    assert persistido.peso_kg == Decimal("71.00")
    assert detalle.id_evaluacion == cabecera.id_evaluacion


def test_salto_detalle_y_correccion(db, datos):
    decision = autorizacion(db, datos)
    cabecera = evaluacion(db, datos, "SALTO_VERTICAL")
    detalle = detalle_salto(db, datos, cabecera, decision)
    assert salto.buscar_por_evaluacion(db, cabecera.id_evaluacion) is detalle
    salto.actualizar(db, detalle, peso_kg=Decimal("71.00"), alcance_pie_cm=Decimal("200.0"),
                     alcance_salto_cm=Decimal("251.0"), altura_salto_cm=Decimal("51.0"), potencia_pico_w=Decimal("4257.00"))
    db.expire(detalle)
    assert detalle.altura_salto_cm == Decimal("51.0")
    assert detalle.id_autorizacion == decision.id_autorizacion


def test_notificaciones_filtros_actualizacion_y_conteos(db, datos):
    cabecera = evaluacion(db, datos)
    pendiente = notificacion(db, datos, cabecera)
    enviada = notificacion(db, datos, cabecera)
    noti.actualizar(db, enviada, estado="ENVIADO", intentos=1, fecha_envio=datos.fecha, mensaje_error=None)
    assert noti.buscar_por_id(db, enviada.id_notificacion) is enviada
    filtros = dict(id_evaluacion=cabecera.id_evaluacion, tipo="RESULTADO")
    assert noti.contar(db, **filtros) == 2
    assert noti.contar(db, **filtros, estado="PENDIENTE") == 1
    assert noti.listar(db, **filtros, estado="PENDIENTE") == [pendiente]
    assert noti.listar(db, **filtros, offset=1, limit=1) == [enviada]
    db.expire(enviada)
    assert enviada.estado == "ENVIADO" and enviada.intentos == 1 and enviada.fecha_envio == datos.fecha
