"""Protecciones de la carga inicial con sesión simulada, sin MySQL."""
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from app.models import ClasificacionIMC, Rol, Usuario
from app.models.enums import RolNombre
from scripts import seed as s


@pytest.fixture
def entorno(monkeypatch):
    config = SimpleNamespace(APP_ENV='development', DB_NAME=s.DATABASE, MAIL_ENABLED=False)
    monkeypatch.setattr(s, 'get_settings', lambda: config)
    password = Mock(return_value='entrada-sintetica')
    hashear = Mock(return_value='hash-ficticio')
    monkeypatch.setattr(s, 'getpass', password)
    monkeypatch.setattr(s, 'hash_password', hashear)
    db = MagicMock()
    db.scalar.side_effect = [s.DATABASE] + [None] * 11
    db.scalars.return_value.all.side_effect = [[], []]
    return SimpleNamespace(db=db, config=config, password=password, hashear=hashear)


def test_alta_minima_sin_ids_fijos_ni_password_persistido_en_claro(entorno):
    roles, catalogos, administrador = s.seed(entorno.db)
    filas = [c.args[0] for c in entorno.db.add.call_args_list]
    assert len(filas) == 12 and len(roles) == 3 and len(catalogos) == 8
    usuario = next(f for f in filas if isinstance(f, Usuario))
    assert usuario.rol.nombre == RolNombre.ADMINISTRADOR and usuario.rol.id_rol is None
    assert (usuario.nombres, usuario.apellidos, usuario.nombre_usuario, usuario.correo, usuario.activo) == (
        'Administrador', 'NutriSalud', 'admin', 'admin@nutrisalud.pe', True)
    assert usuario.password_hash == 'hash-ficticio' and administrador == 'creado'
    entorno.hashear.assert_called_once_with('entrada-sintetica')
    assert entorno.password.call_count == 2


def test_repeticion_conserva_usuario_catalogos_y_password(entorno):
    roles = [Rol(id_rol=51+i, nombre=n) for i, n in enumerate(RolNombre)]
    catalogo = [ClasificacionIMC(id_clasificacion=71+i, nombre=n, imc_minimo=a, imc_maximo=b, orden=o)
                for i, (n, a, b, o) in enumerate(s.CLASIFICACIONES)]
    usuario = Usuario(id_usuario=99, id_rol=roles[0].id_rol, nombre_usuario='admin',
                      correo='admin@nutrisalud.pe', activo=True, password_hash='hash-previo')
    entorno.db.scalar.side_effect = [s.DATABASE, *roles, object(), object(), *catalogo] * 2
    entorno.db.scalars.return_value.all.side_effect = [catalogo, [usuario]] * 2
    for _ in range(2):
        nuevos_roles, nuevos_catalogos, estado = s.seed(entorno.db)
        assert nuevos_roles == nuevos_catalogos == [] and estado.startswith('existente conservado')
    entorno.db.add.assert_not_called()
    entorno.password.assert_not_called()
    entorno.hashear.assert_not_called()
    assert usuario.password_hash == 'hash-previo'


@pytest.mark.parametrize('campo,valor', [('DB_NAME', 'otra_base'), ('APP_ENV', 'production'), ('MAIL_ENABLED', True)])
def test_configuracion_incompatible_no_consulta_ni_inserta(entorno, campo, valor):
    setattr(entorno.config, campo, valor)
    with pytest.raises(s.SeedError):
        s.seed(entorno.db)
    entorno.db.scalar.assert_not_called()
    entorno.db.add.assert_not_called()


def test_database_real_incorrecta_no_inserta(entorno):
    entorno.db.scalar.side_effect = ['otra_base']
    with pytest.raises(s.SeedError):
        s.seed(entorno.db)
    entorno.db.add.assert_not_called()
    entorno.password.assert_not_called()


@pytest.mark.parametrize('conflicto', ['rango', 'solapamiento', 'usuario', 'password'])
def test_conflictos_abortan_sin_hashear_ni_modificar_filas_existentes(entorno, conflicto):
    from decimal import Decimal
    if conflicto == 'rango':
        fila = ClasificacionIMC(nombre='Bajo peso', imc_minimo=0, imc_maximo=19, orden=1)
        entorno.db.scalar.side_effect = [s.DATABASE] + [None] * 5 + [fila]
        entorno.db.scalars.return_value.all.side_effect = [[fila]]
    elif conflicto == 'solapamiento':
        fila = ClasificacionIMC(nombre='Otra categoría', imc_minimo=Decimal('10'), imc_maximo=Decimal('20'), orden=8)
        entorno.db.scalars.return_value.all.side_effect = [[fila]]
    elif conflicto == 'usuario':
        fila = Usuario(nombre_usuario='otro', correo='admin@nutrisalud.pe')
        entorno.db.scalars.return_value.all.side_effect = [[], [fila]]
    else:
        entorno.password.side_effect = ['entrada-sintetica', 'otra-entrada']
    with pytest.raises(s.SeedError):
        s.seed(entorno.db)
    entorno.hashear.assert_not_called()
    entorno.db.commit.assert_not_called()
    if conflicto == 'rango':
        assert fila.imc_maximo == 19
    if conflicto == 'usuario':
        assert fila.nombre_usuario == 'otro'


@pytest.mark.parametrize('paso', ['ok', 'seed', 'commit'])
def test_main_confirma_o_revierte_y_cierra_sin_exponer_error(entorno, monkeypatch, capsys, paso):
    db = entorno.db
    db.__enter__.return_value = db
    monkeypatch.setattr(s, 'get_engine', Mock())
    monkeypatch.setattr(s, 'SessionLocal', Mock(return_value=db))
    dispose = Mock()
    monkeypatch.setattr(s, 'dispose_engine', dispose)
    ejecutar = Mock(return_value=([], [], 'creado'))
    monkeypatch.setattr(s, 'seed', ejecutar)
    if paso == 'seed':
        ejecutar.side_effect = RuntimeError('detalle que no debe mostrarse')
    if paso == 'commit':
        db.commit.side_effect = RuntimeError('detalle que no debe mostrarse')
    assert s.main() == (0 if paso == 'ok' else 1)
    assert db.commit.call_count == (0 if paso == 'seed' else 1)
    assert db.rollback.call_count == (0 if paso == 'ok' else 1)
    db.__exit__.assert_called_once()
    dispose.assert_called_once()
    salida = capsys.readouterr()
    assert 'detalle que no debe mostrarse' not in salida.out + salida.err
