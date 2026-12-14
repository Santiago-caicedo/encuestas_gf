import datetime
from django.db.models.functions import ExtractYear, ExtractMonth, TruncMonth
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.decorators import login_required
from .forms import EmpresaForm, NuevoUsuarioForm
from empresas.models import EmpresaCliente
from django.contrib.auth.models import User
from django.db.models import Count, Q, Avg
from formularios.models import RegistroEncuesta
from formularios.encuestas import (
    V1, V2, PREGUNTAS_V2, PREGUNTA_CAPACITACION, COLUMNAS_CSV, version_de_registro,
)
from django.core.paginator import Paginator
import csv
from django.http import HttpResponse
from django.utils import timezone
from dateutil.relativedelta import relativedelta



@login_required
def dashboard_home(request):
    # Solo las empresas (y registros) que este usuario puede ver
    empresas_visibles = EmpresaCliente.objects.visibles_para(request.user)

    # Métricas Globales
    total_empresas = empresas_visibles.filter(activo=True).count()
    total_registros = RegistroEncuesta.objects.filter(empresa__in=empresas_visibles).count()

    # Actividad Reciente (Últimos 10 registros de CUALQUIER empresa visible)
    ultimos_registros = RegistroEncuesta.objects.filter(empresa__in=empresas_visibles).order_by('-fecha_registro')[:10]

    return render(request, 'dashboard/global_home.html', {
        'total_empresas': total_empresas,
        'total_registros': total_registros,
        'ultimos_registros': ultimos_registros
    })


