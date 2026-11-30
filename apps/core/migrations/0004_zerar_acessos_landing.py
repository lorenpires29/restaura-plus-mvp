from django.db import migrations


def zerar_acessos_anteriores(apps, schema_editor):
    """Inicia a contagem pública a partir do lançamento desta versão."""
    VisitaLanding = apps.get_model("core", "VisitaLanding")
    VisitaLanding.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_visita_landing_contato_interesse"),
    ]

    operations = [
        migrations.RunPython(
            zerar_acessos_anteriores,
            migrations.RunPython.noop,
        ),
    ]
