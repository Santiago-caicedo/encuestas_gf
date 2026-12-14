from django.shortcuts import render, get_object_or_404, redirect
from empresas.models import EmpresaCliente
from .models import RegistroEncuesta
from .encuestas import V2, PREGUNTAS_V2, PREGUNTA_CAPACITACION, TIPOS_CON_CAPACITACION
from core.security import sanitize_string, sanitize_dict, get_client_ip, rate_limit


# Tipos de tercero por defecto (para empresas sin configuración personalizada)
TIPOS_TERCERO_DEFAULT = [
    {'value': 'CLIENTE', 'label': 'Cliente'},
    {'value': 'PROVEEDOR', 'label': 'Proveedor'},
    {'value': 'EMPLEADO', 'label': 'Empleado'},
    {'value': 'OTRO', 'label': 'Otro'},
]


# Solo se limitan los envíos (POST): abrir el formulario no cuenta. El tope es alto
# porque los empleados de una misma empresa suelen salir por una sola IP.
@rate_limit(key_prefix='encuesta', max_requests=30, window_seconds=60, methods=('POST',))
def ver_encuesta_publica(request, slug):
    empresa = get_object_or_404(EmpresaCliente, slug=slug, activo=True)

    # Extraer configuración personalizada o usar defaults
    config = empresa.config_encuesta or {}
    tipos_tercero = config.get('tipos_tercero', TIPOS_TERCERO_DEFAULT)
    campos_seccion1 = config.get('campos_seccion1', [])
    preguntas_seccion1 = config.get('preguntas_seccion1', [])

    if request.method == 'POST':
        datos = request.POST

        # SEGURIDAD: Sanitizar todos los datos de entrada para prevenir XSS
        # 'nombre_contacto' (nombre del diligenciante) NO se excluye: no tiene columna
        # propia, así que se guarda dentro de respuestas_data.
        campos_excluidos = ['csrfmiddlewaretoken', 'nombre', 'area', 'cargo', 'tipo_tercero']
        respuestas_raw = {k: v for k, v in datos.items() if k not in campos_excluidos}
        respuestas_sanitizadas = sanitize_dict(respuestas_raw)

        # Qué versión de la encuesta respondió (para métricas y exportación)
        respuestas_sanitizadas['version_encuesta'] = empresa.version_encuesta

        # La pregunta de capacitación solo aplica a clientes y proveedores
        if datos.get('tipo_tercero') not in TIPOS_CON_CAPACITACION:
            respuestas_sanitizadas.pop(PREGUNTA_CAPACITACION['name'], None)

        # Guardamos la respuesta con datos sanitizados
        RegistroEncuesta.objects.create(
            empresa=empresa,
            tipo_tercero=sanitize_string(datos.get('tipo_tercero', '')),
            nombre_respondiente=sanitize_string(datos.get('nombre', '')),
            area=sanitize_string(datos.get('area', '')),
            cargo=sanitize_string(datos.get('cargo', '')),
            respuestas_data=respuestas_sanitizadas,
            ip_origen=get_client_ip(request)  # SEGURIDAD: Obtener IP real considerando proxies
        )

        return redirect('encuesta_exito', slug=slug)

    # Calcular números de sección dinámicamente
    seccion_num = 1  # Información General siempre es 1
    secciones = {'info_general': seccion_num}

    if empresa.tiene_sagrilaft:
        seccion_num += 1
        secciones['sagrilaft'] = seccion_num

    if empresa.tiene_sarlaft:
        seccion_num += 1
        secciones['sarlaft'] = seccion_num

    if empresa.tiene_ptee:
        seccion_num += 1
        secciones['ptee'] = seccion_num

    seccion_num += 1
    secciones['observaciones'] = seccion_num

    return render(request, 'formularios/encuesta_publica.html', {
        'empresa': empresa,
        'secciones': secciones,
        'tipos_tercero': tipos_tercero,
        'campos_seccion1': campos_seccion1,
        'preguntas_seccion1': preguntas_seccion1,
        'es_v2': empresa.version_encuesta == V2,
        'preguntas_v2': PREGUNTAS_V2,
        'pregunta_capacitacion': PREGUNTA_CAPACITACION,
        'tipos_capacitacion': TIPOS_CON_CAPACITACION,
    })


def encuesta_exito(request, slug):
    # SEGURIDAD: Solo mostrar página de gracias si la empresa está activa
    empresa = get_object_or_404(EmpresaCliente, slug=slug, activo=True)
    return render(request, 'formularios/gracias.html', {'empresa': empresa})