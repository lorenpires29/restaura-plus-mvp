#!/usr/bin/env bash
# Executado no runtime, quando o Persistent Disk já está montado.
set -o errexit

python manage.py migrate --noinput
exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT}
