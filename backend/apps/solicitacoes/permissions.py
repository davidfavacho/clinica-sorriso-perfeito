from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.usuarios.access import usuario_tem_permissao_individual


class PermissaoSolicitacao(BasePermission):
    message = "Você não possui permissão para realizar esta operação."

    def has_permission(self, request, view):
        if request.method == "POST":
            return True

        user = request.user
        if (
            not user
            or not user.is_authenticated
            or not user.is_active
            or user.tipo not in {"ADMIN", "RECEP"}
        ):
            return False

        if request.method in SAFE_METHODS:
            operacao = "view"
        elif request.method == "PATCH":
            operacao = "change"
        else:
            return False

        return usuario_tem_permissao_individual(
            usuario=user,
            app_label="solicitacoes",
            modelo="solicitacaoagendamento",
            operacao=operacao,
        )

class PermissaoConfirmarSolicitacao(BasePermission):
    message = "Você não possui permissão para confirmar solicitações e criar consultas."

    def has_permission(self, request, view):
        user = request.user

        if (
            request.method != "POST"
            or not user
            or not user.is_authenticated
            or not user.is_active
            or user.tipo not in {"ADMIN", "RECEP"}
        ):
            return False

        pode_alterar_solicitacao = usuario_tem_permissao_individual(
            usuario=user,
            app_label="solicitacoes",
            modelo="solicitacaoagendamento",
            operacao="change",
        )

        pode_criar_consulta = usuario_tem_permissao_individual(
            usuario=user,
            app_label="agenda",
            modelo="consulta",
            operacao="add",
        )

        return pode_alterar_solicitacao and pode_criar_consulta

