from django.apps import apps
from django.contrib import admin

for modelo in apps.get_app_config("financiamento").get_models():
    admin.site.register(modelo)
