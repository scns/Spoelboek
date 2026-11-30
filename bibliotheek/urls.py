from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from . import views

urlpatterns = [
    path("", views.collectie, name="collectie"),
    path("inloggen/", LoginView.as_view(template_name="login.html"), name="login"),
    path("uitloggen/", LogoutView.as_view(), name="logout"),
    path("kleur/nieuw/", views.filament_form, name="filament_nieuw"),
    path("kleur/<int:pk>/", views.detail, name="detail"),
    path("kleur/<int:pk>/bewerken/", views.filament_form, name="filament_bewerken"),
    path("kleur/<int:pk>/proefprint/", views.proefprint, name="proefprint"),
    path("kleur/<int:pk>/rol/", views.rol, name="rol_nieuw"),
    path("rol/<int:pk>/", views.rol_bewerken, name="rol_bewerken"),
    path("foto/<int:pk>/", views.foto, name="foto"),
    path("import/", views.catalogus, name="catalogus"),
    path("aankopen/", views.aankopen, name="aankopen"),
    path("aankopen/nieuw/", views.aankoop_nieuw, name="aankoop_nieuw"),
    path("leveranciers/", views.leveranciers, name="leveranciers"),
    path("leveranciers/nieuw/", views.leverancier_nieuw, name="leverancier_nieuw"),
]
