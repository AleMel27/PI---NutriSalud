from datetime import datetime
from inspect import signature

import pytest
from pydantic import ValidationError

from app.models.enums import EstadoNotificacion, TipoNotificacion
from app.repositories import (
    auditoria_repository, empresa_repository, evaluacion_repository,
    notificacion_correo_repository, trabajador_repository, usuario_repository,
)
from app.schemas.filtros import (
    AuditoriaFiltros, EmpresaFiltros, EvaluacionFiltros, NotificacionFiltros,
    TrabajadorFiltros, UsuarioFiltros,
)

CONTRATOS = [
    (UsuarioFiltros, usuario_repository), (EmpresaFiltros, empresa_repository),
    (TrabajadorFiltros, trabajador_repository), (EvaluacionFiltros, evaluacion_repository),
    (AuditoriaFiltros, auditoria_repository), (NotificacionFiltros, notificacion_correo_repository),
]


@pytest.mark.parametrize("contrato,repository", CONTRATOS)
def test_campos_coinciden_con_listar_y_contar(contrato, repository):
    campos = set(contrato.model_fields)
    internos = {"id_usuario_registro", "incluir_observaciones"} if repository is evaluacion_repository else set()
    assert not campos & internos
    assert campos == set(signature(repository.listar).parameters) - {"db", "offset", "limit"} - internos
    assert campos == set(signature(repository.contar).parameters) - {"db"} - internos
    assert contrato().model_dump(exclude_none=True) == {}
    assert all(valor is None for valor in contrato().model_dump().values())
    with pytest.raises(ValidationError):
        contrato(filtro_desconocido="dato")


@pytest.mark.parametrize("contrato,campo,maximo", [
    (UsuarioFiltros, "id_rol", 255),
    (TrabajadorFiltros, "id_empresa", 4294967295),
    (EvaluacionFiltros, "id_empresa", 4294967295),
    (EvaluacionFiltros, "id_trabajador", 4294967295),
    (EvaluacionFiltros, "id_tipo_evaluacion", 255),
    (AuditoriaFiltros, "id_usuario", 4294967295),
    (AuditoriaFiltros, "id_entidad", 18446744073709551615),
    (NotificacionFiltros, "id_evaluacion", 18446744073709551615),
])
def test_ids_http_y_limites(contrato, campo, maximo):
    assert getattr(contrato(**{campo: "1"}), campo) == 1
    assert getattr(contrato(**{campo: str(maximo)}), campo) == maximo
    for valor in [0, -1, maximo + 1, True, False, 1.5, "1.5"]:
        with pytest.raises(ValidationError):
            contrato(**{campo: valor})


@pytest.mark.parametrize("valor,esperado", [(True, True), (False, False), ("true", True), ("false", False), ("1", True), ("0", False), (None, None)])
def test_booleanos_http(valor, esperado):
    filtro = TrabajadorFiltros(activo=valor, correo_verificado=valor)
    assert filtro.activo is esperado
    assert filtro.correo_verificado is esperado


@pytest.mark.parametrize("contrato,campo", [
    (UsuarioFiltros, "activo"), (EmpresaFiltros, "activo"),
    (TrabajadorFiltros, "activo"), (TrabajadorFiltros, "correo_verificado"),
])
def test_booleanos_invalidos(contrato, campo):
    with pytest.raises(ValidationError):
        contrato(**{campo: "quizas"})


@pytest.mark.parametrize("contrato", [EmpresaFiltros, TrabajadorFiltros])
def test_busquedas_parciales_y_comodines_literales(contrato):
    for termino in ["123", "Ana", "50%_local/", "Compañía"]:
        assert contrato(busqueda=termino).busqueda == termino
    assert contrato(busqueda="  Ana  ").busqueda == "Ana"
    with pytest.raises(ValidationError):
        contrato(busqueda=" \t ")
    with pytest.raises(ValidationError):
        contrato(busqueda="a" * 151)


