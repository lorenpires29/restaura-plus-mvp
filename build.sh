#!/usr/bin/env bash
# Build de demonstração do Restaura+ no Render.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --noinput

# Esta instância é exclusivamente demonstrativa: recria a base fictícia
# em cada deploy para garantir usuários e dados de apresentação conhecidos.
python manage.py carregar_demo
