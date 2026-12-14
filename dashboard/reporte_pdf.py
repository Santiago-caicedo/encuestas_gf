"""
Reporte PDF del tablero estratégico de una empresa.

Se genera en el servidor con ReportLab (Python puro, sin dependencias del
sistema): las gráficas son vectoriales y las cifras salen de
tablero.calcular_tablero(), las mismas que muestra la página del tablero.
"""
import html
import io
import math
from xml.sax.saxutils import escape

from django.contrib.staticfiles import finders
from django.utils import timezone
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    HRFlowable, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
    Spacer, Table, TableStyle,
)

from core.security import validate_hex_color
from .tablero import respuestas_por_mes

# ---------------------------------------------------------------------------
# Paleta y medidas
# ---------------------------------------------------------------------------
OSCURO = colors.HexColor('#0f172a')
TEXTO = colors.HexColor('#334155')
TENUE = colors.HexColor('#64748b')
BORDE = colors.HexColor('#e2e8f0')
FONDO = colors.HexColor('#f8fafc')
PISTA = colors.HexColor('#eef2f7')
BLANCO = colors.white

# Opciones de respuesta en orden Sí / No / No recuerdo / otra
COLORES_OPCIONES = ['#10b981', '#ef4444', '#f59e0b', '#64748b']
COLORES_TIPOS = ['#3b82f6', '#f97316', '#10b981', '#8b5cf6', '#64748b', '#ef4444', '#14b8a6', '#eab308']
COLORES_MODULO = {
    'sagrilaft': '#2563eb',
    'sarlaft': '#0891b2',
    'ptee': '#7c3aed',
    'capacitacion': '#059669',
    'adicionales': '#475569',
}
SEMAFORO = [(70, '#059669'), (40, '#d97706'), (0, '#dc2626')]
MESES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']

MARGEN = 18 * mm
ANCHO_UTIL = A4[0] - 2 * MARGEN
MAX_ANEXO = 50


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _plano(valor):
    """Texto sin el escape HTML con que se guardan las respuestas."""
    return html.unescape(str(valor if valor is not None else ''))


def _texto(valor):
    """Texto seguro para un Paragraph (que interpreta etiquetas tipo XML)."""
    return escape(_plano(valor))


def _hex(color):
    return colors.HexColor(color) if isinstance(color, str) else color


def _color_marca(empresa):
    color = validate_hex_color(empresa.color_primario)
    if len(color) == 4:  # #abc -> #aabbcc
        color = '#' + ''.join(c * 2 for c in color[1:])
    # Negro es el valor por defecto (empresa sin color propio) y el blanco no se ve
    if color.lower() in ('#000000', '#ffffff'):
        color = '#1e40af'
    return colors.HexColor(color)


def _porcentaje(parte, total):
    return parte / total * 100 if total else 0


def _recortar(texto, fuente, tamano, ancho_max):
    if stringWidth(texto, fuente, tamano) <= ancho_max:
        return texto
    while texto and stringWidth(texto + '…', fuente, tamano) > ancho_max:
        texto = texto[:-1]
    return texto.rstrip() + '…'


def _imagen_desde_bytes(datos, max_ancho, max_alto, alineacion='LEFT'):
    try:
        ancho, alto = ImageReader(io.BytesIO(datos)).getSize()
    except Exception:
        return None
    escala = min(max_ancho / ancho, max_alto / alto)
    imagen = Image(io.BytesIO(datos), width=ancho * escala, height=alto * escala)
    imagen.hAlign = alineacion
    return imagen


def _logo_empresa(empresa):
    if not empresa.logo:
        return None
    try:
        # Funciona igual con almacenamiento local y con S3
        with empresa.logo.open('rb') as archivo:
            datos = archivo.read()
    except Exception:
        return None
    return _imagen_desde_bytes(datos, 55 * mm, 20 * mm)


def _logo_aliado(empresa):
    nombre = 'img/logo_gf.png' if empresa.aliado == 'GFR' else 'img/logo_legal_shield.png'
    ruta = finders.find(nombre)
    if not ruta:
        return None
    with open(ruta, 'rb') as archivo:
        return _imagen_desde_bytes(archivo.read(), 40 * mm, 15 * mm, alineacion='RIGHT')


