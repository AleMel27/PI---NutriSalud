"""Exportaciones en memoria de contratos autorizados de NutriSalud."""
import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle

VERDE = '#146B58'
TITULOS = {'general': 'Resumen general', 'imc': 'Evaluaciones de IMC',
           'salto-vertical': 'Evaluaciones de salto vertical', 'seguimiento': 'Seguimiento individual'}
ETIQUETAS = {
    'actuales': 'Estado actual', 'filtros_historicos': 'Período histórico', 'filtros': 'Filtros aplicados',
    'por_tipo': 'Evaluaciones por tipo', 'por_periodo': 'Evaluaciones por período',
    'notificaciones': 'Cumplimiento SMTP', 'notificaciones_cohorte_demostrada': 'SMTP: cohorte demostrada',
    'evaluaciones_sin_evidencia': 'Evaluaciones sin evidencia', 'trabajadores_unicos': 'Trabajadores únicos',
    'no_verificados': 'Sin verificar', 'fecha_corte': 'Fecha de corte (Perú)', 'desde': 'Desde (Perú)',
    'hasta': 'Hasta exclusivo (Perú)', 'razon_social': 'Razón social', 'tipo_evaluacion': 'Tipo de evaluación',
    'peso_kg': 'Peso (kg)', 'imc': 'IMC (kg/m²)', 'altura_salto_cm': 'Altura (cm)',
    'potencia_pico_w': 'Potencia estimada (W)', 'desviacion_estandar': 'Desviación estándar',
    'percentil_25': 'P25', 'percentil_50': 'P50', 'percentil_75': 'P75', 'minimo': 'Mínimo', 'maximo': 'Máximo',
    'clasificaciones': 'Distribución IMC', 'evolucion_peso': 'Evolución del peso', 'evolucion_imc': 'Evolución del IMC',
    'evolucion_altura': 'Evolución de altura', 'evolucion_potencia': 'Evolución de potencia',
    'empresas_peso': 'Peso por empresa', 'empresas_imc': 'IMC por empresa', 'empresas_altura': 'Altura por empresa',
    'empresas_potencia': 'Potencia por empresa', 'serie_imc': 'Mediciones IMC', 'serie_salto': 'Mediciones de salto',
    'fecha_evaluacion': 'Fecha de evaluación (Perú)', 'id_trabajador': 'ID trabajador', 'id_empresa': 'ID empresa',
    'id_evaluacion': 'ID evaluación', 'porcentaje_cumplimiento': 'Cumplimiento (%)', 'meta_porcentaje': 'Meta (%)',
    'porcentaje': 'Porcentaje (%)', 'porcentual': 'Variación (%)', 'absoluta': 'Variación absoluta',
}
NUMERICOS = {'peso_kg', 'imc', 'altura_salto_cm', 'potencia_pico_w', 'promedio', 'mediana', 'minimo', 'maximo',
             'desviacion_estandar', 'percentil_25', 'percentil_50', 'percentil_75', 'porcentaje', 'porcentual', 'absoluta'}

class LimiteReporte(ValueError):
    pass


def etiqueta(key):
    return ETIQUETAS.get(key, key.replace('_', ' ').capitalize())


def valor(key, value):
    # Las mediciones Decimal pueden venir serializadas como texto. No convertir identificadores ni nombres.
    if key in NUMERICOS and isinstance(value, str):
        from decimal import Decimal, InvalidOperation
        try:
            n = Decimal(value)
            if n.is_finite():
                return float(n)
        except (InvalidOperation, OverflowError):
            pass
    return value


def plano(obj, prefix=''):
    result = {}
    for key, value in obj.items():
        name = f'{prefix} / {etiqueta(key)}' if prefix else etiqueta(key)
        if isinstance(value, dict):
            result.update(plano(value, name))
        elif isinstance(value, list):
            raise ValueError('Contrato de reporte no compatible: lista anidada')
        else:
            result[name] = valor(key, value)
    return result


def secciones(contenido):
    data = json.loads(contenido)
    if not isinstance(data, dict):
        raise ValueError('Contrato de reporte no compatible')
    resumen = {k: v for k, v in data.items() if not isinstance(v, (dict, list))}
    sections = [('Resumen', ['Indicador', 'Valor'], [[k, v] for k, v in plano(resumen).items()])]
    for key, value in data.items():
        if isinstance(value, dict):
            sections.append((etiqueta(key), ['Indicador', 'Valor'], [[k, v] for k, v in plano(value).items()]))
        elif isinstance(value, list):
            rows = [plano(item) for item in value]
            headers = list(dict.fromkeys(k for row in rows for k in row))
            sections.append((etiqueta(key), headers or ['Resultado'], [[row.get(k) for k in headers] for row in rows]))
    return sections


def texto(value):
    if value is None:
        return 'Sin datos'
    if isinstance(value, bool):
        return 'Sí' if value else 'No'
    if isinstance(value, str):
        if value == 'SALTO_VERTICAL':
            return 'Salto vertical'
        if value == 'HISTORIAL':
            return 'Todas las evaluaciones'
        if value == 'ULTIMA_EN_PERIODO':
            return 'Última evaluación del período'
        # Fechas ISO sin reinterpretar su zona horaria.
        try:
            if len(value) >= 10 and value[4] == '-' and value[7] == '-':
                d = datetime.fromisoformat(value)
                return d.strftime('%d/%m/%Y %H:%M:%S' if len(value) > 10 else '%d/%m/%Y')
        except ValueError:
            pass
    return str(value)


