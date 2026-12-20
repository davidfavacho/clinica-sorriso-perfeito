from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.usuarios.access import usuario_tem_permissao_individual
from apps.profissionais.access import dentista_tem_profissional_ativo


class PermissaoAgenda(BasePermission):

    message = "Você não possui permissão para realizar esta operação."

    def has_permission(self, request, view):

        user = request.user

        if not user or not user.is_authenticated:
            return False

        if not user.is_active:
            return False

        # O perfil DENTISTA mantém suas restrições,
        # mesmo quando a conta também é superusuária.
        if user.tipo == "DENTISTA":

            if not dentista_tem_profissional_ativo(user):
                return False

            if request.method in SAFE_METHODS:
                operacao = "view"

            elif request.method == "PATCH":
                operacao = "change"

            else:
                # Dentistas não podem cadastrar nem cancelar consultas.
                return False

            # Para dentistas, inclusive superusuários, a permissão
            # precisa estar atribuída diretamente à conta.
            codename = f"{operacao}_consulta"

            return user.user_permissions.filter(
                content_type__app_label="agenda",
                content_type__model="consulta",
                codename=codename,
            ).exists()

        # Superusuários de outros perfis mantêm o acesso administrativo.
        if user.is_superuser:
            return True

        # Cancelamento é uma autorização independente da edição.
        if request.method == "DELETE":
            return usuario_tem_permissao_individual(
                usuario=user,
                app_label="agenda",
                modelo="cancelamentoconsulta",
                operacao="add",
            )

        operacoes = {
            "GET": "view",
            "HEAD": "view",
            "OPTIONS": "view",
            "POST": "add",
            "PUT": "change",
            "PATCH": "change",
        }

        operacao = operacoes.get(request.method)

        if operacao is None:
            return False

        return usuario_tem_permissao_individual(
            usuario=user,
            app_label="agenda",
            modelo="consulta",
            operacao=operacao,
        )

    def has_object_permission(self, request, view, obj):

        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        # Dentistas só acessam consultas vinculadas ao próprio profissional.
        if user.tipo == "DENTISTA":
            return (
                dentista_tem_profissional_ativo(user)
                and obj.profissional.usuario_id == user.id
                and obj.profissional.ativo
            )

        if user.is_superuser:
            return True

        return True



class PermissaoProfissionaisAgenda(BasePermission):
    """
    Autoriza a consulta da lista reduzida de profissionais pela Agenda.
    Não concede acesso ao cadastro administrativo de profissionais.
    """

    message = "Você não possui permissão para consultar profissionais da Agenda."

    def has_permission(self, request, view):
        from apps.profissionais.access import obter_profissional_ativo

        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        # Dentistas, inclusive superusuários, só consultam o próprio cadastro.
        if user.tipo == "DENTISTA":
            return (
                obter_profissional_ativo(user) is not None
                and user.user_permissions.filter(
                    content_type__app_label="agenda",
                    content_type__model="consulta",
                    codename="view_consulta",
                ).exists()
            )

        if user.is_superuser:
            return True

        return (
            usuario_tem_permissao_individual(
                usuario=user,
                app_label="agenda",
                modelo="consulta",
                operacao="view",
            )
            or usuario_tem_permissao_individual(
                usuario=user,
                app_label="agenda",
                modelo="consulta",
                operacao="add",
            )
        )