def _estilos():
    def estilo(nombre, **kwargs):
        base = {'fontName': 'Helvetica', 'fontSize': 9, 'leading': 12, 'textColor': TEXTO}
        base.update(kwargs)
        return ParagraphStyle(nombre, **base)

    return {
        'titulo': estilo('titulo', fontName='Helvetica-Bold', fontSize=22, leading=26, textColor=OSCURO),
        'empresa': estilo('empresa', fontName='Helvetica-Bold', fontSize=13, leading=17),
        'meta': estilo('meta', fontSize=8.5, leading=12, textColor=TENUE),
        'seccion': estilo('seccion', fontName='Helvetica-Bold', fontSize=12.5, leading=16, textColor=OSCURO),
        'pregunta': estilo('pregunta', fontName='Helvetica-Bold', fontSize=9, leading=12, textColor=OSCURO),
        'normal': estilo('normal'),
        'pequeno': estilo('pequeno', fontSize=7.5, leading=10, textColor=TENUE),
        'etiqueta': estilo('etiqueta', fontName='Helvetica-Bold', fontSize=6.8, leading=9, textColor=TENUE),
        'etiqueta_der': estilo('etiqueta_der', fontName='Helvetica-Bold', fontSize=6.8, leading=9,
                               textColor=TENUE, alignment=TA_RIGHT),
        'kpi_numero': estilo('kpi_numero', fontName='Helvetica-Bold', fontSize=17, leading=21, textColor=OSCURO),
        'kpi_texto': estilo('kpi_texto', fontName='Helvetica-Bold', fontSize=10, leading=13, textColor=OSCURO),
        'celda': estilo('celda', fontSize=8, leading=10),
        'celda_der': estilo('celda_der', fontSize=8, leading=10, alignment=TA_RIGHT),
        'cabecera': estilo('cabecera', fontName='Helvetica-Bold', fontSize=7.5, leading=9, textColor=BLANCO),
        'cabecera_der': estilo('cabecera_der', fontName='Helvetica-Bold', fontSize=7.5, leading=9,
                               textColor=BLANCO, alignment=TA_RIGHT),
        'aviso': estilo('aviso', fontSize=10, leading=14, textColor=TENUE),
    }


def _estilo_tabla_datos(n_filas):
    """Cabecera oscura y filas alternadas."""
    comandos = [
        ('BACKGROUND', (0, 0), (-1, 0), OSCURO),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('LINEBELOW', (0, 1), (-1, -1), 0.4, BORDE),
    ]
    for fila in range(2, n_filas, 2):
        comandos.append(('BACKGROUND', (0, fila), (-1, fila), FONDO))
    return TableStyle(comandos)


