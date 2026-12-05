from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import RolNombre
from app.models.rol import Rol
from app.models.usuario import Usuario
from app.repositories import rol_repository
from app.utils.autorizacion import autorizar_actor
from tests.integration.et_datos import actores_et, roles_rbac


@pytest.mark.parametrize("destino,permitido", [(RolNombre.EVALUADOR, True), (RolNombre.MEDICO_OCUPACIONAL, False)])
def test_autorizacion_lectura_actual_con_snapshot_previo(db, actores_et, motor_pruebas, consultas, destino, permitido):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    assert actor.rol.nombre == RolNombre.ADMINISTRADOR
    # Lectura consistente e identity map anteriores al cambio de rol.
    roles = db.scalars(select(Rol)).all()
    destino_id = next(r.id_rol for r in roles if r.nombre == destino)
    with Session(motor_pruebas) as otra:
        otra.get(Usuario, actor.id_usuario).id_rol = destino_id
        otra.commit()
    consultas.clear()
    if permitido:
        assert autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR) is actor
        assert actor.rol.nombre == destino and actor.id_rol == destino_id
    else:
        with pytest.raises(AppError) as error:
            autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR)
        assert error.value.code == "ACCESO_DENEGADO"
    assert len(consultas) == 1
    assert "FOR UPDATE OF usuario" in consultas[0] and "password_hash" not in consultas[0]
    db.rollback()


def test_autorizacion_no_adquiere_coordinador_administrativo(db, actores_et, motor_pruebas):
    identifier = actores_et[RolNombre.ADMINISTRADOR]
    with Session(motor_pruebas) as titular:
        rol_repository.buscar_por_nombre(titular, RolNombre.ADMINISTRADOR, bloquear=True)
        def autorizar():
            with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as otra:
                actor = otra.get(Usuario, identifier)
                assert autorizar_actor(otra, actor, RolNombre.ADMINISTRADOR).id_usuario == identifier
                otra.rollback()
        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            ejecutor.submit(autorizar).result(timeout=5)
        titular.rollback()