def generado():
    return datetime.now(timezone(timedelta(hours=-5))).strftime('%d/%m/%Y %H:%M:%S') + ' (Perú)'


def nota(tipo):
    return ('Información confidencial. Resultados informativos y preventivos, no constituyen diagnóstico.'
            if tipo != 'general' else 'Resumen administrativo. La aceptación SMTP no garantiza entrega al buzón.')


def pdf(tipo, sections):
    # No truncar informes grandes: el usuario puede reducir el intervalo o descargar Excel.
    if sum(len(rows) for _, _, rows in sections) > 1500:
        raise LimiteReporte('El PDF supera 1500 filas. Reduce el período o utiliza Excel.')
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=30, rightMargin=30, topMargin=52, bottomMargin=38,
                            title=f'NutriSalud | {TITULOS[tipo]}')
    styles = getSampleStyleSheet()
    cell = ParagraphStyle('cell', fontName='Helvetica', fontSize=8, leading=11, textColor=colors.HexColor('#243D35'), splitLongWords=True)
    head = ParagraphStyle('head', parent=cell, fontName='Helvetica-Bold', textColor=colors.white)
    story = [Paragraph(TITULOS[tipo], styles['Title']), Paragraph(escape(nota(tipo)), styles['Normal']), Paragraph('Generado: ' + generado(), styles['Normal']), Spacer(1, 10)]
    for name, headers, rows in sections:
        story.append(Paragraph(escape(name), styles['Heading2']))
        if not rows:
            story.append(Paragraph('No hay registros en este período.', styles['Normal']))
            continue
        # Dividir tablas anchas en bloques, repitiendo la primera columna como referencia.
        groups = [list(range(len(headers)))] if len(headers) <= 7 else [[0, *range(i, min(i+6, len(headers)))] for i in range(1, len(headers), 6)]
        for group in groups:
            data = [[Paragraph(escape(headers[i]), head) for i in group]]
            data.extend([[Paragraph(escape(texto(row[i])), cell) for i in group] for row in rows])
            widths = [doc.width / len(group)] * len(group)
            if len(group) == 2 and headers == ['Indicador', 'Valor']:
                widths = [doc.width * .4, doc.width * .6]
            table = LongTable(data, colWidths=widths, repeatRows=1, splitByRow=1)
            table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor(VERDE)),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#EFF6F3')]),
                ('VALIGN', (0,0), (-1,-1), 'TOP'), ('BOTTOMPADDING', (0,0), (-1,-1), 6),
                ('TOPPADDING', (0,0), (-1,-1), 6)]))
            story.extend([table, Spacer(1, 8)])
    def pagina(canvas, document):
        w,h = document.pagesize
        canvas.setFillColor(colors.HexColor(VERDE)); canvas.rect(0,h-36,w,36,fill=1,stroke=0)
        canvas.setFillColor(colors.white); canvas.setFont('Helvetica-Bold',14); canvas.drawString(30,h-23,'NutriSalud')
        canvas.setFillColor(colors.HexColor('#526B61')); canvas.setFont('Helvetica',8)
        canvas.drawString(30,20,'Salud ocupacional | Uso autorizado'); canvas.drawRightString(w-30,20,f'Página {document.page}')
    doc.build(story, onFirstPage=pagina, onLaterPages=pagina)
    return output.getvalue()


def xlsx(tipo, sections):
    if sum(len(rows) for _, _, rows in sections) > 100000:
        raise LimiteReporte('El Excel supera 100000 filas. Reduce el período.')
    output = BytesIO(); wb = Workbook(); info = wb.active; info.title = 'Información'
    info.append(['NutriSalud', TITULOS[tipo]]); info.append(['Nota', nota(tipo)]); info.append(['Generado', generado()])
    info.column_dimensions['A'].width = 22; info.column_dimensions['B'].width = 95
    info['A1'].font = Font(bold=True, color='146B58'); info['B2'].alignment = Alignment(wrap_text=True)
    for idx, (name, headers, rows) in enumerate(sections, 1):
        ws = wb.create_sheet(f'{idx:02d} {name}'[:31]); ws.append(headers)
        for row in rows:
            ws.append(row)
            for c in ws[ws.max_row]:
                if isinstance(c.value, str):
                    # Fuerza texto literal incluso si empieza con =, +, -, @ o parece una fórmula.
                    c.data_type = 's'
                elif isinstance(c.value, float):
                    c.number_format = '0.00##'
        for c in ws[1]:
            c.fill = PatternFill('solid', fgColor='146B58'); c.font = Font(bold=True, color='FFFFFF'); c.alignment = Alignment(wrap_text=True)
        ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions
        for i, header in enumerate(headers, 1):
            sample = [len(str(row[i-1])) for row in rows[:100] if row[i-1] is not None]
            ws.column_dimensions[get_column_letter(i)].width = min(55, max(14, len(header)+3, max(sample, default=0)+2))
        if not rows:
            ws.append(['Sin registros'])
    wb.save(output)
    return output.getvalue()


def exportar(tipo, formato, contenido):
    if tipo not in TITULOS or formato not in {'pdf', 'xlsx'}:
        raise ValueError('Formato o tipo de reporte no admitido')
    sections = secciones(contenido)
    return pdf(tipo, sections) if formato == 'pdf' else xlsx(tipo, sections)
