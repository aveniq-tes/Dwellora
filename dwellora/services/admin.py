from django.contrib import admin
from unfold.admin import ModelAdmin

from .models import Service


@admin.register(Service)
class ServiceAdmin(ModelAdmin):
    list_display = ("profile", "service_type")
    list_filter = ("service_type",)
    search_fields = ("profile__username", "profile__email", "description")