# ---------------------------------------------------------------------------
# Secciones de preguntas (estructura común para V1, V2 y adicionales)
# ---------------------------------------------------------------------------
def _secciones(datos):
    secciones = []
    bloques_v2 = {b['clave']: b for b in datos['bloques_v2']}

    if datos['stats_sagrilaft']:
        st = datos['stats_sagrilaft']
        secciones.append({
            'clave': 'sagrilaft', 'titulo': 'SAGRILAFT · Gestión del riesgo LA/FT', 'corto': 'SAGRILAFT',
            'semaforo': True,
            'preguntas': [
                {'numero': 5, 'texto': '¿Conocen el Sistema de Autocontrol y Gestión del Riesgo LA/FT (SAGRILAFT) de la empresa?',
                 'etiquetas': ['Sí conocen', 'No conocen / no recuerdan'], 'conteos': st['conocimiento']},
                {'numero': 8, 'texto': '¿Saben dónde comunicarse para presentar una denuncia sobre el SAGRILAFT?',
                 'etiquetas': ['Saben dónde denunciar', 'No saben'], 'conteos': st['denuncia']},
            ],
        })
    if 'sagrilaft' in bloques_v2:
        secciones.append({
            'clave': 'sagrilaft', 'titulo': 'SAGRILAFT · Gestión del riesgo LA/FT', 'corto': 'SAGRILAFT',
            'semaforo': True, 'preguntas': bloques_v2['sagrilaft']['preguntas'],
        })

    if datos['stats_sarlaft']:
        st = datos['stats_sarlaft']
        secciones.append({
            'clave': 'sarlaft', 'titulo': 'SARLAFT · Administración del riesgo LA/FT', 'corto': 'SARLAFT',
            'semaforo': True,
            'preguntas': [
                {'numero': 5, 'texto': '¿Conocen el Sistema de Administración del Riesgo LA/FT (SARLAFT) de la empresa?',
                 'etiquetas': ['Sí conocen', 'No conocen / no recuerdan'], 'conteos': st['conocimiento']},
                {'numero': 8, 'texto': '¿Saben dónde comunicarse para presentar una denuncia sobre el SARLAFT?',
                 'etiquetas': ['Saben dónde denunciar', 'No saben'], 'conteos': st['denuncia']},
            ],
        })

    if datos['stats_ptee']:
        secciones.append({
            'clave': 'ptee', 'titulo': 'PTEE · Transparencia y ética empresarial', 'corto': 'PTEE',
            'semaforo': True,
            'preguntas': [
                {'numero': 9, 'texto': '¿Conocen el Programa de Transparencia y Ética Empresarial (PTEE) de la empresa?',
                 'etiquetas': ['Sí conocen', 'No conocen / no recuerdan'], 'conteos': datos['stats_ptee']['conocimiento']},
            ],
        })
    if 'ptee' in bloques_v2:
        secciones.append({
            'clave': 'ptee', 'titulo': 'PTEE · Transparencia y ética empresarial', 'corto': 'PTEE',
            'semaforo': True, 'preguntas': bloques_v2['ptee']['preguntas'],
        })

    if 'capacitacion' in bloques_v2:
        secciones.append({
            'clave': 'capacitacion', 'titulo': 'Interés en capacitación', 'corto': 'Capacitación',
            'subtitulo': 'Pregunta dirigida solo a clientes y proveedores.',
            'semaforo': False, 'preguntas': bloques_v2['capacitacion']['preguntas'],
        })

    if datos['stats_preguntas_adicionales']:
        secciones.append({
            'clave': 'adicionales', 'titulo': 'Información adicional de la contraparte', 'corto': 'Adicional',
            'semaforo': True,
            'preguntas': [
                {'numero': None, 'texto': p['texto'], 'etiquetas': ['Sí', 'No'], 'conteos': [p['si'], p['no']]}
                for p in datos['stats_preguntas_adicionales']
            ],
        })
    return secciones


# ---------------------------------------------------------------------------
# Bloques del documento
# ---------------------------------------------------------------------------
def _encabezado(empresa, anio, generado, marca, estilos):
    # Sin logo la celda queda vacía: el nombre ya va debajo del título
    logo = _logo_empresa(empresa) or ''
    aliado = _logo_aliado(empresa)
    derecha = [Paragraph('GESTIÓN DE RIESGOS POR', estilos['etiqueta_der']), Spacer(1, 3), aliado] if aliado else ''

    fila = Table([[logo, derecha]], colWidths=[ANCHO_UTIL * 0.6, ANCHO_UTIL * 0.4])
    fila.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    version = 'Encuesta versión 2' if empresa.version_encuesta == 'V2' else 'Encuesta versión 1'
    return [
        fila,
        Spacer(1, 8 * mm),
        Paragraph('Tablero Estratégico', estilos['titulo']),
        Paragraph(_texto(empresa.nombre), estilos['empresa']),
        Spacer(1, 2),
        Paragraph(f'Vigencia {anio} &nbsp;·&nbsp; {version} &nbsp;·&nbsp; Generado el {generado}', estilos['meta']),
        Spacer(1, 4 * mm),
        HRFlowable(width='100%', thickness=2, color=marca, spaceAfter=6 * mm),
    ]


