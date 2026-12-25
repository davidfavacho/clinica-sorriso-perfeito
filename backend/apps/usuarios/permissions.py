from rest_framework.permissions import BasePermission, SAFE_METHODS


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

    def has_object_permission(self, request, view, obj):
        """
        Impede que administradores comuns alterem superusuários
        ou desativem a própria conta.
        """
        ator = request.user

        if ator.is_superuser:
            return True

        if request.method in SAFE_METHODS:
            return True

        if obj.is_superuser:
            return False

        if obj.pk == ator.pk and "is_active" in request.data:
            valor = request.data.get("is_active")

            desativando = (
                valor is False
                or valor == 0
                or (
                    isinstance(valor, str)
                    and valor.strip().lower() in {
                        "false", "0", "no", "off"
                    }
                )
            )

            if desativando:
                return False

        return True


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
