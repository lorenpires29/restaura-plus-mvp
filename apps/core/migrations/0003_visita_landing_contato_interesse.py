# Generated for public landing page metrics and contact leads.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0002_initial")]

    operations = [
        migrations.CreateModel(
            name="VisitaLanding",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("criada_em", models.DateTimeField(auto_now_add=True, verbose_name="acessada em")),
            ],
            options={"verbose_name": "acesso à landing page", "verbose_name_plural": "acessos à landing page", "ordering": ["-criada_em"]},
        ),
        migrations.CreateModel(
            name="ContatoInteresse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nome", models.CharField(max_length=140, verbose_name="nome")),
                ("email", models.EmailField(max_length=254, verbose_name="e-mail")),
                ("telefone", models.CharField(blank=True, max_length=30, verbose_name="telefone / WhatsApp")),
                ("organizacao", models.CharField(blank=True, max_length=160, verbose_name="organização")),
                ("interesse", models.CharField(choices=[("PRODUTOR", "Produtor rural"), ("EMPRESA", "Empresa"), ("BANCO", "Banco / instituição financeira"), ("FUNDACAO", "Fundação / instituto"), ("PARCEIRO", "Parceiro técnico"), ("OUTRO", "Outro")], max_length=20, verbose_name="perfil de interesse")),
                ("mensagem", models.TextField(max_length=2000, verbose_name="mensagem")),
                ("situacao", models.CharField(choices=[("NOVO", "Novo"), ("CONTATADO", "Em contato"), ("CONCLUIDO", "Concluído")], default="NOVO", max_length=20, verbose_name="situação")),
                ("criado_em", models.DateTimeField(auto_now_add=True, verbose_name="recebido em")),
            ],
            options={"verbose_name": "contato de interesse", "verbose_name_plural": "contatos de interesse", "ordering": ["-criado_em"]},
        ),
    ]
