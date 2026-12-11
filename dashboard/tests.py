import csv
import io

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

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
