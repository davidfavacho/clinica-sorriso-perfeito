from rest_framework.permissions import BasePermission


class PermissaoGerenciamentoUsuarios(BasePermission):
    """
    Exige usuário autenticado e ativo, com autorização direta
    para gerenciar usuários, ou acesso de superusuário.
    """

    message = "Você não tem permissão para gerenciar usuários."

    def has_permission(self, request, view):
        usuario = request.user

        if not usuario or not usuario.is_authenticated:
            return False

        if not usuario.is_active:
            return False

        if usuario.is_superuser:
            return True

        return usuario.user_permissions.filter(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        ).exists()


class PermissaoGerenciamentoPermissoesIndividuais(BasePermission):
    """
    Autoriza o gerenciamento de permissões individuais.

    Exige superusuário ou gerenciar_usuarios atribuído
    diretamente à conta do usuário.
    """

    message = (
        "Você não possui autorização para gerenciar "
        "permissões individuais."
    )

    def has_permission(self, request, view):
        usuario = request.user

        if not usuario or not usuario.is_authenticated:
            return False

        if not usuario.is_active:
            return False

        if usuario.is_superuser:
            return True

        return usuario.user_permissions.filter(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        ).exists()