@login_required
def metricas_globales(request):
    """
    Dashboard de métricas globales con KPIs estratégicos de todo el sistema.
    """
    # Solo las empresas (y sus registros) que este usuario puede ver
    empresas_visibles = EmpresaCliente.objects.visibles_para(request.user)
    registros_visibles = RegistroEncuesta.objects.filter(empresa__in=empresas_visibles)

    hoy = timezone.now()
    inicio_mes_actual = hoy.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    inicio_mes_anterior = (inicio_mes_actual - relativedelta(months=1))
    inicio_anio = hoy.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

    # ==========================================
    # KPIs PRINCIPALES
    # ==========================================
    total_empresas = empresas_visibles.filter(activo=True).count()
    total_respuestas = registros_visibles.count()

    # Respuestas este mes vs mes anterior
    respuestas_mes_actual = registros_visibles.filter(fecha_registro__gte=inicio_mes_actual).count()
    respuestas_mes_anterior = registros_visibles.filter(
        fecha_registro__gte=inicio_mes_anterior,
        fecha_registro__lt=inicio_mes_actual
    ).count()

    # Calcular variación porcentual
    if respuestas_mes_anterior > 0:
        variacion_mensual = round(((respuestas_mes_actual - respuestas_mes_anterior) / respuestas_mes_anterior) * 100, 1)
    else:
        variacion_mensual = 100 if respuestas_mes_actual > 0 else 0

    # Respuestas este año
    respuestas_anio = registros_visibles.filter(fecha_registro__gte=inicio_anio).count()

    # Promedio de respuestas por empresa
    promedio_por_empresa = round(total_respuestas / total_empresas, 1) if total_empresas > 0 else 0

    # ==========================================
    # TOP 10 EMPRESAS CON MÁS RESPUESTAS
    # ==========================================
    top_empresas = empresas_visibles.filter(activo=True).annotate(
        total_respuestas=Count('registros')
    ).order_by('-total_respuestas')[:10]

    top_empresas_labels = [e.nombre[:20] + '...' if len(e.nombre) > 20 else e.nombre for e in top_empresas]
    top_empresas_data = [e.total_respuestas for e in top_empresas]

    # ==========================================
    # DISTRIBUCIÓN POR TIPO DE TERCERO (GLOBAL)
    # ==========================================
    distribucion_tipo = registros_visibles.values('tipo_tercero').annotate(
        total=Count('id')
    ).order_by('-total')

    tipo_labels = [d['tipo_tercero'] or 'Sin especificar' for d in distribucion_tipo]
    tipo_data = [d['total'] for d in distribucion_tipo]

    # ==========================================
    # DISTRIBUCIÓN POR ALIADO
    # ==========================================
    distribucion_aliado = empresas_visibles.filter(activo=True).values('aliado').annotate(
        total=Count('id')
    )

    aliado_labels = []
    aliado_data = []
    for d in distribucion_aliado:
        if d['aliado'] == 'GFR':
            aliado_labels.append('Gestión Financiera de Riesgos')
        elif d['aliado'] == 'LEGAL_SHIELD':
            aliado_labels.append('Legal Shield')
        else:
            aliado_labels.append(d['aliado'])
        aliado_data.append(d['total'])

    # ==========================================
    # TENDENCIA MENSUAL (ÚLTIMOS 12 MESES)
    # ==========================================
    hace_12_meses = hoy - relativedelta(months=12)

    tendencia_mensual = registros_visibles.filter(
        fecha_registro__gte=hace_12_meses
    ).annotate(
        mes=TruncMonth('fecha_registro')
    ).values('mes').annotate(
        total=Count('id')
    ).order_by('mes')

    # Crear lista completa de 12 meses (incluyendo meses sin datos)
    meses_nombres = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
    tendencia_labels = []
    tendencia_data = []

    # Crear diccionario con datos existentes
    datos_por_mes = {d['mes'].strftime('%Y-%m'): d['total'] for d in tendencia_mensual}

    # Iterar últimos 12 meses
    for i in range(11, -1, -1):
        fecha_mes = hoy - relativedelta(months=i)
        clave = fecha_mes.strftime('%Y-%m')
        tendencia_labels.append(f"{meses_nombres[fecha_mes.month - 1]} {fecha_mes.year}")
        tendencia_data.append(datos_por_mes.get(clave, 0))

    # ==========================================
    # CONOCIMIENTO SAGRILAFT (GLOBAL)
    # ==========================================
    empresas_sagrilaft = empresas_visibles.filter(activo=True, tiene_sagrilaft=True)
    registros_sagrilaft = registros_visibles.filter(empresa__in=empresas_sagrilaft)
    total_sagrilaft = registros_sagrilaft.count()

    if total_sagrilaft > 0:
        # V1 pregunta si "conoce" el sistema y V2 si "ha escuchado hablar" de él
        conocen_sagrilaft = registros_sagrilaft.filter(
            Q(respuestas_data__p5_sagrilaft_conoce='SI') | Q(respuestas_data__v2_p5_sagrilaft_escuchado='SI')
        ).count()
        no_conocen_sagrilaft = total_sagrilaft - conocen_sagrilaft
        pct_conoce_sagrilaft = round((conocen_sagrilaft / total_sagrilaft) * 100, 1)
    else:
        conocen_sagrilaft = 0
        no_conocen_sagrilaft = 0
        pct_conoce_sagrilaft = 0

    # ==========================================
    # CONOCIMIENTO PTEE (GLOBAL)
    # ==========================================
    empresas_ptee = empresas_visibles.filter(activo=True, tiene_ptee=True)
    registros_ptee = registros_visibles.filter(empresa__in=empresas_ptee)
    total_ptee = registros_ptee.count()

    if total_ptee > 0:
        conocen_ptee = registros_ptee.filter(
            Q(respuestas_data__p9_ptee_conoce='SI') | Q(respuestas_data__v2_p9_ptee_escuchado='SI')
        ).count()
        no_conocen_ptee = total_ptee - conocen_ptee
        pct_conoce_ptee = round((conocen_ptee / total_ptee) * 100, 1)
    else:
        conocen_ptee = 0
        no_conocen_ptee = 0
        pct_conoce_ptee = 0

    # ==========================================
    # CONOCIMIENTO SARLAFT (GLOBAL)
    # ==========================================
    empresas_sarlaft = empresas_visibles.filter(activo=True, tiene_sarlaft=True)
    registros_sarlaft = registros_visibles.filter(empresa__in=empresas_sarlaft)
    total_sarlaft = registros_sarlaft.count()

    if total_sarlaft > 0:
        conocen_sarlaft = registros_sarlaft.filter(respuestas_data__p5_sarlaft_conoce='SI').count()
        pct_conoce_sarlaft = round((conocen_sarlaft / total_sarlaft) * 100, 1)
    else:
        conocen_sarlaft = 0
        pct_conoce_sarlaft = 0

    # ==========================================
    # EMPRESAS SIN ACTIVIDAD (últimos 30 días)
    # ==========================================
    hace_30_dias = hoy - relativedelta(days=30)
    empresas_activas_reciente = registros_visibles.filter(
        fecha_registro__gte=hace_30_dias
    ).values_list('empresa_id', flat=True).distinct()

    empresas_sin_actividad = empresas_visibles.filter(
        activo=True
    ).exclude(
        id__in=empresas_activas_reciente
    ).annotate(
        total_respuestas=Count('registros')
    ).order_by('-total_respuestas')[:10]

    # ==========================================
    # ACTIVIDAD RECIENTE
    # ==========================================
    ultimas_respuestas = registros_visibles.select_related('empresa').order_by('-fecha_registro')[:15]

    # ==========================================
    # LISTADO COMPLETO DE EMPRESAS
    # ==========================================
    from django.db.models import Max
    todas_empresas = empresas_visibles.filter(activo=True).annotate(
        total_respuestas=Count('registros'),
        ultima_respuesta=Max('registros__fecha_registro')
    ).order_by('-total_respuestas', 'nombre')

    return render(request, 'dashboard/metricas_globales.html', {
        # KPIs
        'total_empresas': total_empresas,
        'total_respuestas': total_respuestas,
        'respuestas_mes_actual': respuestas_mes_actual,
        'respuestas_mes_anterior': respuestas_mes_anterior,
        'variacion_mensual': variacion_mensual,
        'respuestas_anio': respuestas_anio,
        'promedio_por_empresa': promedio_por_empresa,

        # Top empresas
        'top_empresas': top_empresas,
        'top_empresas_labels': top_empresas_labels,
        'top_empresas_data': top_empresas_data,

        # Distribución tipo tercero
        'tipo_labels': tipo_labels,
        'tipo_data': tipo_data,

        # Distribución aliado
        'aliado_labels': aliado_labels,
        'aliado_data': aliado_data,

        # Tendencia mensual
        'tendencia_labels': tendencia_labels,
        'tendencia_data': tendencia_data,

        # Conocimiento SAGRILAFT
        'total_sagrilaft': total_sagrilaft,
        'conocen_sagrilaft': conocen_sagrilaft,
        'no_conocen_sagrilaft': no_conocen_sagrilaft,
        'pct_conoce_sagrilaft': pct_conoce_sagrilaft,

        # Conocimiento PTEE
        'total_ptee': total_ptee,
        'conocen_ptee': conocen_ptee,
        'no_conocen_ptee': no_conocen_ptee,
        'pct_conoce_ptee': pct_conoce_ptee,

        # Conocimiento SARLAFT
        'total_sarlaft': total_sarlaft,
        'conocen_sarlaft': conocen_sarlaft,
        'pct_conoce_sarlaft': pct_conoce_sarlaft,

        # Empresas sin actividad
        'empresas_sin_actividad': empresas_sin_actividad,

        # Actividad reciente
        'ultimas_respuestas': ultimas_respuestas,

        # Listado completo de empresas
        'todas_empresas': todas_empresas,

        # Fecha actual
        'fecha_reporte': hoy,
    })

