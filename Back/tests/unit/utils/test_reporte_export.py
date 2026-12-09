import io
import json

import pytest
from openpyxl import load_workbook
from app.utils.reporte_export import exportar, LimiteReporte


@pytest.mark.parametrize('tipo', ['general', 'imc', 'salto-vertical', 'seguimiento'])
def test_pdf_valido(tipo):
    data = json.dumps({'evaluaciones': 2, 'por_periodo': [{'desde': '2026-12-08T12:00:00', 'evaluaciones': 2}]})
    archivo = exportar(tipo, 'pdf', data)
    assert archivo.startswith(b'%PDF-') and b'%%EOF' in archivo[-100:]


def test_excel_numerico_nulos_y_formula_literal():
    data = json.dumps({'serie_imc': [{'peso_kg': '75.00', 'imc': '24.49', 'id_evaluacion': 1}],
                       'empresas_imc': [{'razon_social': '=1+1', 'resumen': {'promedio': None}}]})
    wb = load_workbook(io.BytesIO(exportar('imc', 'xlsx', data)))
    cells = [c for ws in wb for row in ws for c in row]
    assert any(c.value == 75 and c.data_type == 'n' for c in cells)
    assert any(c.value == 24.49 and c.data_type == 'n' for c in cells)
    assert any(c.value == '=1+1' and c.data_type == 's' for c in cells)
    assert not any(c.data_type == 'f' for c in cells)
    assert wb.worksheets[-1]['B2'].value is None


def test_pdf_exceso_no_trunca():
    with pytest.raises(LimiteReporte):
        exportar('general', 'pdf', json.dumps({'por_periodo': [{'evaluaciones': 1}] * 1501}))


def test_sin_datos():
    wb = load_workbook(io.BytesIO(exportar('general', 'xlsx', '{"por_tipo": []}')))
    assert wb.worksheets[-1]['A2'].value == 'Sin registros'
