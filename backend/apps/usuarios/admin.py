
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):

    model = Usuario

    ordering = ("email",)

    list_display = (
        "email",
        "first_name",
        "last_name",
        "tipo",
        "is_active",
        "is_staff",
    )

    list_filter = (
        "tipo",
        "is_active",
        "is_staff",
        "is_superuser",
    )

    search_fields = (
        "email",
        "first_name",
        "last_name",
        "telefone",
    )

    fieldsets = (
        ("Acesso", {
            "fields": ("email", "password")
        }),
        ("Informações pessoais", {
            "fields": (
                "first_name",
                "last_name",
                "telefone",
                "tipo",
            )
        }),
        ("Permissões", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Datas importantes", {
            "fields": (
                "last_login",
                "date_joined",
                "criado_em",
                "atualizado_em",
            )
        }),
    )

    add_fieldsets = (
        ("Cadastrar usuário", {
            "classes": ("wide",),
            "fields": (
                "email",
                "first_name",
                "last_name",
                "tipo",
                "telefone",
                "password1",
                "password2",
                "is_active",
                "is_staff",
            ),
        }),
    )
