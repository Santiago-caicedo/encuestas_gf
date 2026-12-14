from django.db import migrations, models

OPCIONES_VERSION = [
    ('V1', 'Versión 1 – Encuesta original'),
    ('V2', 'Versión 2 – Conocimiento y capacitación'),
]


class Migration(migrations.Migration):

    dependencies = [
        ('empresas', '0005_empresacliente_solo_superadmin'),
    ]

    operations = [
        # Las empresas existentes conservan la encuesta que ya tenían (V1)...
        migrations.AddField(
            model_name='empresacliente',
            name='version_encuesta',
            field=models.CharField(choices=OPCIONES_VERSION, default='V1', max_length=10,
                                   verbose_name='Versión de la encuesta'),
        ),
        # ...y las que se creen de aquí en adelante arrancan con la V2.
        migrations.AlterField(
            model_name='empresacliente',
            name='version_encuesta',
            field=models.CharField(choices=OPCIONES_VERSION, default='V2', max_length=10,
                                   verbose_name='Versión de la encuesta'),
        ),
    ]