def _kpis(empresa, datos, marca, estilos):
    ultimo = datos['registros_anio'].first()
    modulos = [nombre for nombre, activo in (
        ('SAGRILAFT', empresa.tiene_sagrilaft),
        ('SARLAFT', empresa.tiene_sarlaft),
        ('PTEE', empresa.tiene_ptee),
    ) if activo]
    tarjetas = [
        ('RESPUESTAS EN LA VIGENCIA', str(datos['total']), 'kpi_numero'),
        ('ÚLTIMA RESPUESTA',
         timezone.localtime(ultimo.fecha_registro).strftime('%d/%m/%Y') if ultimo else '—', 'kpi_numero'),
        ('MÓDULOS ACTIVOS', ' · '.join(modulos) or 'Ninguno', 'kpi_texto'),
        ('ALIADO', 'GF Riesgos' if empresa.aliado == 'GFR' else 'Legal Shield', 'kpi_texto'),
    ]
    separacion = 5
    ancho = (ANCHO_UTIL - 3 * separacion) / 4
    celdas, anchos, comandos = [], [], [
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 9),
        ('LEFTPADDING', (0, 0), (-1, -1), 9),
    ]
    for i, (etiqueta, valor, estilo) in enumerate(tarjetas):
        columna = i * 2
        if i:
            celdas.append('')
            anchos.append(separacion)
        celdas.append([Paragraph(etiqueta, estilos['etiqueta']), Spacer(1, 4), Paragraph(_texto(valor), estilos[estilo])])
        anchos.append(ancho)
        comandos += [
            ('BACKGROUND', (columna, 0), (columna, 0), FONDO),
            ('BOX', (columna, 0), (columna, 0), 0.6, BORDE),
            ('LINEBEFORE', (columna, 0), (columna, 0), 3, marca),
        ]
    tabla = Table([celdas], colWidths=anchos)
    tabla.setStyle(TableStyle(comandos))
    return [tabla]


