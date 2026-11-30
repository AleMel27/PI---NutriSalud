import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import DetachedInstanceError

from app.models.empresa import Empresa
from app.models.evaluacion import Evaluacion
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import (
    empresa_repository as emp, evaluacion_repository as eva, trabajador_repository as tra,
    usuario_repository as usu, evaluacion_imc_repository as imc,
    evaluacion_salto_vertical_repository as salto,
)
from app.schemas.empresa import EmpresaResponse
from app.schemas.evaluacion import EvaluacionResponse
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalResponse
from app.schemas.trabajador import TrabajadorResponse
from app.schemas.usuario import UsuarioResponse
from tests.integration.datos import autorizacion, detalle_imc, detalle_salto, evaluacion


@pytest.mark.parametrize("cantidad", [1, 10, 50])
@pytest.mark.parametrize("entidad", ["usuario", "empresa", "trabajador", "evaluacion"])
def test_listado_conteo_y_dto_sin_n_mas_uno(db, datos, motor_pruebas, consultas, cantidad, entidad):
    id_empresa = datos.empresa.id_empresa
    id_trabajador = datos.trabajador.id_trabajador
    for i in range(cantidad - (entidad != "evaluacion")):
        if entidad == "usuario":
            db.add(Usuario(id_rol=datos.catalogos.rol, nombres="Prueba", apellidos="Sintética",
                           nombre_usuario=f"{datos.marca}-{i}", correo=f"{datos.marca}-{i}@example.com", password_hash="hash-ficticio"))
        elif entidad == "empresa":
            db.add(Empresa(ruc=str((int(datos.empresa.ruc) + i + 1) % 10**11).zfill(11), razon_social=f"{datos.marca} {i}"))
        elif entidad == "trabajador":
            db.add(Trabajador(id_empresa=id_empresa, tipo_documento="CE", numero_documento=f"Q{i}{datos.marca[:10]}",
                              nombres="Prueba", apellidos="Sintética", fecha_nacimiento=datos.trabajador.fecha_nacimiento,
                              sexo="F", correo=f"{datos.marca}@example.com"))
        else:
            db.add(Evaluacion(id_trabajador=id_trabajador, id_tipo_evaluacion=datos.catalogos.imc,
                              id_usuario_registro=datos.usuario.id_usuario, fecha_evaluacion=datos.fecha))
    db.flush()
    db.commit()
    repositorios = {"usuario": usu, "empresa": emp, "trabajador": tra, "evaluacion": eva}
    contratos = {"usuario": UsuarioResponse, "empresa": EmpresaResponse, "trabajador": TrabajadorResponse, "evaluacion": EvaluacionResponse}
    filtros = {"usuario": {"id_rol": datos.catalogos.rol}, "empresa": {"busqueda": datos.marca},
               "trabajador": {"id_empresa": id_empresa}, "evaluacion": {"id_trabajador": id_trabajador}}[entidad]
    consultas.clear()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        registros = repositorios[entidad].listar(nueva, **filtros, limit=cantidad)
        total = repositorios[entidad].contar(nueva, **filtros)
        assert len(registros) == cantidad and total >= cantidad
        assert len(consultas) == 2
        if entidad == "usuario":
            assert "password_hash" not in consultas[0].lower()
            assert all("password_hash" in inspect(usuario).unloaded for usuario in registros)
        dtos = [contratos[entidad].model_validate(registro) for registro in registros]
        assert len(consultas) == 2
    for dto in dtos:
        dto.model_dump_json()
    assert len(consultas) == 2
    print(f"\n{entidad}: página={cantidad}, SELECT=2 (listado+conteo), serialización adicional=0")


def test_autenticacion_recupera_hash_en_sesiones_nuevas(db, datos, motor_pruebas, consultas):
    username, correo = datos.usuario.nombre_usuario, datos.usuario.correo
    db.commit()
    for buscar, identificador in [(usu.buscar_por_nombre_usuario, username), (usu.buscar_por_correo, correo)]:
        consultas.clear()
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
            usuario = buscar(nueva, identificador)
            assert "password_hash" not in inspect(usuario).unloaded
            assert usuario.password_hash == "hash-ficticio-no-autenticable"
            assert len(consultas) == 1 and "password_hash" in consultas[0].lower()


def test_detalles_precargados_no_consultan_al_materializar(db, datos, motor_pruebas, consultas):
    cabecera_imc = evaluacion(db, datos)
    detalle_imc(db, datos, cabecera_imc)
    cabecera_salto = evaluacion(db, datos, "SALTO_VERTICAL")
    detalle_salto(db, datos, cabecera_salto, autorizacion(db, datos))
    id_imc, id_salto = cabecera_imc.id_evaluacion, cabecera_salto.id_evaluacion
    db.commit()
    for buscar, identificador, contrato in [
        (imc.buscar_por_evaluacion, id_imc, EvaluacionIMCResponse),
        (salto.buscar_por_evaluacion, id_salto, EvaluacionSaltoVerticalResponse),
    ]:
        consultas.clear()
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
            detalle = buscar(nueva, identificador)
            assert len(consultas) == 1
            dto = contrato.model_validate(detalle)
            assert len(consultas) == 1
        dto.model_dump_json()
        assert len(consultas) == 1
    print("\nDetalle IMC/salto: SELECT=1 cada uno, materialización y serialización adicionales=0")


def test_expire_on_commit_y_dto_materializado(db, datos, motor_pruebas, consultas):
    identificador = datos.usuario.id_usuario
    db.commit()
    consultas.clear()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        usuario = usu.buscar_por_id(nueva, identificador)
        assert len(consultas) == 1
        nueva.commit()
        assert inspect(usuario).expired
        dto = UsuarioResponse.model_validate(usuario)
        assert len(consultas) == 2
        nueva.expire(usuario)
    with pytest.raises(DetachedInstanceError):
        _ = usuario.nombres
    dto.model_dump_json()
    assert len(consultas) == 2
