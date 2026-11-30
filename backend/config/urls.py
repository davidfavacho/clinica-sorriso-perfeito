
from django.contrib import admin
from django.urls import path, include


urlpatterns = [
    path("api/", include("apps.usuarios.urls")),
    path("admin/", admin.site.urls),

    # API de Pacientes
    path("api/", include("apps.pacientes.urls")),

    # API de Profissionais
    path("api/", include("apps.profissionais.urls")),
    # API de Colaboradores
    path("api/", include("apps.colaboradores.urls")),

    # API de Agenda
    path("api/", include("apps.agenda.urls")),
    path("api/", include("apps.solicitacoes.urls")),

    # API de Prontuários
    path("api/", include("apps.prontuarios.urls")),

    # API Financeira
    path("api/", include("apps.financeiro.urls")),

    # API de Odontograma
    path("api/", include("apps.odontograma.urls")),
]