def _titulo_seccion(texto, color, estilos, subtitulo=None):
    barra = Table([['', Paragraph(texto, estilos['seccion'])]], colWidths=[4, ANCHO_UTIL - 4])
    barra.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), _hex(color)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (0, 0), 0),
        ('RIGHTPADDING', (0, 0), (0, 0), 0),
        ('LEFTPADDING', (1, 0), (1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elementos = [Spacer(1, 7 * mm), barra]
    if subtitulo:
        elementos += [Spacer(1, 3), Paragraph(subtitulo, estilos['pequeno'])]
    elementos.append(Spacer(1, 3 * mm))
    return elementos


def _resumen(secciones, estilos):
    filas = [[
        Paragraph('INDICADOR', estilos['cabecera']),
        Paragraph('MÓDULO', estilos['cabecera']),
        Paragraph('% SÍ', estilos['cabecera_der']),
        Paragraph('BASE', estilos['cabecera_der']),
    ]]
    for seccion in secciones:
        for p in seccion['preguntas']:
            base = sum(p['conteos'])
            numero = f"<b>{p['numero']}.</b> " if p.get('numero') else ''
            if base:
                pct = _porcentaje(p['conteos'][0], base)
                color = next(c for limite, c in SEMAFORO if pct >= limite) if seccion['semaforo'] else '#334155'
                resultado = f'<font color="{color}"><b>{pct:.0f} %</b></font>'
            else:
                resultado = '—'
            filas.append([
                Paragraph(numero + _texto(p['texto']), estilos['celda']),
                Paragraph(seccion['corto'], estilos['celda']),
                Paragraph(resultado, estilos['celda_der']),
                Paragraph(str(base), estilos['celda_der']),
            ])
    tabla = Table(filas, colWidths=[ANCHO_UTIL - 68 * mm, 26 * mm, 26 * mm, 16 * mm], repeatRows=1)
    tabla.setStyle(_estilo_tabla_datos(len(filas)))
    return [
        tabla,
        Spacer(1, 3),
        Paragraph(
            'Semáforo sobre el porcentaje de respuestas afirmativas: '
            '<font color="#059669"><b>verde</b></font> 70 % o más · '
            '<font color="#d97706"><b>amarillo</b></font> de 40 % a 69 % · '
            '<font color="#dc2626"><b>rojo</b></font> menos de 40 %. '
            'La base es el número de personas que respondió cada pregunta.',
            estilos['pequeno'],
        ),
    ]


def _distribucion(datos, estilos):
    etiquetas = [e or 'Sin especificar' for e in datos['labels_tipos']]
    valores = datos['data_tipos']
    total = sum(valores)

    lado = 52 * mm
    dibujo = Drawing(lado + 6 * mm, lado + 4 * mm)
    torta = Pie()
    torta.x, torta.y = 3 * mm, 2 * mm
    torta.width = torta.height = lado
    torta.data = valores
    torta.labels = None
    torta.slices.strokeColor = BLANCO
    torta.slices.strokeWidth = 1.5
    for i in range(len(valores)):
        torta.slices[i].fillColor = colors.HexColor(COLORES_TIPOS[i % len(COLORES_TIPOS)])
    dibujo.add(torta)

    filas = [['', Paragraph('TIPO DE TERCERO', estilos['cabecera']),
              Paragraph('RESPUESTAS', estilos['cabecera_der']), Paragraph('%', estilos['cabecera_der'])]]
    for etiqueta, valor in zip(etiquetas, valores):
        filas.append(['', Paragraph(_texto(etiqueta), estilos['celda']),
                      Paragraph(str(valor), estilos['celda_der']),
                      Paragraph(f'{_porcentaje(valor, total):.1f} %', estilos['celda_der'])])
    ancho_tabla = ANCHO_UTIL - dibujo.width - 6 * mm
    leyenda = Table(filas, colWidths=[6, ancho_tabla - 6 - 50 * mm, 28 * mm, 22 * mm])
    estilo = _estilo_tabla_datos(len(filas))
    for i in range(1, len(filas)):
        estilo.add('BACKGROUND', (0, i), (0, i), colors.HexColor(COLORES_TIPOS[(i - 1) % len(COLORES_TIPOS)]))
    leyenda.setStyle(estilo)

    contenedor = Table([[dibujo, leyenda]], colWidths=[dibujo.width + 6 * mm, ancho_tabla])
    contenedor.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    return [contenedor]


def _evolucion(meses, marca):
    alto = 50 * mm
    dibujo = Drawing(ANCHO_UTIL, alto)
    grafica = VerticalBarChart()
    grafica.x, grafica.y = 24, 16
    grafica.width, grafica.height = ANCHO_UTIL - 30, alto - 26
    grafica.data = [meses]
    grafica.groupSpacing = 8
    grafica.bars[0].fillColor = marca
    grafica.bars[0].strokeColor = None

    grafica.categoryAxis.categoryNames = MESES
    grafica.categoryAxis.labels.fontName = 'Helvetica'
    grafica.categoryAxis.labels.fontSize = 7.5
    grafica.categoryAxis.labels.fillColor = TENUE
    grafica.categoryAxis.strokeColor = BORDE

    maximo = max(meses) or 1
    paso = max(1, math.ceil(maximo / 4))
    grafica.valueAxis.valueMin = 0
    grafica.valueAxis.valueMax = paso * math.ceil(maximo * 1.25 / paso)
    grafica.valueAxis.valueStep = paso
    grafica.valueAxis.labels.fontName = 'Helvetica'
    grafica.valueAxis.labels.fontSize = 7
    grafica.valueAxis.labels.fillColor = TENUE
    grafica.valueAxis.labelTextFormat = '%d'
    grafica.valueAxis.strokeColor = BORDE
    grafica.valueAxis.visibleGrid = True
    grafica.valueAxis.gridStrokeColor = PISTA

    grafica.barLabelFormat = lambda v: str(int(v)) if v else ''
    grafica.barLabels.nudge = 7
    grafica.barLabels.fontName = 'Helvetica-Bold'
    grafica.barLabels.fontSize = 7
    grafica.barLabels.fillColor = TEXTO
    dibujo.add(grafica)
    return [dibujo]


FUENTE_BARRAS, TAMANO_BARRAS = 'Helvetica', 8


def _ancho_etiquetas(preguntas, ancho):
    """Ancho común de etiquetas para que las barras de una sección arranquen alineadas."""
    mayor = max(
        stringWidth(e, FUENTE_BARRAS, TAMANO_BARRAS) for p in preguntas for e in p['etiquetas']
    )
    return min(max(mayor + 10, 70), ancho * 0.42)


def _barras_opciones(etiquetas, conteos, ancho, ancho_etiqueta):
    """Una barra horizontal por opción: etiqueta, barra proporcional y 'n (x %)'."""
    base = sum(conteos)
    alto_fila = 16
    fuente, tamano = FUENTE_BARRAS, TAMANO_BARRAS
    ancho_valor = 62
    ancho_barra = ancho - ancho_etiqueta - ancho_valor - 8

    dibujo = Drawing(ancho, alto_fila * len(etiquetas))
    for i, (etiqueta, conteo) in enumerate(zip(etiquetas, conteos)):
        y = dibujo.height - (i + 1) * alto_fila + 4
        pct = _porcentaje(conteo, base)
        color = colors.HexColor(COLORES_OPCIONES[i % len(COLORES_OPCIONES)])
        dibujo.add(String(0, y + 1, _recortar(etiqueta, fuente, tamano, ancho_etiqueta - 8),
                          fontName=fuente, fontSize=tamano, fillColor=TEXTO))
        dibujo.add(Rect(ancho_etiqueta, y, ancho_barra, 8, fillColor=PISTA, strokeColor=None))
        if conteo:
            dibujo.add(Rect(ancho_etiqueta, y, max(ancho_barra * pct / 100, 2), 8,
                            fillColor=color, strokeColor=None))
        dibujo.add(String(ancho, y + 1, f'{conteo}  ({pct:.0f} %)', textAnchor='end',
                          fontName='Helvetica-Bold', fontSize=tamano, fillColor=OSCURO))
    return dibujo


RELLENO_TARJETA = 10


def _tarjeta_pregunta(pregunta, estilos, ancho_etiqueta):
    base = sum(pregunta['conteos'])
    numero = f"{pregunta['numero']}. " if pregunta.get('numero') else ''
    relleno = RELLENO_TARJETA
    contenido = [
        Paragraph(numero + _texto(pregunta['texto']), estilos['pregunta']),
        Spacer(1, 6),
        _barras_opciones(pregunta['etiquetas'], pregunta['conteos'], ANCHO_UTIL - 2 * relleno, ancho_etiqueta),
        Spacer(1, 2),
        Paragraph(f'Base: {base} respuesta{"" if base == 1 else "s"}', estilos['pequeno']),
    ]
    tarjeta = Table([[contenido]], colWidths=[ANCHO_UTIL])
    tarjeta.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.6, BORDE),
        ('BACKGROUND', (0, 0), (-1, -1), BLANCO),
        ('LEFTPADDING', (0, 0), (-1, -1), relleno),
        ('RIGHTPADDING', (0, 0), (-1, -1), relleno),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
    ]))
    return tarjeta


