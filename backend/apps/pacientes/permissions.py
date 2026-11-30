from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.usuarios.access import usuario_tem_permissao_individual
from apps.profissionais.access import dentista_tem_profissional_ativo


class PermissaoPaciente(BasePermission):
    """
    Autoriza operações de pacientes por permissões individuais.

    Dentistas permanecem limitados à consulta de pacientes vinculados
    ao seu próprio atendimento e precisam de vínculo profissional ativo.
    """

    message = "Você não possui permissão para realizar esta operação."

    def has_permission(self, request, view):
        usuario = request.user

        if not usuario or not usuario.is_authenticated:
            return False

        if not usuario.is_active:
            return False

        if usuario.is_superuser:
            return True

        if usuario.tipo == "DENTISTA":
            if request.method not in SAFE_METHODS:
                return False

            if not dentista_tem_profissional_ativo(usuario):
                return False

            operacao = "view"

        else:
            operacoes = {
                "GET": "view",
                "HEAD": "view",
                "OPTIONS": "view",
                "POST": "add",
                "PUT": "change",
                "PATCH": "change",
                "DELETE": "change",
            }

            operacao = operacoes.get(request.method)

            if operacao is None:
                return False

        return usuario_tem_permissao_individual(
            usuario=usuario,
            app_label="pacientes",
            modelo="paciente",
            operacao=operacao,
        )
