import csv
import io

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from empresas.models import EmpresaCliente
from formularios.models import RegistroEncuesta


class ExportarCsvTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('interno', password='x'))

    def exportar(self, empresa):
        respuesta = self.client.get(reverse('exportar_excel', args=[empresa.id]))
        texto = respuesta.content.decode('utf-8-sig')
        return list(csv.reader(io.StringIO(texto), delimiter=';'))

    def test_incluye_sarlaft_y_diligenciante(self):
        empresa = EmpresaCliente.objects.create(
            nombre='Financiera', slug='financiera', email_soporte='s@example.com',
            tiene_sagrilaft=False, tiene_sarlaft=True, tiene_ptee=False,
        )
        RegistroEncuesta.objects.create(
            empresa=empresa, tipo_tercero='CLIENTE', nombre_respondiente='Cliente SAS',
            area='Compras', cargo='Analista',
            respuestas_data={
                'nombre_contacto': 'Ana Gomez',
                'p5_sarlaft_conoce': 'SI',
                'p6_sarlaft_actualizado': 'NO_SOLICITADO',
                'p7_sarlaft_informado': 'NO',
                'p8_sarlaft_denuncia': 'SI',
                'observaciones': 'ninguna',
            },
        )
        encabezado, fila = self.exportar(empresa)
        datos = dict(zip(encabezado, fila))

        self.assertEqual(len(encabezado), len(fila))
        self.assertEqual(datos['Nombre del Diligenciante'], 'Ana Gomez')
        self.assertEqual(datos['SARLAFT - ¿Conoce Sistema?'], 'SI')
        self.assertEqual(datos['SARLAFT - ¿Datos Actualizados?'], 'NO_SOLICITADO')
        self.assertEqual(datos['SARLAFT - ¿Fue Informado?'], 'NO')
        self.assertEqual(datos['SARLAFT - ¿Conoce Canales Denuncia?'], 'SI')
        self.assertEqual(datos['Observaciones'], 'ninguna')
        self.assertFalse(any(c.startswith('SAGRILAFT') or c.startswith('PTEE') for c in encabezado))

    def test_csv_v2(self):
        empresa = EmpresaCliente.objects.create(
            nombre='Nueva', slug='nueva', email_soporte='s@example.com',
            tiene_sagrilaft=True, tiene_ptee=True,
        )
        RegistroEncuesta.objects.create(
            empresa=empresa, tipo_tercero='PROVEEDOR', nombre_respondiente='P',
            area='A', cargo='C',
            respuestas_data={
                'version_encuesta': 'V2',
                'v2_p5_sagrilaft_escuchado': 'NO_RECUERDO',
                'v2_p12_ptee_reporte': 'NO',
                'v2_p13_interes_capacitacion': 'SI',
            },
        )
        encabezado, fila = self.exportar(empresa)
        datos = dict(zip(encabezado, fila))

        self.assertEqual(len(encabezado), len(fila))
        self.assertEqual(datos['Versión Encuesta'], 'V2')
        self.assertEqual(datos['SAGRILAFT - 5. ¿Ha escuchado del SAGRILAFT?'], 'NO_RECUERDO')
        self.assertEqual(datos['PTEE - 12. ¿Sabe dónde consultar o reportar?'], 'NO')
        self.assertEqual(datos['Capacitación - 13. ¿Interesado en capacitación?'], 'SI')
        # Sin registros V1, no aparecen las columnas de la encuesta original
        self.assertNotIn('SAGRILAFT - ¿Conoce Sistema?', encabezado)

    def test_registro_antiguo_sin_diligenciante(self):
        empresa = EmpresaCliente.objects.create(
            nombre='Completa', slug='completa', email_soporte='s@example.com',
            tiene_sagrilaft=True, tiene_sarlaft=True, tiene_ptee=True,
        )
        RegistroEncuesta.objects.create(
            empresa=empresa, tipo_tercero='CLIENTE', nombre_respondiente='X',
            area='A', cargo='C', respuestas_data={'p5_sagrilaft_conoce': 'SI'},
        )
        encabezado, fila = self.exportar(empresa)
        datos = dict(zip(encabezado, fila))

        self.assertEqual(len(encabezado), len(fila))
        self.assertEqual(datos['Nombre del Diligenciante'], '-')
        self.assertEqual(datos['SAGRILAFT - ¿Conoce Sistema?'], 'SI')
        self.assertEqual(datos['SARLAFT - ¿Conoce Sistema?'], '-')


class MetricasTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('interno', password='x'))

    def crear(self, slug, version, respuestas):
        empresa = EmpresaCliente.objects.create(
            nombre=slug, slug=slug, email_soporte='s@example.com',
            version_encuesta=version, tiene_sagrilaft=True, tiene_sarlaft=True, tiene_ptee=True,
        )
        RegistroEncuesta.objects.create(
            empresa=empresa, tipo_tercero='CLIENTE', nombre_respondiente='X',
            area='A', cargo='C', respuestas_data=respuestas,
        )
        return empresa

    def test_metricas_v2(self):
        empresa = self.crear('nueva', 'V2', {
            'version_encuesta': 'V2', 'v2_p5_sagrilaft_escuchado': 'SI', 'v2_p13_interes_capacitacion': 'NO',
        })
        respuesta = self.client.get(reverse('ver_metricas', args=[empresa.id]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'id="datos-v2"')
        self.assertContains(respuesta, 'chartV2-v2_p13_interes_capacitacion')
        self.assertNotContains(respuesta, 'chartSagrilaftConoce')
        p5 = respuesta.context['bloques_v2'][0]['preguntas'][0]
        self.assertEqual(p5['conteos'], [1, 0, 0])

    def test_metricas_v1_sin_cambios(self):
        empresa = self.crear('vieja', 'V1', {'p5_sagrilaft_conoce': 'SI'})
        respuesta = self.client.get(reverse('ver_metricas', args=[empresa.id]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'chartSagrilaftConoce')
        self.assertNotContains(respuesta, 'datos-v2')

    def test_metricas_globales_cuentan_ambas_versiones(self):
        self.crear('vieja', 'V1', {'p5_sagrilaft_conoce': 'SI', 'p9_ptee_conoce': 'NO'})
        self.crear('nueva', 'V2', {
            'version_encuesta': 'V2', 'v2_p5_sagrilaft_escuchado': 'SI', 'v2_p9_ptee_escuchado': 'SI',
        })
        respuesta = self.client.get(reverse('metricas_globales'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['conocen_sagrilaft'], 2)
        self.assertEqual(respuesta.context['conocen_ptee'], 1)

    def test_pdf_v2(self):
        empresa = self.crear('nueva', 'V2', {
            'version_encuesta': 'V2', 'nombre_contacto': 'Ana & <b>Cía</b>',
            'v2_p5_sagrilaft_escuchado': 'SI', 'v2_p13_interes_capacitacion': 'NO',
        })
        anio = timezone.localtime(empresa.registros.get().fecha_registro).year
        respuesta = self.client.get(reverse('tablero_pdf', args=[empresa.id]), {'vigencia': anio})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta['Content-Type'], 'application/pdf')
        self.assertIn(f'Tablero_nueva_{anio}.pdf', respuesta['Content-Disposition'])
        self.assertTrue(respuesta.content.startswith(b'%PDF'))

    def test_pdf_v1_y_vigencia_sin_respuestas(self):
        empresa = self.crear('vieja', 'V1', {'p5_sagrilaft_conoce': 'SI'})
        url = reverse('tablero_pdf', args=[empresa.id])
        for vigencia in (timezone.now().year, 2001, 'no-es-un-anio'):
            respuesta = self.client.get(url, {'vigencia': vigencia})
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.content.startswith(b'%PDF'))

    def test_pdf_respeta_empresas_ocultas(self):
        empresa = self.crear('oculta', 'V2', {'version_encuesta': 'V2'})
        empresa.solo_superadmin = True
        empresa.save()
        respuesta = self.client.get(reverse('tablero_pdf', args=[empresa.id]))
        self.assertEqual(respuesta.status_code, 404)

    def test_tablero_tiene_boton_pdf(self):
        empresa = self.crear('vieja', 'V1', {'p5_sagrilaft_conoce': 'SI'})
        respuesta = self.client.get(reverse('ver_metricas', args=[empresa.id]), {'vigencia': 2025})
        self.assertContains(respuesta, reverse('tablero_pdf', args=[empresa.id]) + '?vigencia=2025')

    def test_formulario_de_empresa_ofrece_la_version(self):
        respuesta = self.client.get(reverse('crear_empresa'))
        self.assertContains(respuesta, 'name="version_encuesta"')
