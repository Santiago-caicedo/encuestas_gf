"""
Catálogo de preguntas por versión de encuesta.

- V1: encuesta original. Sus preguntas siguen escritas a mano en
  encuesta_publica.html; aquí solo están sus columnas para el CSV.
- V2: encuesta de conocimiento y capacitación (SAGRILAFT + PTEE + interés en
  capacitación). La plantilla, las métricas y el CSV se generan desde aquí.

Las claves de V2 llevan el prefijo 'v2_' para no mezclarse con las de V1 en
respuestas_data. Cada registro guarda además 'version_encuesta'.
"""
from empresas.models import EmpresaCliente

V1 = EmpresaCliente.VERSION_1
V2 = EmpresaCliente.VERSION_2

SI_NO_NR = [('SI', 'Sí'), ('NO', 'No'), ('NO_RECUERDO', 'No recuerdo')]
SI_NO = [('SI', 'Sí'), ('NO', 'No')]


# ---------------------------------------------------------------------------
# Versión 2
# ---------------------------------------------------------------------------
PREGUNTAS_V2 = {
    'sagrilaft': [
        {
            'numero': 5,
            'name': 'v2_p5_sagrilaft_escuchado',
            'texto': '¿Ha escuchado hablar del SAGRILAFT implementado por nuestra empresa?',
            'columna': '¿Ha escuchado del SAGRILAFT?',
            'opciones': SI_NO_NR,
        },
        {
            'numero': 6,
            'name': 'v2_p6_sagrilaft_politicas',
            'texto': '¿Sabe que nuestra empresa cuenta con políticas y procedimientos relacionados con la prevención del lavado de activos y la financiación del terrorismo?',
            'columna': '¿Sabe de políticas LA/FT?',
            'opciones': SI_NO_NR,
        },
        {
            'numero': 7,
            'name': 'v2_p7_sagrilaft_capacitacion',
            'texto': '¿Ha recibido información, comunicación o capacitación por parte de nuestra empresa sobre el SAGRILAFT?',
            'columna': '¿Recibió información o capacitación?',
            'opciones': SI_NO_NR,
        },
        {
            'numero': 8,
            'name': 'v2_p8_sagrilaft_consulta',
            'texto': '¿Sabe dónde puede consultar información relacionada con el SAGRILAFT de nuestra empresa o a quién acudir en caso de tener alguna inquietud?',
            'columna': '¿Sabe dónde consultar?',
            'opciones': SI_NO,
        },
    ],
    'ptee': [
        {
            'numero': 9,
            'name': 'v2_p9_ptee_escuchado',
            'texto': '¿Ha escuchado hablar del Programa de Transparencia y Ética Empresarial (PTEE) de nuestra empresa?',
            'columna': '¿Ha escuchado del PTEE?',
            'opciones': SI_NO_NR,
        },
        {
            'numero': 10,
            'name': 'v2_p10_ptee_lineamientos',
            'texto': '¿Sabe que nuestra empresa cuenta con lineamientos para prevenir situaciones relacionadas con corrupción, soborno y conflictos de interés?',
            'columna': '¿Sabe de lineamientos anticorrupción?',
            'opciones': SI_NO_NR,
        },
        {
            'numero': 11,
            'name': 'v2_p11_ptee_capacitacion',
            'texto': '¿Ha recibido información, comunicación o capacitación por parte de nuestra empresa sobre temas de transparencia y ética empresarial?',
            'columna': '¿Recibió información o capacitación?',
            'opciones': SI_NO_NR,
        },
        {
            'numero': 12,
            'name': 'v2_p12_ptee_reporte',
            'texto': '¿Sabe dónde puede consultar información o comunicar una situación relacionada con corrupción, soborno, conflicto de interés u otras conductas contrarias a la ética empresarial?',
            'columna': '¿Sabe dónde consultar o reportar?',
            'opciones': SI_NO,
        },
    ],
}

# Pregunta 13: solo se muestra (y solo se guarda) para clientes y proveedores.
PREGUNTA_CAPACITACION = {
    'numero': 13,
    'name': 'v2_p13_interes_capacitacion',
    'texto': '¿Le interesaría participar en una capacitación o espacio de profundización sobre SAGRILAFT, PTEE, prevención de riesgos y ética empresarial?',
    'columna': '¿Interesado en capacitación?',
    'opciones': [
        ('SI', 'Sí, me gustaría participar.'),
        ('NO', 'No, por el momento no estoy interesado(a).'),
    ],
}
TIPOS_CON_CAPACITACION = ['CLIENTE', 'PROVEEDOR']


# ---------------------------------------------------------------------------
# Columnas del CSV por versión: (módulo, prefijo, [(clave, etiqueta), ...])
# módulo = None significa que la columna no depende de un módulo contratado.
# ---------------------------------------------------------------------------
_SARLAFT = ('sarlaft', 'SARLAFT', [
    ('p5_sarlaft_conoce', '¿Conoce Sistema?'),
    ('p6_sarlaft_actualizado', '¿Datos Actualizados?'),
    ('p7_sarlaft_informado', '¿Fue Informado?'),
    ('p8_sarlaft_denuncia', '¿Conoce Canales Denuncia?'),
])

COLUMNAS_CSV = {
    V1: [
        ('sagrilaft', 'SAGRILAFT', [
            ('p5_sagrilaft_conoce', '¿Conoce Sistema?'),
            ('p6_sagrilaft_actualizado', '¿Datos Actualizados?'),
            ('p7_sagrilaft_informado', '¿Fue Informado?'),
            ('p8_sagrilaft_denuncia', '¿Conoce Canales Denuncia?'),
        ]),
        _SARLAFT,
        ('ptee', 'PTEE', [
            ('p9_ptee_conoce', '¿Conoce Programa?'),
            ('p10_ptee_codigo', '¿Conoce Código Ética?'),
            ('p11_ptee_conflicto', '¿Sabe Conflicto Interés?'),
            ('p12_ptee_corrupcion', '¿Conoce Canales Soborno?'),
        ]),
    ],
    V2: [
        ('sagrilaft', 'SAGRILAFT', [
            (p['name'], f"{p['numero']}. {p['columna']}") for p in PREGUNTAS_V2['sagrilaft']
        ]),
        # La V2 no trae preguntas SARLAFT propias: si la empresa lo tiene
        # activo, se sigue mostrando el bloque SARLAFT original.
        _SARLAFT,
        ('ptee', 'PTEE', [
            (p['name'], f"{p['numero']}. {p['columna']}") for p in PREGUNTAS_V2['ptee']
        ]),
        (None, 'Capacitación', [
            (PREGUNTA_CAPACITACION['name'],
             f"{PREGUNTA_CAPACITACION['numero']}. {PREGUNTA_CAPACITACION['columna']}"),
        ]),
    ],
}


def version_de_registro(registro):
    """Los registros anteriores a las versiones no guardan la marca: son V1."""
    return registro.respuestas_data.get('version_encuesta', V1)
