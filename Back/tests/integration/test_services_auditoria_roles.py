import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auditoria import Auditoria
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.filtros import AuditoriaFiltros
from app.schemas.paginacion import PaginacionParams
from app.services import auditoria_service, rol_service


def test_roles_reales_como_dto_sin_escrituras(db, catalogos):
    roles = rol_service.listar(db)
    assert any(rol.id_rol == catalogos.rol for rol in roles)
    assert rol_service.buscar_por_id(db, catalogos.rol).nombre == "MEDICO_OCUPACIONAL"


@pytest.mark.parametrize("cantidad", [1, 10, 50])
def test_auditoria_participa_sin_commit_y_pagina_con_dos_select(db, datos, motor_pruebas, consultas, cantidad):
    usuario_id = datos.usuario.id_usuario
    db.commit()
    for _ in range(cantidad):
        auditoria_service.registrar(db, AuditoriaCreateInterna(
            id_usuario=usuario_id, accion="PRUEBA_SERVICE", entidad="usuario", id_entidad=usuario_id, detalle={"campos": ["nombres"]},
        ))
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as observador:
        assert observador.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.id_usuario == usuario_id, Auditoria.accion == "PRUEBA_SERVICE",
        )) == 0
    db.commit()
    consultas.clear()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        salida = auditoria_service.listar(nueva, AuditoriaFiltros(id_usuario=usuario_id, accion="PRUEBA_SERVICE"), PaginacionParams(size=cantidad))
        assert salida.total == cantidad and len(salida.items) == cantidad and len(consultas) == 2
        identificador = salida.items[0].id_auditoria
    assert "password" not in salida.model_dump_json()
    assert len(consultas) == 2
    assert auditoria_service.buscar_por_id(db, identificador).id_auditoria == identificador