# 2. SECCIÓN EMPRESAS Y CLIENTES 
@login_required
def lista_empresas(request):
    # 1. Obtener parámetros de la URL
    query = request.GET.get('q', '')
    filtro_aliado = request.GET.get('aliado', '')

    # 2. Query Base
    empresas = EmpresaCliente.objects.visibles_para(request.user).order_by('-created_at')

    # 3. Aplicar Filtros
    if query:
        # Busca por nombre O por slug (insensible a mayúsculas)
        empresas = empresas.filter(Q(nombre__icontains=query) | Q(slug__icontains=query))
    
    if filtro_aliado:
        empresas = empresas.filter(aliado=filtro_aliado)

    return render(request, 'dashboard/lista_empresas.html', {
        'empresas': empresas,
        'query': query,
        'filtro_aliado': filtro_aliado
    })

@login_required
def crear_empresa(request):
    if request.method == 'POST':
        form = EmpresaForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            form.save()
            return redirect('lista_empresas')
    else:
        form = EmpresaForm(user=request.user)
    return render(request, 'dashboard/crear_empresa.html', {'form': form})


@login_required
def editar_empresa(request, id):
    # Buscamos la empresa, si no existe devuelve error 404
    empresa = get_object_or_404(EmpresaCliente.objects.visibles_para(request.user), id=id)
    
    if request.method == 'POST':
        # 'instance=empresa' es la CLAVE: le dice a Django que actualice este registro, no que cree uno nuevo
        form = EmpresaForm(request.POST, request.FILES, instance=empresa, user=request.user)
        if form.is_valid():
            form.save()
            return redirect('lista_empresas')
    else:
        # Pre-llenamos el formulario con los datos actuales
        form = EmpresaForm(instance=empresa, user=request.user)

    # Reutilizamos la plantilla de crear, pero le pasamos la variable 'editar': True
    return render(request, 'dashboard/crear_empresa.html', {
        'form': form, 
        'empresa': empresa,
        'editar': True 
    })



