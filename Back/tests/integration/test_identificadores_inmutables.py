import pytest
from app.core.exceptions import AppError
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.schemas.empresa import EmpresaUpdate
from app.schemas.trabajador import TrabajadorUpdate
from app.services import empresa_service, trabajador_service
from tests.integration.et_datos import actores_et, roles_rbac


def test_identificadores_inmutables(db, datos, actores_et):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    e, t = datos.empresa, datos.trabajador
    eid, tid = e.id_empresa, t.id_trabajador
    ruc, tipo, numero = e.ruc, t.tipo_documento, t.numero_documento
    db.commit()
    otro_ruc = "20999999999" if ruc != "20999999999" else "20888888888"
    otro_numero = "99887766" if numero != "99887766" else "88776655"
    for fn, ident, cambios, codigo in [
        (empresa_service.actualizar, eid, EmpresaUpdate(ruc=otro_ruc), "RUC_INMUTABLE"),
        (trabajador_service.actualizar, tid, TrabajadorUpdate(numero_documento=otro_numero), "DOCUMENTO_INMUTABLE"),
    ]:
        with pytest.raises(AppError) as error:
            fn(db, ident, cambios, actor=actor)
        assert (error.value.status_code, error.value.code) == (409, codigo)
    assert empresa_service.actualizar(db, eid, EmpresaUpdate(ruc=ruc), actor=actor).ruc == ruc
    salida = trabajador_service.actualizar(db, tid, TrabajadorUpdate(tipo_documento=tipo, numero_documento=numero), actor=actor)
    assert (salida.tipo_documento, salida.numero_documento) == (tipo, numero)