def _seccion(seccion, estilos):
    titulo = _titulo_seccion(seccion['titulo'], COLORES_MODULO[seccion['clave']], estilos, seccion.get('subtitulo'))
    ancho_etiqueta = _ancho_etiquetas(seccion['preguntas'], ANCHO_UTIL - 2 * RELLENO_TARJETA)
    tarjetas = [_tarjeta_pregunta(p, estilos, ancho_etiqueta) for p in seccion['preguntas']]
    # El título nunca queda solo al final de una página
    elementos = [KeepTogether(titulo + [tarjetas[0]])]
    for tarjeta in tarjetas[1:]:
        elementos += [Spacer(1, 3 * mm), tarjeta]
    return elementos


def _anexo(empresa, datos, estilos):
    mapa = datos['tipos_tercero_map']
    filas = [[
        Paragraph('FECHA', estilos['cabecera']),
        Paragraph('TIPO', estilos['cabecera']),
        Paragraph('NOMBRE / RAZÓN SOCIAL', estilos['cabecera']),
        Paragraph('DILIGENCIANTE', estilos['cabecera']),
        Paragraph('CARGO', estilos['cabecera']),
    ]]
    for registro in datos['registros_anio'][:MAX_ANEXO]:
        filas.append([
            Paragraph(timezone.localtime(registro.fecha_registro).strftime('%d/%m/%Y'), estilos['celda']),
            Paragraph(_texto(mapa.get(registro.tipo_tercero, registro.tipo_tercero)), estilos['celda']),
            Paragraph(_texto(registro.nombre_respondiente), estilos['celda']),
            Paragraph(_texto(registro.respuestas_data.get('nombre_contacto', '—')), estilos['celda']),
            Paragraph(_texto(registro.cargo), estilos['celda']),
        ])
    tabla = Table(
        filas,
        colWidths=[19 * mm, 24 * mm, ANCHO_UTIL - 125 * mm, 38 * mm, 44 * mm],
        repeatRows=1,
    )
    tabla.setStyle(_estilo_tabla_datos(len(filas)))

    total = datos['total']
    if total == 1:
        alcance = 'La única respuesta de la vigencia.'
    elif total <= MAX_ANEXO:
        alcance = f'Las {total} respuestas de la vigencia.'
    else:
        alcance = f'Las {MAX_ANEXO} respuestas más recientes de {total} en la vigencia.'
    subtitulo = alcance + ' El detalle completo de cada respuesta está en la exportación a Excel.'
    return _titulo_seccion('Anexo · Últimos registros de la vigencia', '#475569', estilos, subtitulo) + [tabla]


