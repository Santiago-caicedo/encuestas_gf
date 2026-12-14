# Sistema de Gestión de Riesgos SAGRILAFT/PTEE

## Descripción General

Sistema web para gestionar encuestas de cumplimiento normativo (SAGRILAFT, SARLAFT, PTEE) para empresas clientes. Desarrollado en Django con PostgreSQL.

## Stack Tecnológico

- **Backend:** Django 5.2.9
- **Base de datos:** PostgreSQL
- **Frontend:** Tailwind CSS (compilado localmente, ver "Build de CSS"), Chart.js, Font Awesome e Inter autohospedados en `static/`
- **Almacenamiento:** AWS S3 (producción), Local (desarrollo)
- **Servidor:** WSGI/ASGI

## Estructura del Proyecto

```
gestion_riesgos/
├── core/                    # Configuración central Django
│   ├── settings.py          # Configuración principal
│   ├── urls.py              # Rutas globales
│   ├── backends.py          # EmailBackend (login con email)
│   ├── auth_views.py        # Login seguro con rate limiting
│   └── security.py          # Sanitización XSS, rate limiting
├── empresas/                # App de empresas clientes
│   ├── models.py            # EmpresaCliente
│   └── migrations/
├── formularios/             # App de encuestas públicas
│   ├── models.py            # RegistroEncuesta
│   ├── views.py             # ver_encuesta_publica
│   └── templates/formularios/
├── dashboard/               # App de administración
│   ├── views.py             # Métricas, exportación, CRUD
│   ├── forms.py             # Formularios
│   └── templates/dashboard/
├── scripts/                 # Scripts de mantenimiento
│   ├── crear_prodesa.py     # Crear empresa con config personalizada
│   └── README_DEPLOY_PRODESA.md
├── static/                  # Archivos estáticos
├── media/                   # Logos de empresas
└── manage.py
```

## Modelos Principales

### EmpresaCliente (`empresas/models.py`)
```python
- nombre, slug (URL única)
- aliado: 'GFR' | 'LEGAL_SHIELD'
- logo, color_primario, email_soporte
- tiene_sagrilaft, tiene_sarlaft, tiene_ptee  # Módulos activos
- config_encuesta (JSONField)  # Configuración personalizada de encuesta
- version_encuesta: 'V1' | 'V2'  # Versión de la encuesta pública
- activo, created_at
```

### Versiones de encuesta (`formularios/encuestas.py`)
- **V1**: encuesta original; preguntas escritas a mano en `encuesta_publica.html` (claves `p5_sagrilaft_conoce`...). Las empresas creadas antes de la migración 0006 quedaron en V1.
- **V2**: conocimiento SAGRILAFT/PTEE + pregunta 13 de interés en capacitación (solo CLIENTE/PROVEEDOR). Preguntas, métricas y columnas del CSV salen del catálogo `PREGUNTAS_V2`; claves con prefijo `v2_`. Es el valor por defecto de las empresas nuevas.
- Cada registro guarda `respuestas_data['version_encuesta']` (si falta, es V1). El CSV incluye las columnas de todas las versiones presentes en los registros.
- SARLAFT no tiene preguntas V2: si está activo, se muestra el bloque SARLAFT de la V1.

### RegistroEncuesta (`formularios/models.py`)
```python
- empresa (FK -> EmpresaCliente)
- tipo_tercero: CLIENTE | PROVEEDOR | EMPLEADO | OTRO | (personalizados)
- nombre_respondiente, area, cargo
- respuestas_data (JSONField)  # Todas las respuestas dinámicas
- fecha_registro, ip_origen
```

## Encuestas Personalizadas

El campo `config_encuesta` en `EmpresaCliente` permite personalizar encuestas por empresa:

```json
{
  "tipos_tercero": [
    {"value": "CLIENTE", "label": "Cliente"},
    {"value": "COLABORADOR", "label": "Colaborador"}
  ],
  "campos_seccion1": [
    {"name": "nit_cedula", "label": "NIT o Cédula", "type": "text", "required": true}
  ],
  "preguntas_seccion1": [
    {"name": "tiene_programa_laft", "texto": "¿Cuenta con programa LA/FT?", "tipo": "si_no"}
  ]
}
```

- Empresas sin `config_encuesta` → Usan valores por defecto
- Las respuestas personalizadas van al `respuestas_data` (JSONField)

## URLs Principales

