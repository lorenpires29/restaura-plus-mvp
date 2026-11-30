from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0004_zerar_acessos_landing"),
    ]

    operations = [
        migrations.CreateModel(
            name="AcessoDemonstrativo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("acessado_em", models.DateTimeField(auto_now_add=True, verbose_name="acessado em")),
                ("usuario", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="acessos_demonstrativos", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "acesso demonstrativo",
                "verbose_name_plural": "acessos demonstrativos",
                "ordering": ["-acessado_em"],
            },
        ),
    ]
