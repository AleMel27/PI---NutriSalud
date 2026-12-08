"""Composición de DTO estadísticos con consultas simuladas."""
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from sqlalchemy import Select

from app.core.exceptions import AppError
from app.models.enums import RolNombre
from app.schemas.dashboard import DashboardFiltros
from app.services import dashboard_service as service


@pytest.fixture
def contexto(monkeypatch):
    actor = SimpleNamespace(rol=SimpleNamespace(nombre=RolNombre.MEDICO_OCUPACIONAL))
    db = MagicMock()
    monkeypatch.setattr(service, 'autorizar_actor', Mock(return_value=actor))
    monkeypatch.setattr(service, '_corte', lambda: datetime(2026, 12, 3, 12))
    filtros = DashboardFiltros(desde=datetime(2026, 11, 1), hasta=datetime(2026, 12, 1))
    return db, actor, filtros


@pytest.mark.parametrize('sin_evidencia', [0, 1])
def test_general_cohorte_madura_y_evidencia(contexto, monkeypatch, sin_evidencia):
    db, actor, filtros = contexto
    repo = service.repo
    monkeypatch.setattr(repo, 'resumen_administrativo', Mock(return_value={
        'empresas_activas': 1, 'empresas_inactivas': 0, 'trabajadores_activos': 2,
        'trabajadores_inactivos': 0, 'correos_verificados': 1, 'correos_no_verificados': 1}))
    monkeypatch.setattr(repo, 'resumen_evaluaciones', Mock(return_value={'evaluaciones': 2, 'trabajadores_unicos': 2}))
    monkeypatch.setattr(repo, 'evaluaciones_por_tipo', Mock(return_value=[
        {'tipo_evaluacion': 'IMC', 'evaluaciones': 2, 'trabajadores_unicos': 2}]))
    monkeypatch.setattr(repo, 'evaluaciones_por_periodo', Mock(return_value=[
        {'periodo': datetime(2026, 11, 1), 'evaluaciones': 2, 'trabajadores_unicos': 2}]))
    cumplimiento = Mock(return_value={'evaluaciones_registradas': 3 + sin_evidencia,
        'evaluaciones_elegibles': 3, 'plazo_vencido': 2, 'plazo_abierto': 1,
        'notificadas_en_plazo': 2, 'notificadas_en_plazo_abierto': 1, 'incumplidas': 1})
    monkeypatch.setattr(repo, 'cumplimiento_notificaciones', cumplimiento)
    resultado = service.general(db, filtros, actor=actor)
    assert resultado.evaluaciones_sin_evidencia == sin_evidencia
    if sin_evidencia:
        assert resultado.notificaciones is None
        assert resultado.notificaciones_cohorte_demostrada.porcentaje_cumplimiento == 50
    else:
        assert resultado.notificaciones.porcentaje_cumplimiento == 50
        assert resultado.notificaciones_cohorte_demostrada is None
    assert isinstance(cumplimiento.call_args.kwargs['elegibles'], Select)
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_imc_estadisticas_y_grupos(contexto, monkeypatch):
    db, actor, filtros = contexto
    repo = service.repo
    conteos = {'evaluaciones': 2, 'trabajadores_unicos': 2}
    valores = [{'id_empresa': 1, 'fecha_evaluacion': datetime(2026, 11, 2),
                'peso_kg': Decimal('75.00'), 'imc': Decimal('24.00')},
               {'id_empresa': 1, 'fecha_evaluacion': datetime(2026, 11, 3),
                'peso_kg': Decimal('80.00'), 'imc': Decimal('26.00')}]
    monkeypatch.setattr(repo, 'resumen_clinico', Mock(return_value=conteos))
    monkeypatch.setattr(repo, 'valores_clinicos', Mock(return_value=valores))
    monkeypatch.setattr(repo, 'evolucion_clinica', Mock(return_value=[dict(**conteos, periodo=datetime(2026, 11, 1))]))
    monkeypatch.setattr(repo, 'comparar_empresas', Mock(return_value=[dict(**conteos, id_empresa=1, razon_social='Empresa ficticia')]))
    monkeypatch.setattr(repo, 'distribucion_imc', Mock(return_value=[
        {'id_clasificacion': 1, 'nombre': 'A', 'cantidad': 1},
        {'id_clasificacion': 2, 'nombre': 'B', 'cantidad': 1}]))
    resultado = service.imc(db, filtros, actor=actor)
    assert resultado.imc.promedio == 25 and resultado.imc.desviacion_estandar == 1
    assert resultado.clasificaciones[0].porcentaje == 50
    assert resultado.evolucion_imc[0].resumen.mediana == 25
    assert resultado.empresas_imc[0].trabajadores_unicos == 2
    db.rollback.assert_called_once()


def test_limite_muestra_no_trunca(contexto, monkeypatch):
    db, actor, filtros = contexto
    monkeypatch.setattr(service.repo, 'resumen_clinico', Mock(return_value={'evaluaciones': 50001}))
    valores = Mock()
    monkeypatch.setattr(service.repo, 'valores_clinicos', valores)
    with pytest.raises(AppError) as error:
        service.imc(db, filtros, actor=actor)
    assert error.value.status_code == 422
    valores.assert_not_called()
    db.rollback.assert_called_once()


def test_seguimiento_series_separadas(contexto, monkeypatch):
    db, actor, filtros = contexto
    db.scalar.return_value = 7
    monkeypatch.setattr(service.repo, 'resumen_evaluaciones', Mock(return_value={'evaluaciones': 2}))
    serie = [{'id_evaluacion': 1, 'fecha_evaluacion': datetime(2026, 11, 2),
              'peso_kg': Decimal('80.00'), 'imc': Decimal('26.00')},
             {'id_evaluacion': 2, 'fecha_evaluacion': datetime(2026, 11, 3),
              'peso_kg': Decimal('76.00'), 'imc': Decimal('24.00')}]
    monkeypatch.setattr(service.repo, 'seguimiento_individual', Mock(side_effect=[serie, []]))
    resultado = service.seguimiento(db, 7, filtros, actor=actor)
    assert resultado.peso_imc.absoluta == -4 and resultado.peso_imc.porcentual == -5
    assert resultado.peso_salto.absoluta is None and resultado.serie_salto == []
    db.rollback.assert_called_once()
