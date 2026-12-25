import json
import hashlib
import hmac
import logging
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import ensure_csrf_cookie, csrf_protect
from django.views.decorators.http import require_GET, require_POST

from .models import ControleSolicitacaoRecuperacao, Usuario

from .services import (
    PERMISSOES_DISPONIVEIS,
    PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA,
    PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL,
    PERMISSOES_ESPECIAIS_CONFIGURACOES,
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

        if (
            app,
            modelo,
            codename,
        ) in PERMISSOES_ESPECIAIS_CONFIGURACOES:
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


# Recuperação de senha
logger_recuperacao = logging.getLogger("usuarios.recuperacao_senha")

INTERVALO_RECUPERACAO_SEGUNDOS = 60


def _hash_identificador_recuperacao(tipo, valor):
    mensagem = f"{tipo}:{valor}".encode("utf-8")
    chave = settings.SECRET_KEY.encode("utf-8")

    return hmac.new(
        chave,
        mensagem,
        hashlib.sha256,
    ).hexdigest()


def _registrar_tentativa_recuperacao(tipo, valor):
    """
    Limita solicitações pelo identificador protegido.
    Não armazena e-mail ou endereço IP em texto puro.

    O bloqueio da linha existente serializa solicitações concorrentes
    para o mesmo identificador em bancos que oferecem SELECT FOR UPDATE.
    """

    chave_hash = _hash_identificador_recuperacao(tipo, valor)

    with transaction.atomic():
        controle, criado = (
            ControleSolicitacaoRecuperacao.objects.get_or_create(
                chave_hash=chave_hash,
            )
        )

        if not criado:
            controle = (
                ControleSolicitacaoRecuperacao.objects
                .select_for_update()
                .get(pk=chave_hash)
            )

        # O horário é obtido depois do bloqueio, para que uma requisição
        # concorrente veja a atualização confirmada pela requisição anterior.
        agora = timezone.now()

        if not criado:
            intervalo = agora - controle.solicitado_em

            if intervalo < timedelta(
                seconds=INTERVALO_RECUPERACAO_SEGUNDOS
            ):
                return False

            controle.save(update_fields=["solicitado_em"])

    return True


def _enviar_email_recuperacao(usuario):
    """
    Envia o link de recuperação sem revelar a existência da conta.
    """

    url_base = settings.PASSWORD_RESET_FRONTEND_URL

    if not url_base:
        logger_recuperacao.warning(
            "Recuperação não enviada: PASSWORD_RESET_FRONTEND_URL não configurada."
        )
        return

    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)

    separador = "&" if "?" in url_base else "?"
    link = f"{url_base}{separador}{urlencode({'uid': uid, 'token': token})}"

    mensagem = (
        f"Olá, {usuario.get_full_name() or usuario.email}.\n\n"
        "Recebemos uma solicitação para redefinir sua senha.\n\n"
        f"Acesse o link abaixo para criar uma nova senha:\n{link}\n\n"
        "Este link expira em 30 minutos e só pode ser utilizado uma vez.\n"
        "Se você não solicitou a recuperação, ignore esta mensagem.\n\n"
        "Clínica Sorriso Perfeito"
    )

    send_mail(
        subject="Recuperação de senha — Clínica Sorriso Perfeito",
        message=mensagem,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[usuario.email],
        fail_silently=False,
    )


@require_POST
@csrf_protect
def password_reset_request_view(request):
    try:
        dados = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"detail": "Requisição inválida."},
            status=400,
        )

    if not isinstance(dados, dict):
        return JsonResponse(
            {"detail": "Requisição inválida."},
            status=400,
        )

    email = str(dados.get("email", "")).strip().lower()

    if len(email) > 254:
        email = email[:254]

    ip = request.META.get("REMOTE_ADDR") or "desconhecido"

    permitido_email = _registrar_tentativa_recuperacao(
        "email",
        email or "vazio",
    )

    permitido_ip = _registrar_tentativa_recuperacao(
        "ip",
        ip,
    )

    resposta = {
        "detail": (
            "Se houver uma conta ativa com esse e-mail, "
            "você receberá instruções para redefinir sua senha."
        )
    }

    if not email or not permitido_email or not permitido_ip:
        return JsonResponse(resposta, status=200)

    usuario = Usuario.objects.filter(
        email__iexact=email,
        is_active=True,
    ).first()

    if usuario is None:
        return JsonResponse(resposta, status=200)

    try:
        _enviar_email_recuperacao(usuario)
    except Exception:
        logger_recuperacao.exception(
            "Falha no envio de e-mail de recuperação."
        )

    return JsonResponse(resposta, status=200)


@require_POST
@csrf_protect
def password_reset_confirm_view(request):
    try:
        dados = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"detail": "Requisição inválida."},
            status=400,
        )

    if not isinstance(dados, dict):
        return JsonResponse(
            {"detail": "Requisição inválida."},
            status=400,
        )

    uid = dados.get("uid", "")
    token = dados.get("token", "")
    nova_senha = dados.get("new_password", "")
    confirmacao = dados.get("confirm_password", "")

    if not all(
        isinstance(valor, str) and valor
        for valor in (uid, token, nova_senha, confirmacao)
    ):
        return JsonResponse(
            {"detail": "Informe todos os campos."},
            status=400,
        )

    if nova_senha != confirmacao:
        return JsonResponse(
            {"detail": "As senhas não coincidem."},
            status=400,
        )

    try:
        usuario_id = force_str(urlsafe_base64_decode(uid))
    except (
        TypeError,
        ValueError,
        OverflowError,
        UnicodeDecodeError,
    ):
        return JsonResponse(
            {"detail": "Link inválido ou expirado."},
            status=400,
        )

    try:
        with transaction.atomic():
            usuario = (
                Usuario.objects
                .select_for_update()
                .get(pk=usuario_id, is_active=True)
            )

            if not default_token_generator.check_token(usuario, token):
                return JsonResponse(
                    {"detail": "Link inválido ou expirado."},
                    status=400,
                )

            try:
                validate_password(nova_senha, user=usuario)
            except ValidationError as erro:
                return JsonResponse(
                    {"detail": erro.messages},
                    status=400,
                )

            usuario.set_password(nova_senha)
            usuario.save(update_fields=["password"])

    except (
        TypeError,
        ValueError,
        OverflowError,
        Usuario.DoesNotExist,
    ):
        return JsonResponse(
            {"detail": "Link inválido ou expirado."},
            status=400,
        )

    return JsonResponse({
        "detail": "Senha redefinida com sucesso. Você já pode entrar."
    })
