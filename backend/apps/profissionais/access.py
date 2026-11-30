from apps.profissionais.models import Profissional


def obter_profissional_ativo(usuario):
    """
    Retorna o cadastro profissional ativo do dentista autenticado.

    Retorna None quando o usuário não estiver ativo, não for dentista
    ou não possuir um cadastro profissional ativo.
    """

    if not usuario or not getattr(usuario, "is_authenticated", False):
        return None

    if not getattr(usuario, "is_active", False):
        return None

    if getattr(usuario, "tipo", None) != "DENTISTA":
        return None

    return Profissional.objects.filter(
        usuario_id=usuario.pk,
        ativo=True
    ).first()


def dentista_tem_profissional_ativo(usuario):
    return obter_profissional_ativo(usuario) is not None
