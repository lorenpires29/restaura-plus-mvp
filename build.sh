#!/usr/bin/env bash
# Build do Restaura+ sem apagar dados persistidos.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --noinput

# A carga demonstrativa é manual. carregar_demo executa flush por padrão
# e NÃO deve ser executado automaticamente em deploys.