def _conteo_pregunta(registros, pregunta):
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


@login_required
def ver_metricas(request, id):
    empresa = get_object_or_404(EmpresaCliente.objects.visibles_para(request.user), id=id)

    # Configuración personalizada de encuesta (si existe)
    config = empresa.config_encuesta or {}
    tipos_tercero_config = config.get('tipos_tercero', [])
    preguntas_seccion1 = config.get('preguntas_seccion1', [])

    # Crear mapeo de value -> label para tipos de tercero personalizados
    tipos_tercero_map = {t['value']: t['label'] for t in tipos_tercero_config} if tipos_tercero_config else {
        'CLIENTE': 'Cliente',
        'PROVEEDOR': 'Proveedor',
        'EMPLEADO': 'Empleado',
        'OTRO': 'Otro'
    }

    # 1. GESTIÓN DE AÑOS (VIGENCIAS)
    # Extraemos los años disponibles en los registros para llenar el selector
    anios_disponibles = empresa.registros.annotate(anio=ExtractYear('fecha_registro')).values_list('anio', flat=True).distinct().order_by('-anio')

    anio_actual = datetime.date.today().year

    # Intentamos obtener el año de la URL, si no, usamos el actual
    try:
        anio_seleccionado = int(request.GET.get('vigencia', anio_actual))
    except ValueError:
        anio_seleccionado = anio_actual

    # Aseguramos que el año actual aparezca en la lista aunque no haya registros aún
    lista_anios = list(anios_disponibles)
    if anio_actual not in lista_anios:
        lista_anios.insert(0, anio_actual)

    # 2. QUERYSET BASE (Filtrado por Año)
    # Todos los cálculos estadísticos se basan en este conjunto del año seleccionado
    registros_anio = empresa.registros.filter(fecha_registro__year=anio_seleccionado).order_by('-fecha_registro')
    total = registros_anio.count()

    # 3. FILTROS ADICIONALES (Solo para la Tabla Visual)
    # Estos filtros permiten buscar en la tabla sin afectar los gráficos globales del año
    f_tipo = request.GET.get('tipo')
    f_inicio = request.GET.get('fecha_inicio')
    f_fin = request.GET.get('fecha_fin')

    registros_tabla = registros_anio

    if f_tipo:
        registros_tabla = registros_tabla.filter(tipo_tercero=f_tipo)
    if f_inicio:
        registros_tabla = registros_tabla.filter(fecha_registro__date__gte=f_inicio)
    if f_fin:
        registros_tabla = registros_tabla.filter(fecha_registro__date__lte=f_fin)

    # Limitamos a 50 para no saturar el DOM, el resto se ve en "Ver Todos"
    registros_visuales = registros_tabla[:50]

    # 4. CÁLCULO DE GRÁFICOS Y KPIs

    # A) Demografía (Distribución por Tipo de Tercero)
    # NOTA: .order_by() vacío al final es CRÍTICO para limpiar el ordenamiento por fecha
    # y permitir que el annotate agrupe correctamente.
    data_distribucion = registros_anio.values('tipo_tercero').annotate(total=Count('id')).order_by()

    # Usar labels personalizados si existen
    labels_tipos = [tipos_tercero_map.get(item['tipo_tercero'], item['tipo_tercero']) for item in data_distribucion]
    data_tipos = [item['total'] for item in data_distribucion]

    # B) SAGRILAFT (Si aplica)
    # (B y D son las preguntas de la V1; la V2 se calcula en F)
    stats_sagrilaft = {}
    if empresa.tiene_sagrilaft and empresa.version_encuesta == V1:
        # Pregunta 5: Conocimiento del Sistema
        conocen = registros_anio.filter(respuestas_data__p5_sagrilaft_conoce='SI').count()
        no_conocen = total - conocen
        stats_sagrilaft['conocimiento'] = [conocen, no_conocen]

        # Pregunta 8: Canales de Denuncia
        saben_denunciar = registros_anio.filter(respuestas_data__p8_sagrilaft_denuncia='SI').count()
        no_saben = total - saben_denunciar
        stats_sagrilaft['denuncia'] = [saben_denunciar, no_saben]

    # C) SARLAFT (NUEVO - Si aplica)
    stats_sarlaft = {}
    if empresa.tiene_sarlaft:
        # Pregunta 5: Conocimiento del Sistema SARLAFT
        conocen_sar = registros_anio.filter(respuestas_data__p5_sarlaft_conoce='SI').count()
        no_conocen_sar = total - conocen_sar
        stats_sarlaft['conocimiento'] = [conocen_sar, no_conocen_sar]

        # Pregunta 8: Canales de Denuncia SARLAFT
        saben_denunciar_sar = registros_anio.filter(respuestas_data__p8_sarlaft_denuncia='SI').count()
        no_saben_sar = total - saben_denunciar_sar
        stats_sarlaft['denuncia'] = [saben_denunciar_sar, no_saben_sar]

    # D) PTEE (Si aplica)
    stats_ptee = {}
    if empresa.tiene_ptee and empresa.version_encuesta == V1:
        # Pregunta 9: Conocimiento del PTEE
        conocen_ptee = registros_anio.filter(respuestas_data__p9_ptee_conoce='SI').count()
        no_conocen_ptee = total - conocen_ptee
        stats_ptee['conocimiento'] = [conocen_ptee, no_conocen_ptee]

    # E) Preguntas adicionales de Sección 1 (si hay configuración personalizada)
    stats_preguntas_adicionales = []
    if preguntas_seccion1 and total > 0:
        for pregunta in preguntas_seccion1:
            nombre = pregunta.get('name', '')
            texto = pregunta.get('texto', '')
            si_count = registros_anio.filter(**{f'respuestas_data__{nombre}': 'SI'}).count()
            no_count = total - si_count
            stats_preguntas_adicionales.append({
                'nombre': nombre,
                'texto': texto,
                'si': si_count,
                'no': no_count
            })

    # F) Encuesta versión 2: una gráfica por pregunta, solo con registros de la V2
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
                    'titulo': titulo,
                    'preguntas': [_conteo_pregunta(registros_v2, p) for p in PREGUNTAS_V2[clave]],
                })
        bloques_v2.append({
            'titulo': 'Interés en capacitación (clientes y proveedores)',
            'preguntas': [_conteo_pregunta(registros_v2, PREGUNTA_CAPACITACION)],
        })

    # 5. RENDERIZADO
    return render(request, 'dashboard/metricas.html', {
        'bloques_v2': bloques_v2,
        'empresa': empresa,
        'total': total,
        'registros': registros_visuales,
        # Variables de contexto para filtros y años
        'lista_anios': lista_anios,
        'anio_seleccionado': anio_seleccionado,
        'filtros': {'tipo': f_tipo, 'inicio': f_inicio, 'fin': f_fin},
        # Datos para Chart.js
        'labels_tipos': labels_tipos,
        'data_tipos': data_tipos,
        'stats_sagrilaft': stats_sagrilaft,
        'stats_sarlaft': stats_sarlaft,
        'stats_ptee': stats_ptee,
        # Configuración personalizada
        'tipos_tercero_config': tipos_tercero_config,
        'stats_preguntas_adicionales': stats_preguntas_adicionales,
    })

