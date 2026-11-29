from django.urls import path

from . import views

urlpatterns = [
    path("mfa/setup/", views.setup, name="admin-mfa-setup"),
    path("mfa/verify/", views.verify, name="admin-mfa-verify"),
]
