import pytest
from sqlalchemy import and_
from sqlalchemy.exc import OperationalError

from app.models.empresa import Empresa
from app.models.enums import EstadoVerificacionCorreo
from app.models.trabajador import Trabajador
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import empresa_repository, trabajador_repository, verificacion_correo_repository


@pytest.mark.parametrize("repo,modelo", [(empresa_repository, Empresa), (trabajador_repository, Trabajador)])
def test_busqueda_bloqueante_actualiza_identidad(db, repo, modelo):
    entidad = modelo()
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7, bloquear=True) is entidad
    db.get.assert_called_once_with(modelo, 7, with_for_update=True, populate_existing=True)
    db.flush.assert_not_called()


def test_cancelacion_acotada_sin_cargar_historial(db):
    db.scalars.return_value.all.return_value = [1, 2, 3]
    db.execute.return_value.rowcount = 3
    assert verificacion_correo_repository.cancelar_pendientes(db, 7, "anterior@example.com") == 3
    consulta = db.scalars.call_args.args[0]
    assert consulta.whereclause.compare(and_(
        VerificacionCorreo.id_trabajador == 7,
        VerificacionCorreo.correo_destino == "anterior@example.com",
        VerificacionCorreo.estado == EstadoVerificacionCorreo.PENDIENTE,
    ))
    actualizacion = db.execute.call_args.args[0]
    assert list(actualizacion._values.values())[0].value == EstadoVerificacionCorreo.CANCELADO
    assert actualizacion.get_execution_options()["synchronize_session"] == "evaluate"
    assert str(consulta).endswith("FOR UPDATE")
    assert actualizacion.whereclause.compare(VerificacionCorreo.id_verificacion.in_([1, 2, 3]))
    db.flush.assert_not_called()


def test_cancelacion_propaga_error_sin_controlar_transaccion(db):
    fallo = OperationalError("ficticio", {}, Exception("ficticio"))
    db.scalars.return_value.all.return_value = [1]
    db.execute.side_effect = fallo
    with pytest.raises(OperationalError) as error:
        verificacion_correo_repository.cancelar_pendientes(db, 7, "anterior@example.com")
    assert error.value is fallo