@login_required
def ver_detalle_respuesta(request, id):
    registro = get_object_or_404(
        RegistroEncuesta.objects.filter(empresa__in=EmpresaCliente.objects.visibles_para(request.user)),
        id=id
    )
    return render(request, 'dashboard/detalle_respuesta.html', {
        'registro': registro,
        'empresa': registro.empresa
    })



@login_required
def ver_todos_registros(request, id):
    empresa = get_object_or_404(EmpresaCliente.objects.visibles_para(request.user), id=id)
    registros = empresa.registros.all().order_by('-fecha_registro')

    # Filtros
    f_tipo = request.GET.get('tipo')
    f_inicio = request.GET.get('fecha_inicio')
    f_fin = request.GET.get('fecha_fin')
    f_nombre = request.GET.get('nombre') # Filtro extra por nombre

    if f_tipo:
        registros = registros.filter(tipo_tercero=f_tipo)
    if f_inicio:
        registros = registros.filter(fecha_registro__date__gte=f_inicio)
    if f_fin:
        registros = registros.filter(fecha_registro__date__lte=f_fin)
    if f_nombre:
        registros = registros.filter(nombre_respondiente__icontains=f_nombre)

    # Paginación: Mostrar 50 por página
    paginator = Paginator(registros, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'dashboard/todos_registros.html', {
        'empresa': empresa,
        'page_obj': page_obj,
        'filtros': {'tipo': f_tipo, 'inicio': f_inicio, 'fin': f_fin, 'nombre': f_nombre}
    })



