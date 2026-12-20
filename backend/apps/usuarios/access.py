def usuario_tem_permissao_individual(
    usuario,
    app_label,
    modelo,
    operacao,
):
    """
    Verifica uma permissão individual atribuída diretamente ao usuário.

    Não considera permissões herdadas de grupos.
    Superusuários ativos possuem acesso total.
    """

    if not usuario or not getattr(usuario, "is_authenticated", False):
        return False

    if not getattr(usuario, "is_active", False):
        return False

    if getattr(usuario, "is_superuser", False):
        return True

    codename = f"{operacao}_{modelo}"

    return usuario.user_permissions.filter(
        content_type__app_label=app_label,
        content_type__model=modelo,
        codename=codename,
    ).exists()


def usuario_tem_permissao_clinica(
    usuario,
    app_label,
    modelo,
    operacao,
):
    """
    Verifica permissão clínica atribuída diretamente ao usuário.

    Não concede privilégios automáticos a superusuários
    e não considera permissões herdadas de grupos.
    """

    if not usuario or not getattr(usuario, "is_authenticated", False):
        return False

    if not getattr(usuario, "is_active", False):
        return False

    if app_label not in {"prontuarios", "odontograma", "documentacao_clinica"}:
        return False

    codename = f"{operacao}_{modelo}"

    return usuario.user_permissions.filter(
        content_type__app_label=app_label,
        content_type__model=modelo,
        codename=codename,
    ).exists()