# ---------------------------------------------------------------------------
# Marco de página (franja superior y pie con "Página X de Y")
# ---------------------------------------------------------------------------
def _clase_canvas(empresa_nombre, anio, marca, generado):
    pie = _recortar(f'Tablero Estratégico · {empresa_nombre} · Vigencia {anio}', 'Helvetica', 7.5, ANCHO_UTIL - 70)

    class CanvasTablero(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._paginas = []

        def showPage(self):
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._paginas)
            for estado in self._paginas:
                self.__dict__.update(estado)
                self._dibujar_marco(total)
                rl_canvas.Canvas.showPage(self)
            rl_canvas.Canvas.save(self)

        def _dibujar_marco(self, total):
            ancho, alto = A4
            self.saveState()
            self.setFillColor(marca)
            self.rect(0, alto - 5, ancho, 5, stroke=0, fill=1)
            self.setStrokeColor(BORDE)
            self.setLineWidth(0.6)
            self.line(MARGEN, 14 * mm, ancho - MARGEN, 14 * mm)
            self.setFillColor(TENUE)
            self.setFont('Helvetica', 7.5)
            self.drawString(MARGEN, 10 * mm, pie)
            self.drawRightString(ancho - MARGEN, 10 * mm, f'Página {self._pageNumber} de {total}')
            self.setFont('Helvetica', 6.5)
            self.drawString(
                MARGEN, 6.5 * mm,
                f'Generado el {generado} · Plataforma provista por VADOM DATA CONSULTING SAS · Documento confidencial',
            )
            self.restoreState()

    return CanvasTablero


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------
def generar_pdf_tablero(empresa, anio, datos):
    """Devuelve los bytes del PDF del tablero de 'empresa' para la vigencia 'anio'."""
    estilos = _estilos()
    marca = _color_marca(empresa)
    generado = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
    nombre = _plano(empresa.nombre)

    historia = _encabezado(empresa, anio, generado, marca, estilos)
    historia += _kpis(empresa, datos, marca, estilos)

    if datos['total'] == 0:
        historia += [
            Spacer(1, 12 * mm),
            Paragraph(f'No hay respuestas registradas para la vigencia {anio}.', estilos['aviso']),
        ]
    else:
        secciones = _secciones(datos)
        if secciones:
            historia += _titulo_seccion('Resumen ejecutivo', marca, estilos)
            historia += _resumen(secciones, estilos)
        historia += [KeepTogether(_titulo_seccion('Distribución por tipo de tercero', marca, estilos)
                                  + _distribucion(datos, estilos))]
        historia += [KeepTogether(_titulo_seccion('Evolución mensual de respuestas', marca, estilos)
                                  + _evolucion(respuestas_por_mes(datos['registros_anio']), marca))]
        for seccion in secciones:
            historia += _seccion(seccion, estilos)
        historia += [PageBreak()] + _anexo(empresa, datos, estilos)

    buffer = io.BytesIO()
    documento = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=MARGEN, rightMargin=MARGEN, topMargin=16 * mm, bottomMargin=20 * mm,
        title=f'Tablero Estratégico - {nombre} - {anio}',
        author='VADOM DATA CONSULTING SAS',
        subject='Resultados de la encuesta de cumplimiento',
    )
    documento.build(historia, canvasmaker=_clase_canvas(nombre, anio, marca, generado))
    return buffer.getvalue()