| Ruta | Vista | Descripción |
|------|-------|-------------|
| `/encuesta/<slug>/` | `ver_encuesta_publica` | Encuesta pública (sin auth) |
| `/` | `dashboard_home` | Inicio del dashboard |
| `/metricas-globales/` | `metricas_globales` | Dashboard global |
| `/empresas/` | `lista_empresas` | CRUD empresas |
| `/empresa/<id>/metricas/` | `ver_metricas` | Métricas por empresa |
| `/empresa/<id>/exportar/` | `exportar_excel` | Exportar CSV |
| `/empresa/<id>/tablero-pdf/?vigencia=AAAA` | `tablero_pdf` | Tablero estratégico en PDF (ReportLab) |
| `/usuarios/` | `usuarios_internos` | Gestión usuarios (superuser) |

## Seguridad Implementada

- **Rate Limiting:** Login (5 intentos/5 min), Encuestas (10/min por IP)
- **Sanitización XSS:** `sanitize_string()`, `sanitize_dict()` en `core/security.py`
- **CSRF:** Middleware activo
- **Sesiones:** Expiran en 30 min
- **Producción:** HTTPS forzado, HSTS, cookies seguras

## Comandos Útiles

```bash
# Entorno virtual (Windows)
./venv/Scripts/python.exe manage.py <comando>

# Entorno virtual (Linux/Mac)
source venv/bin/activate && python manage.py <comando>

# Migraciones
python manage.py makemigrations
python manage.py migrate

# Crear empresa con config personalizada
python manage.py shell -c "exec(open('scripts/crear_prodesa.py').read())"

# Ver config de una empresa
python manage.py shell -c "
from empresas.models import EmpresaCliente
import json
e = EmpresaCliente.objects.get(slug='prodesa')
print(json.dumps(e.config_encuesta, indent=2, ensure_ascii=False))
"
```

## Build de CSS (Tailwind)

Los estilos NO usan CDN (fallaba en redes corporativas de clientes). Tailwind se compila con Node a `static/css/tailwind.css`; Font Awesome, Inter y Chart.js viven copiados en `static/`.

```bash
# Tras añadir/cambiar clases de Tailwind en templates o en dashboard/forms.py:
npm run build:css        # compila y minifica
npm run watch:css        # modo watch durante desarrollo
```

- Config en `tailwind.config.js` (escanea templates y los .py de las apps, porque `dashboard/forms.py` define clases en widgets).
- `node_modules/` está en .gitignore; en una máquina nueva: `npm install` y luego `npm run build:css`.
- Los archivos generados en `static/` SÍ van al repo (el servidor no necesita Node).
- En deploy sigue haciendo falta `collectstatic` para subirlos a S3.

## Variables de Entorno (.env)

```
DEBUG=True
SECRET_KEY=...
ALLOWED_HOSTS=127.0.0.1,localhost
DB_NAME=sagrilaft_db
DB_USER=postgres
DB_PASSWORD=...
DB_HOST=localhost
DB_PORT=5432

# Producción (AWS S3)
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_STORAGE_BUCKET_NAME=vadomdata
```

## Tablero y reporte PDF

- `dashboard/tablero.py` → `calcular_tablero(empresa, anio)`: único cálculo de cifras; lo usan la página del tablero (`ver_metricas`) y el PDF. Cualquier indicador nuevo va aquí.
- `dashboard/reporte_pdf.py` → `generar_pdf_tablero()`: PDF con ReportLab (Python puro). Incluye resumen ejecutivo con semáforo, distribución por tercero, evolución mensual, una gráfica por pregunta y un anexo con los últimos 50 registros.
- ReportLab está fijado en 4.5.1 porque la 5.x exige Pillow 13 y el proyecto usa Pillow 12.

## Notas de Desarrollo

1. **JSONField es clave:** `respuestas_data` almacena respuestas dinámicas sin necesidad de migraciones
2. **Templates dinámicos:** Usan `{% if config %}` para renderizar campos personalizados
3. **Compatibilidad:** Empresas sin `config_encuesta` funcionan con valores por defecto
4. **Gráficos:** Chart.js renderiza datos pasados desde Django como `{{ data|safe }}`

## Deployment (AWS)

```bash
git pull origin main
source venv/bin/activate
python manage.py migrate
python manage.py collectstatic --noinput
sudo systemctl restart gunicorn
```
