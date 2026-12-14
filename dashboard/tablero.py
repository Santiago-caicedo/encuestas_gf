"""
Cálculo del tablero estratégico de una empresa para una vigencia (año).

Lo usan la página del tablero (views.ver_metricas) y el reporte PDF
(reporte_pdf.py), para que ambos muestren exactamente las mismas cifras.
"""
import datetime

from django.db.models import Count
from django.db.models.functions import ExtractMonth

from formularios.encuestas import V1, V2, PREGUNTAS_V2, PREGUNTA_CAPACITACION

TIPOS_TERCERO_DEFAULT = {
    'CLIENTE': 'Cliente',
    'PROVEEDOR': 'Proveedor',
    'EMPLEADO': 'Empleado',
    'OTRO': 'Otro',
}


def anio_de_request(request):
    """Vigencia pedida en ?vigencia=, o el año actual si falta o no es válida."""
    try:
        return int(request.GET.get('vigencia', datetime.date.today().year))
    except ValueError:
        return datetime.date.today().year


def conteo_pregunta(registros, pregunta):
    """Cuántos registros eligieron cada opción de una pregunta del catálogo."""
    etiquetas = [etiqueta for _, etiqueta in pregunta['opciones']]
    conteos = [
        registros.filter(**{f"respuestas_data__{pregunta['name']}": valor}).count()
        for valor, _ in pregunta['opciones']
    ]
    return {
        'id': pregunta['name'],
        'numero': pregunta['numero'],
        'texto': pregunta['texto'],
        'etiquetas': etiquetas,
        'conteos': conteos,
        'leyenda': list(zip(etiquetas, conteos)),
    }


def calcular_tablero(empresa, anio):
    config = empresa.config_encuesta or {}
    tipos_tercero_config = config.get('tipos_tercero', [])
    preguntas_seccion1 = config.get('preguntas_seccion1', [])
    tipos_tercero_map = (
        {t['value']: t['label'] for t in tipos_tercero_config}
        if tipos_tercero_config else TIPOS_TERCERO_DEFAULT
    )

    # Todos los cálculos se basan en los registros de la vigencia
    registros_anio = empresa.registros.filter(fecha_registro__year=anio).order_by('-fecha_registro')
    total = registros_anio.count()

    # A) Distribución por tipo de tercero
    # NOTA: .order_by() vacío es CRÍTICO para quitar el orden por fecha y que
    # el annotate agrupe correctamente.
    data_distribucion = registros_anio.values('tipo_tercero').annotate(total=Count('id')).order_by()
    labels_tipos = [tipos_tercero_map.get(d['tipo_tercero'], d['tipo_tercero']) for d in data_distribucion]
    data_tipos = [d['total'] for d in data_distribucion]

    # B) SAGRILAFT (preguntas de la V1; la V2 se calcula en F)
    stats_sagrilaft = {}
    if empresa.tiene_sagrilaft and empresa.version_encuesta == V1:
        conocen = registros_anio.filter(respuestas_data__p5_sagrilaft_conoce='SI').count()
        saben_denunciar = registros_anio.filter(respuestas_data__p8_sagrilaft_denuncia='SI').count()
        stats_sagrilaft['conocimiento'] = [conocen, total - conocen]
        stats_sagrilaft['denuncia'] = [saben_denunciar, total - saben_denunciar]

    # C) SARLAFT (mismo bloque en V1 y V2)
    stats_sarlaft = {}
    if empresa.tiene_sarlaft:
        conocen = registros_anio.filter(respuestas_data__p5_sarlaft_conoce='SI').count()
        saben_denunciar = registros_anio.filter(respuestas_data__p8_sarlaft_denuncia='SI').count()
        stats_sarlaft['conocimiento'] = [conocen, total - conocen]
        stats_sarlaft['denuncia'] = [saben_denunciar, total - saben_denunciar]

    # D) PTEE (V1)
    stats_ptee = {}
    if empresa.tiene_ptee and empresa.version_encuesta == V1:
        conocen = registros_anio.filter(respuestas_data__p9_ptee_conoce='SI').count()
        stats_ptee['conocimiento'] = [conocen, total - conocen]

    # E) Preguntas adicionales de la sección 1 (configuración personalizada)
    stats_preguntas_adicionales = []
    if preguntas_seccion1 and total > 0:
        for pregunta in preguntas_seccion1:
            nombre = pregunta.get('name', '')
            si = registros_anio.filter(**{f'respuestas_data__{nombre}': 'SI'}).count()
            stats_preguntas_adicionales.append({
                'nombre': nombre,
                'texto': pregunta.get('texto', ''),
                'si': si,
                'no': total - si,
            })

    # F) Encuesta V2: una gráfica por pregunta, solo con registros de la V2
    bloques_v2 = []
    if empresa.version_encuesta == V2:
        registros_v2 = registros_anio.filter(respuestas_data__version_encuesta=V2)
        modulos = [
            ('sagrilaft', 'Indicadores SAGRILAFT', empresa.tiene_sagrilaft),
            ('ptee', 'Indicadores PTEE (Ética Empresarial)', empresa.tiene_ptee),
        ]
        for clave, titulo, activo in modulos:
            if activo:
                bloques_v2.append({
                    'clave': clave,
                    'titulo': titulo,
                    'preguntas': [conteo_pregunta(registros_v2, p) for p in PREGUNTAS_V2[clave]],
                })
        bloques_v2.append({
            'clave': 'capacitacion',
            'titulo': 'Interés en capacitación (clientes y proveedores)',
            'preguntas': [conteo_pregunta(registros_v2, PREGUNTA_CAPACITACION)],
        })

    return {
        'registros_anio': registros_anio,
        'total': total,
        'labels_tipos': labels_tipos,
        'data_tipos': data_tipos,
        'stats_sagrilaft': stats_sagrilaft,
        'stats_sarlaft': stats_sarlaft,
        'stats_ptee': stats_ptee,
        'stats_preguntas_adicionales': stats_preguntas_adicionales,
        'bloques_v2': bloques_v2,
        'tipos_tercero_config': tipos_tercero_config,
        'tipos_tercero_map': tipos_tercero_map,
    }


def respuestas_por_mes(registros_anio):
    """Lista de 12 enteros: respuestas de enero a diciembre de la vigencia."""
    por_mes = (
        registros_anio.annotate(mes=ExtractMonth('fecha_registro'))
        .values('mes').annotate(total=Count('id')).order_by()
    )
    meses = [0] * 12
    for fila in por_mes:
        meses[fila['mes'] - 1] = fila['total']
    return meses