@pytest.mark.parametrize("campo,maximo", [("accion", 30), ("entidad", 50)])
def test_textos_auditoria(campo, maximo):
    assert getattr(AuditoriaFiltros(**{campo: "  REGISTRAR  "}), campo) == "REGISTRAR"
    for valor in [" ", "a" * (maximo + 1)]:
        with pytest.raises(ValidationError):
            AuditoriaFiltros(**{campo: valor})


@pytest.mark.parametrize("contrato", [EvaluacionFiltros, AuditoriaFiltros])
def test_periodo_peru_semiabierto(contrato):
    filtro = contrato(desde="2026-11-01T00:00:00", hasta="2026-12-01T00:00:00")
    assert filtro.desde == datetime(2026, 11, 1)
    assert filtro.hasta == datetime(2026, 12, 1)
    assert filtro.desde.tzinfo is None
    assert contrato(desde="2026-11-01T00:00:00").hasta is None
    assert contrato(hasta="2026-12-01T00:00:00").desde is None


@pytest.mark.parametrize("contrato", [EvaluacionFiltros, AuditoriaFiltros])
@pytest.mark.parametrize("datos", [
    {"desde": "fecha-invalida"}, {"hasta": "2026-11-31"},
    {"desde": "2026-11-01T00:00:00-05:00"},
    {"desde": "2026-11-01T00:00:00Z"},
    {"desde": "0999-01-01T00:00:00"},
    {"desde": "2026-11-01T00:00:00.123"},
    {"desde": "2026-12-01", "hasta": "2026-11-01"},
])
def test_fechas_invalidas_e_intervalos_invertidos(contrato, datos):
    with pytest.raises(ValidationError):
        contrato(**datos)


@pytest.mark.parametrize("contrato", [EvaluacionFiltros, AuditoriaFiltros])
def test_periodo_vacio_conserva_semantica_repository(contrato):
    filtro = contrato(desde="2026-11-01", hasta="2026-11-01")
    assert filtro.desde == filtro.hasta


def test_combinaciones_y_enums():
    assert UsuarioFiltros(id_rol="2", activo="false").model_dump() == {"id_rol": 2, "activo": False}
    assert EmpresaFiltros(busqueda="123", activo=False).activo is False
    assert TrabajadorFiltros(id_empresa="3", busqueda="123", activo=True, correo_verificado=False).id_empresa == 3
    assert EvaluacionFiltros(id_trabajador="1", id_empresa="2", id_tipo_evaluacion="1").id_empresa == 2
    assert AuditoriaFiltros(id_usuario="1", accion="REGISTRAR", entidad="usuario", id_entidad="3").id_entidad == 3
    for estado in EstadoNotificacion:
        for tipo in TipoNotificacion:
            filtro = NotificacionFiltros(id_evaluacion="2", estado=estado.value, tipo=tipo.value)
            assert filtro.estado is estado
            assert filtro.tipo is tipo


@pytest.mark.parametrize("campo", ["estado", "tipo"])
def test_enums_invalidos(campo):
    with pytest.raises(ValidationError):
        NotificacionFiltros(**{campo: "DESCONOCIDO"})


def test_no_se_agregan_filtros_inexistentes():
    with pytest.raises(ValidationError):
        UsuarioFiltros(busqueda="Ana")


def test_query_parameters_con_fastapi():
    from typing import Annotated
    from fastapi import FastAPI, Query
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.get("/")
    def consultar(filtros: Annotated[TrabajadorFiltros, Query()]):
        return filtros

    with TestClient(app) as client:
        respuesta = client.get("/", params=dict(id_empresa="2", busqueda="123", activo="false", correo_verificado="true"))
        assert respuesta.status_code == 200
        assert respuesta.json() == dict(id_empresa=2, busqueda="123", activo=False, correo_verificado=True)
        assert client.get("/?activo=quizas").status_code == 422
        assert client.get("/?id_empresa=true").status_code == 422
