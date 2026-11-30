
from rest_framework.permissions import BasePermission, SAFE_METHODS


class PermissaoFinanceiro(BasePermission):
    """
    ADMIN: acesso completo.
    RECEP: acesso às operações financeiras permitidas.
    DENTISTA e AUXILIAR: sem acesso.
    """

    def has_permission(self, request, view):

        user = request.user

        if (
            not user
            or not user.is_authenticated
            or not user.is_active
        ):
            return False

        if user.is_superuser or user.tipo == "ADMIN":
            return True

        if user.tipo == "RECEP":
            return True

        return False

    def has_object_permission(self, request, view, obj):

        user = request.user

        if (
            not user
            or not user.is_authenticated
            or not user.is_active
        ):
            return False

        return (
            user.is_superuser
            or user.tipo in ["ADMIN", "RECEP"]
        )


class PermissaoCatalogoProcedimentos(BasePermission):
    """
    ADMIN: gerenciamento completo do catálogo.
    RECEP: somente consulta.
    DENTISTA e AUXILIAR: sem acesso.
    """

    def has_permission(self, request, view):

        user = request.user

        if (
            not user
            or not user.is_authenticated
            or not user.is_active
        ):
            return False

        if user.is_superuser or user.tipo == "ADMIN":
            return True

        if user.tipo == "RECEP":
            return request.method in SAFE_METHODS

        return False

    def has_object_permission(self, request, view, obj):

        return self.has_permission(request, view)
