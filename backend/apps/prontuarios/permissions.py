from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.profissionais.access import (
    dentista_tem_profissional_ativo,
    obter_profissional_ativo,
)
from apps.prontuarios.access import dentista_tem_vinculo_assistencial
from apps.usuarios.access import usuario_tem_permissao_clinica


class PermissaoProntuario(BasePermission):

    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        if request.method in SAFE_METHODS:
            if user.tipo == "ADMIN":
                return usuario_tem_permissao_clinica(
                    user, "prontuarios", "prontuario", "view"
                )

            if user.tipo == "DENTISTA":
                return (
                    dentista_tem_profissional_ativo(user)
                    and usuario_tem_permissao_clinica(
                        user, "prontuarios", "prontuario", "view"
                    )
                )

            return False

        if request.method in {"PUT", "PATCH"} and user.tipo == "DENTISTA":
            return (
                dentista_tem_profissional_ativo(user)
                and usuario_tem_permissao_clinica(
                    user, "prontuarios", "prontuario", "change"
                )
            )

        if request.method == "POST" and user.tipo == "DENTISTA":
            return (
                dentista_tem_profissional_ativo(user)
                and usuario_tem_permissao_clinica(
                    user, "prontuarios", "prontuario", "add"
                )
            )

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user

        if not self.has_permission(request, view):
            return False

        if user.tipo == "ADMIN":
            return True

        if user.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(user)
            return dentista_tem_vinculo_assistencial(
                prontuario_id=obj.pk,
                profissional=profissional,
            )

        return False


class PermissaoEvolucaoClinica(BasePermission):

    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        if request.method in SAFE_METHODS:
            if user.tipo not in {"ADMIN", "DENTISTA"}:
                return False

            if user.tipo == "DENTISTA" and not dentista_tem_profissional_ativo(user):
                return False

            return usuario_tem_permissao_clinica(
                user, "prontuarios", "evolucaoclinica", "view"
            )

        if request.method == "POST" and user.tipo == "DENTISTA":
            return (
                dentista_tem_profissional_ativo(user)
                and usuario_tem_permissao_clinica(
                    user, "prontuarios", "evolucaoclinica", "add"
                )
            )

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user

        if request.method not in SAFE_METHODS:
            return False

        if not self.has_permission(request, view):
            return False

        if user.tipo == "ADMIN":
            return True

        if user.tipo == "DENTISTA":
            return (
                obj.profissional.usuario_id == user.id
                and obj.profissional.ativo
            )

        return False
