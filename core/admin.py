from django.apps import apps
from django.contrib import admin

for model in apps.get_app_config("core").get_models():
    if model._meta.managed:
        admin.site.register(model)
