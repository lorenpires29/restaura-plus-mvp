#!/usr/bin/env bash
# Build de produção do Restaura+.
# Não recriar nem limpar o banco durante deploys: métricas e contatos
# precisam ser preservados entre publicações.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --noinput
