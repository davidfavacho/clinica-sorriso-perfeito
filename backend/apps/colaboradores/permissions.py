from rest_framework.permissions import BasePermission

from apps.usuarios.access import usuario_tem_permissao_individual


class PermissaoColaborador(BasePermission):
    """Autoriza o cadastro de colaboradores por permissões individuais."""

    message = "Você não possui permissão para realizar esta operação."

    def has_permission(self, request, view):
        usuario = request.user

        if not usuario or not usuario.is_authenticated or not usuario.is_active:
            return False

        if usuario.is_superuser:
            return True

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

        possui_permissao = usuario_tem_permissao_individual(
            usuario=usuario,
            app_label="colaboradores",
            modelo="colaborador",
            operacao=operacao,
        )

        # Quem possui change também pode consultar registros.
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            possui_permissao = possui_permissao or (
                usuario_tem_permissao_individual(
                    usuario=usuario,
                    app_label="colaboradores",
                    modelo="colaborador",
                    operacao="change",
                )
            )

        return possui_permissao
