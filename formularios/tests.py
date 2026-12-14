from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from empresas.models import EmpresaCliente
from .models import RegistroEncuesta


class EncuestaPublicaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.empresa = EmpresaCliente.objects.create(
            nombre='Empresa Prueba', slug='prueba', email_soporte='soporte@example.com',
        )
        self.url = reverse('ver_encuesta', args=['prueba'])
        self.datos = {
            'tipo_tercero': 'CLIENTE',
            'nombre': 'Cliente SAS',
            'nombre_contacto': 'Ana Gomez',
            'area': 'Compras',
            'cargo': 'Analista',
            'p5_sagrilaft_conoce': 'SI',
        }

    def test_guarda_el_nombre_del_diligenciante(self):
        self.client.post(self.url, self.datos)
        registro = RegistroEncuesta.objects.get()
        self.assertEqual(registro.respuestas_data['nombre_contacto'], 'Ana Gomez')
        self.assertEqual(registro.nombre_respondiente, 'Cliente SAS')

    def test_abrir_el_formulario_no_cuenta_para_el_limite(self):
        for _ in range(40):
            self.assertEqual(self.client.get(self.url).status_code, 200)
        # Después de 40 visitas, enviar sigue funcionando
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 302)

    def test_bloquea_envios_por_encima_del_limite(self):
        for _ in range(30):
            self.assertEqual(self.client.post(self.url, self.datos).status_code, 302)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 429)
        self.assertEqual(RegistroEncuesta.objects.count(), 30)
        # El formulario se puede seguir abriendo aunque los envíos estén bloqueados
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_v2_muestra_las_preguntas_nuevas(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, 'Ha escuchado hablar del SAGRILAFT implementado por nuestra empresa')
        self.assertContains(respuesta, 'name="v2_p13_interes_capacitacion"')
        self.assertNotContains(respuesta, 'name="p5_sagrilaft_conoce"')

    def test_v1_conserva_la_encuesta_original(self):
        self.empresa.version_encuesta = EmpresaCliente.VERSION_1
        self.empresa.tiene_ptee = True
        self.empresa.save()
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, 'name="p5_sagrilaft_conoce"')
        self.assertContains(respuesta, 'name="p12_ptee_corrupcion"')
        self.assertNotContains(respuesta, 'v2_')

    def test_v2_guarda_respuestas_version_y_capacitacion(self):
        datos = dict(self.datos, v2_p5_sagrilaft_escuchado='NO_RECUERDO', v2_p13_interes_capacitacion='SI')
        self.client.post(self.url, datos)
        registro = RegistroEncuesta.objects.get()
        self.assertEqual(registro.respuestas_data['version_encuesta'], 'V2')
        self.assertEqual(registro.respuestas_data['v2_p5_sagrilaft_escuchado'], 'NO_RECUERDO')
        self.assertEqual(registro.respuestas_data['v2_p13_interes_capacitacion'], 'SI')

    def test_capacitacion_no_se_guarda_si_no_es_cliente_ni_proveedor(self):
        datos = dict(self.datos, tipo_tercero='EMPLEADO', v2_p13_interes_capacitacion='SI')
        self.client.post(self.url, datos)
        registro = RegistroEncuesta.objects.get()
        self.assertNotIn('v2_p13_interes_capacitacion', registro.respuestas_data)

    def test_el_bloqueo_no_se_renueva_con_cada_intento(self):
        for _ in range(35):
            self.client.post(self.url, self.datos)
        # Simula el fin de la ventana: la clave vence y no la mantienen viva los intentos
        cache.delete('rate_limit:encuesta:127.0.0.1')
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 302)
