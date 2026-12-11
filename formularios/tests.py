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

    def test_el_bloqueo_no_se_renueva_con_cada_intento(self):
        for _ in range(35):
            self.client.post(self.url, self.datos)
        # Simula el fin de la ventana: la clave vence y no la mantienen viva los intentos
        cache.delete('rate_limit:encuesta:127.0.0.1')
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 302)
