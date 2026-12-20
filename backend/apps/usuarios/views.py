import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_protect
from django.views.decorators.http import require_GET, require_POST

from .services import (
    PERMISSOES_DISPONIVEIS,
    PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA,
    PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL,
)


@require_GET
@ensure_csrf_cookie
def csrf_view(request):
    return JsonResponse({
        "detail": "Cookie CSRF inicializado."
    })


@require_POST
@csrf_protect
def login_view(request):
    try:
        dados = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"detail": "Requisição inválida."},
            status=400
        )

    email = str(dados.get("email", "")).strip()
    senha = dados.get("password", "")
    lembrar = dados.get("remember") is True

    if not email or not isinstance(senha, str) or not senha:
        return JsonResponse(
            {"detail": "Informe o e-mail e a senha."},
            status=400
        )

    usuario = authenticate(
        request,
        email=email,
        password=senha
    )

    if usuario is None:
        return JsonResponse(
            {"detail": "E-mail ou senha inválidos."},
            status=401
        )

    if not usuario.is_active:
        return JsonResponse(
            {"detail": "Usuário inativo."},
            status=403
        )

    login(request, usuario)

    if lembrar:
        request.session.set_expiry(60 * 60 * 24 * 14)
    else:
        request.session.set_expiry(0)

    return JsonResponse({
        "detail": "Login realizado com sucesso.",
        "usuario": {
            "id": usuario.id,
            "email": usuario.email,
            "nome": usuario.get_full_name() or usuario.email,
            "tipo": usuario.tipo,
            "tipo_display": usuario.get_tipo_display(),
            "is_superuser": usuario.is_superuser,
        }
    })


def _obter_permissoes_individuais(usuario):
    """
    Retorna somente permissões individuais pertencentes
    ao catálogo autorizado da aplicação.
    Permissões herdadas de grupos não são consideradas.
    """

    permissoes = usuario.user_permissions.select_related(
        "content_type"
    ).all()

    resultado = []

    for permissao in permissoes:
        app = permissao.content_type.app_label
        modelo = permissao.content_type.model
        codename = permissao.codename

        if (
            app == "usuarios"
            and modelo == "usuario"
            and codename == "gerenciar_usuarios"
        ):
            resultado.append(f"{app}.{codename}")
            continue

        if (
            app,
            modelo,
            codename,
        ) in PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA:
            resultado.append(f"{app}.{codename}")
            continue

        if (
            app,
            modelo,
            codename,
        ) in PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL:
            resultado.append(f"{app}.{codename}")
            continue

        operacao, separador, nome_modelo = codename.partition("_")

        if not separador or nome_modelo != modelo:
            continue

        operacoes_permitidas = (
            PERMISSOES_DISPONIVEIS
            .get(app, {})
            .get(modelo, set())
        )

        if operacao in operacoes_permitidas:
            resultado.append(f"{app}.{codename}")

    return sorted(set(resultado))


@require_GET
def me_view(request):
    if not request.user.is_authenticated:
        return JsonResponse(
            {"detail": "Autenticação necessária."},
            status=401
        )

    usuario = request.user

    if not usuario.is_active:
        logout(request)
        return JsonResponse(
            {"detail": "Usuário inativo."},
            status=401
        )

    return JsonResponse({
        "usuario": {
            "id": usuario.id,
            "email": usuario.email,
            "nome": usuario.get_full_name() or usuario.email,
            "tipo": usuario.tipo,
            "tipo_display": usuario.get_tipo_display(),
            "is_superuser": usuario.is_superuser,
            "permissoes": _obter_permissoes_individuais(usuario),
        }
    })


@require_POST
@csrf_protect
def logout_view(request):
    if not request.user.is_authenticated:
        return JsonResponse(
            {"detail": "Nenhuma sessão ativa."},
            status=401
        )

    logout(request)

    return JsonResponse({
        "detail": "Sessão encerrada com sucesso."
    })
