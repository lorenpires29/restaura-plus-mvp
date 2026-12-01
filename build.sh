#!/usr/bin/env bash
# Build de produção do Restaura+.
# Preserva métricas e contatos. A base fictícia só é criada quando
# o PostgreSQL ainda não possui nenhum usuário; nunca executa flush.
set -o errexit

pip install -r requirements.txt
python manage.py migrate --noinput

python manage.py shell -c '
from django.core.management import call_command
from apps.core.models import Usuario

if Usuario.objects.exists():
    print("Base de usuários já existe; mantendo todos os dados atuais.")
else:
    print("Banco sem usuários: criando a base demonstrativa sem apagar dados existentes.")
    call_command("carregar_demo", "--sem-apagar")
'

python manage.py collectstatic --no-input
