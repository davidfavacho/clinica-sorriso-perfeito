from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.profissionais.access import obter_profissional_ativo
from apps.prontuarios.access import dentista_tem_vinculo_assistencial
from apps.usuarios.access import usuario_tem_permissao_clinica


class PermissaoArquivoClinico(BasePermission):
    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        if request.method not in SAFE_METHODS:
            return False

        if user.tipo not in {"ADMIN", "DENTISTA"}:
            return False

        if user.tipo == "DENTISTA" and not obter_profissional_ativo(user):
            return False

        # Exceção restrita: superusuário ADMIN ativo pode consultar
        # os metadados da galeria, sem receber permissões de escrita.
        if user.tipo == "ADMIN" and user.is_superuser:
            return True

        return usuario_tem_permissao_clinica(
            user, "documentacao_clinica", "arquivoclinico", "view"
        )

    def has_object_permission(self, request, view, obj):
        if not self.has_permission(request, view):
            return False

        if obj.status != "ATIVO" or obj.excluido_em is not None:
            return False

        user = request.user

        if user.tipo == "ADMIN":
            return True

        profissional = obter_profissional_ativo(user)
        if not profissional:
            return False

        return dentista_tem_vinculo_assistencial(
            prontuario_id=obj.prontuario_id,
            profissional=profissional,
        )


class PermissaoOperacaoArquivoClinico(BasePermission):
    """
    Exige permissão individual específica.
    Superusuários também precisam da permissão explícita.
    """

    def has_permission(self, request, view):
        user = request.user
        operacao = getattr(view, "operacao_permissao", None)

        if (
            not user
            or not user.is_authenticated
            or not user.is_active
            or user.tipo not in {"ADMIN", "DENTISTA"}
            or not operacao
        ):
            return False

        if user.tipo == "DENTISTA" and not obter_profissional_ativo(user):
            return False

        return usuario_tem_permissao_clinica(
            user,
            "documentacao_clinica",
            "arquivoclinico",
            operacao,
        )