@login_required
def exportar_excel(request, id):
    # SEGURIDAD: Límite máximo de registros para evitar memory exhaustion
    MAX_EXPORT_RECORDS = 10000

    empresa = get_object_or_404(EmpresaCliente.objects.visibles_para(request.user), id=id)
    registros = empresa.registros.all().order_by('-fecha_registro')

    # Configuración personalizada de encuesta (si existe)
    config = empresa.config_encuesta or {}
    campos_seccion1 = config.get('campos_seccion1', [])
    preguntas_seccion1 = config.get('preguntas_seccion1', [])

    # 1. APLICAMOS LOS MISMOS FILTROS (Para exportar lo que se ve)
    f_tipo = request.GET.get('tipo')
    f_inicio = request.GET.get('fecha_inicio')
    f_fin = request.GET.get('fecha_fin')
    f_nombre = request.GET.get('nombre')

    if f_tipo:
        registros = registros.filter(tipo_tercero=f_tipo)
    if f_inicio:
        registros = registros.filter(fecha_registro__date__gte=f_inicio)
    if f_fin:
        registros = registros.filter(fecha_registro__date__lte=f_fin)
    if f_nombre:
        registros = registros.filter(nombre_respondiente__icontains=f_nombre)

    # SEGURIDAD: Aplicar límite máximo
    total_registros = registros.count()
    registros = list(registros[:MAX_EXPORT_RECORDS])

    # Columnas de preguntas: las de la versión actual de la empresa y, si hay
    # registros respondidos con otra versión, también las de esa (sin repetir).
    versiones = {empresa.version_encuesta} | {version_de_registro(r) for r in registros}
    modulos_activos = {
        'sagrilaft': empresa.tiene_sagrilaft,
        'sarlaft': empresa.tiene_sarlaft,
        'ptee': empresa.tiene_ptee,
    }
    columnas_preguntas = []  # [(encabezado, clave en respuestas_data)]
    claves_vistas = set()
    for version in (V1, V2):
        if version not in versiones:
            continue
        for modulo, prefijo, columnas in COLUMNAS_CSV[version]:
            if modulo is not None and not modulos_activos[modulo]:
                continue
            for clave, etiqueta in columnas:
                if clave not in claves_vistas:
                    claves_vistas.add(clave)
                    columnas_preguntas.append((f'{prefijo} - {etiqueta}', clave))

    # 2. PREPARAMOS EL ARCHIVO HTTP (Tipo CSV compatible con Excel)
    response = HttpResponse(content_type='text/csv')
    nombre_archivo = f"Reporte_{empresa.slug}_{request.GET.get('fecha_inicio', 'inicio')}_a_{request.GET.get('fecha_fin', 'fin')}.csv"
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'

    # IMPORTANTE: Esto agrega el BOM para que Excel reconozca tildes y ñ
    response.write(u'\ufeff'.encode('utf8'))

    # Usamos punto y coma (;) que es el estándar de Excel en español
    writer = csv.writer(response, delimiter=';')

    # 3. ESCRIBIMOS EL ENCABEZADO
    headers = [
        'ID', 'Fecha Registro', 'Tipo Tercero', 'Nombre / Razón Social',
        'Nombre del Diligenciante', 'Área', 'Cargo', 'IP Origen', 'Versión Encuesta'
    ]

    # Columnas de campos adicionales personalizados (ej: NIT/Cédula)
    for campo in campos_seccion1:
        headers.append(campo.get('label', campo.get('name', 'Campo')))

    # Columnas de preguntas adicionales personalizadas
    for pregunta in preguntas_seccion1:
        headers.append(pregunta.get('texto', pregunta.get('name', 'Pregunta'))[:50])

    # Columnas de las preguntas según versión y módulos contratados
    headers.extend(encabezado for encabezado, _ in columnas_preguntas)

    headers.append('Observaciones')
    writer.writerow(headers)

    # 4. ESCRIBIMOS LAS FILAS
    for reg in registros:
        data = reg.respuestas_data  # El JSON

        row = [
            reg.id,
            reg.fecha_registro.strftime("%d/%m/%Y %H:%M"),
            reg.tipo_tercero,
            reg.nombre_respondiente,
            data.get('nombre_contacto', '-'),
            reg.area,
            reg.cargo,
            reg.ip_origen,
            version_de_registro(reg),
        ]

        # Datos de campos adicionales personalizados
        for campo in campos_seccion1:
            row.append(data.get(campo.get('name', ''), '-'))

        # Datos de preguntas adicionales personalizadas
        for pregunta in preguntas_seccion1:
            row.append(data.get(pregunta.get('name', ''), '-'))

        row.extend(data.get(clave, '-') for _, clave in columnas_preguntas)

        row.append(data.get('observaciones', ''))

        writer.writerow(row)

    return response



# Función de seguridad: ¿Es superusuario?
def es_superusuario(user):
    return user.is_authenticated and user.is_superuser

@user_passes_test(es_superusuario, login_url='dashboard_home')
def usuarios_internos(request):
    usuarios = User.objects.all().order_by('-date_joined')
    
    if request.method == 'POST':
        form = NuevoUsuarioForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('usuarios_internos')
    else:
        form = NuevoUsuarioForm()

    return render(request, 'dashboard/usuarios.html', {
        'usuarios': usuarios,
        'form': form
    })

@user_passes_test(es_superusuario, login_url='dashboard_home')
def eliminar_usuario(request, id):
    # SEGURIDAD: Solo permitir eliminación vía POST
    if request.method != 'POST':
        return redirect('usuarios_internos')

    user_to_delete = get_object_or_404(User, id=id)
    # Evitar que te borres a ti mismo
    if user_to_delete.id != request.user.id:
        user_to_delete.delete()
    return redirect('usuarios_internos')

@login_required
def configuracion_global(request):
    # Aquí iría la configuración general del sistema
    return render(request, 'dashboard/seccion_en_construccion.html', {
        'titulo': 'Configuración Global',
        'descripcion': 'Parámetros generales del sistema, correos de notificación y seguridad.'
    })