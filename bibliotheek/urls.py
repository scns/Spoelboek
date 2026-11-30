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
    path("rollen/", views.rollen, name="rollen"),
    path("rol/<int:pk>/", views.rol_bewerken, name="rol_bewerken"),
    path("rol/<int:pk>/label/", views.rol_label, name="rol_label"),
    path("foto/<int:pk>/", views.foto, name="foto"),
    path("import/", views.catalogus, name="catalogus"),
    path("logboek/", views.logboek, name="logboek"),
    path("financien/", views.financien, name="financien"),
    path("aankopen/", views.aankopen, name="aankopen"),
    path("aankopen/nieuw/", views.aankoop_form, name="aankoop_nieuw"),
    path("aankopen/<int:pk>/bewerken/", views.aankoop_form, name="aankoop_bewerken"),
    path("aankopen/<int:bron_pk>/dupliceren/", views.aankoop_form, name="aankoop_dupliceren"),
    path("leveranciers/", views.leveranciers, name="leveranciers"),
    path("leveranciers/nieuw/", views.leverancier_nieuw, name="leverancier_nieuw"),
    path("kleur/<int:pk>/verwijderen/", views.record_verwijderen, {"soort": "kleur"}, name="filament_verwijderen"),
    path("rol/<int:pk>/verwijderen/", views.record_verwijderen, {"soort": "rol"}, name="rol_verwijderen"),
    path("proefprint/<int:pk>/verwijderen/", views.record_verwijderen, {"soort": "proefprint"}, name="proefprint_verwijderen"),
    path("aankopen/<int:pk>/verwijderen/", views.record_verwijderen, {"soort": "aankoop"}, name="aankoop_verwijderen"),
    path("leveranciers/<int:pk>/verwijderen/", views.record_verwijderen, {"soort": "leverancier"}, name="leverancier_verwijderen"),
]
