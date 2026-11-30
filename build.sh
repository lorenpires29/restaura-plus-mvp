#!/usr/bin/env bash
# Build de produção do Restaura+ no Render.
# IMPORTANTE: builds/deploys nunca devem apagar ou recriar dados da aplicação.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --noinput

# A carga de dados demonstrativos é uma operação manual e explícita:
# python manage.py carregar_demo
# NÃO executar automaticamente no deploy: o comando faz flush por padrão.
