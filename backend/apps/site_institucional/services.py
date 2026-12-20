from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.usuarios.access import usuario_tem_permissao_individual

from apps.site_institucional.models import (
    _permitir_gravacao_conteudo,
    ConteudoInstitucional,
    VersaoConteudoInstitucional,
    HistoricoConteudoInstitucional,
)


APP_LABEL = "site_institucional"
MODELO_CONTEUDO = "conteudoinstitucional"
MODELO_HISTORICO = "historicoconteudoinstitucional"


def _validar_usuario(
    usuario,
    *,
    modelo=None,
    operacao=None,
    codename=None,
    modelo_codename=MODELO_CONTEUDO,
):
    """
    Recarrega o usuário ativo e valida uma permissão individual.

    Permissões padrão usam usuario_tem_permissao_individual.
    Permissões especiais usam o codename exato do modelo informado.
    Grupos não concedem acesso.
    """
    if not usuario or not getattr(usuario, "pk", None):
        raise PermissionDenied("Usuário não autenticado.")

    User = get_user_model()

    try:
        atual = User.objects.select_for_update().get(pk=usuario.pk)
    except User.DoesNotExist:
        raise PermissionDenied("Usuário não encontrado.")

    if not atual.is_active:
        raise PermissionDenied("O usuário está inativo.")

    if codename:
        permitido = atual.is_superuser or atual.user_permissions.filter(
            content_type__app_label=APP_LABEL,
            content_type__model=modelo_codename,
            codename=codename,
        ).exists()
    else:
        permitido = usuario_tem_permissao_individual(
            usuario=atual,
            app_label=APP_LABEL,
            modelo=modelo,
            operacao=operacao,
        )

    if not permitido:
        raise PermissionDenied(
            "Você não possui permissão para realizar esta operação."
        )

    return atual


def _validar_dados(dados):
    if not isinstance(dados, dict):
        raise ValidationError({
            "dados": "Os dados do conteúdo devem ser um objeto JSON."
        })

    return dados


def _validar_titulo(titulo):
    if not isinstance(titulo, str):
        raise ValidationError({
            "titulo": "O título deve ser um texto."
        })

    titulo = titulo.strip()

    if not titulo:
        raise ValidationError({
            "titulo": "O título não pode ficar vazio."
        })

    if len(titulo) > 180:
        raise ValidationError({
            "titulo": "O título deve ter no máximo 180 caracteres."
        })

    return titulo


def _obter_conteudo_bloqueado(conteudo_id):
    try:
        return ConteudoInstitucional.objects.select_for_update().get(
            pk=conteudo_id
        )
    except (
        ConteudoInstitucional.DoesNotExist,
        TypeError,
        ValueError,
    ):
        raise ValidationError("Conteúdo institucional não encontrado.")


def _obter_versao_bloqueada(conteudo, versao_id):
    try:
        return VersaoConteudoInstitucional.objects.select_for_update().get(
            pk=versao_id,
            conteudo=conteudo,
        )
    except (
        VersaoConteudoInstitucional.DoesNotExist,
        TypeError,
        ValueError,
    ):
        raise ValidationError(
            "A versão informada não pertence a este conteúdo."
        )


def _proxima_versao(conteudo):
    """
    Incrementa o contador com o conteúdo bloqueado pela transação.
    A constraint única do banco também protege o par conteúdo/número.
    """
    conteudo.controle_versao += 1
    return conteudo.controle_versao


def _criar_versao(*, conteudo, usuario, dados):
    dados = _validar_dados(dados)

    versao = VersaoConteudoInstitucional(
        conteudo=conteudo,
        numero=_proxima_versao(conteudo),
        dados=dados,
        status=VersaoConteudoInstitucional.Status.RASCUNHO,
        criado_por=usuario,
    )
    versao.full_clean()
    versao.save()

    conteudo.full_clean()
    with _permitir_gravacao_conteudo():
        conteudo.save()

    return versao


def _registrar_historico(
    *,
    conteudo,
    usuario,
    tipo_evento,
    descricao,
    versao=None,
    campos_alterados=None,
    dados_anteriores=None,
    dados_novos=None,
):
    historico = HistoricoConteudoInstitucional(
        conteudo=conteudo,
        versao=versao,
        usuario=usuario,
        tipo_evento=tipo_evento,
        descricao=descricao,
        campos_alterados=campos_alterados or [],
        dados_anteriores=dados_anteriores,
        dados_novos=dados_novos or {},
    )
    historico.full_clean()
    historico.save()
    return historico


def _resumo_conteudo(conteudo):
    return {
        "tipo": conteudo.tipo,
        "chave": conteudo.chave,
        "titulo": conteudo.titulo,
        "status": conteudo.status,
        "versao_publicada_id": conteudo.versao_publicada_id,
        "controle_versao": conteudo.controle_versao,
    }



def _aplicar_imagens_a_versao(
    *,
    versao,
    usuario,
    imagens=None,
    versao_origem=None,
):
    """Aplica a seleção de imagens à nova versão do conteúdo."""
    from apps.site_institucional import image_services

    if imagens is None:
        if versao_origem is not None:
            image_services.copiar_vinculos_para_nova_versao(
                versao_origem=versao_origem,
                nova_versao=versao,
                validar_armazenamento=False,
            )
        return

    if not isinstance(imagens, list):
        raise ValidationError({"imagens": "Informe uma lista válida."})

    for item in imagens:
        if not isinstance(item, dict):
            raise ValidationError({
                "imagens": "Cada item deve ser um objeto."
            })

        if set(item) - {"versao_imagem_id", "campo", "posicao"}:
            raise ValidationError({
                "imagens": "A seleção contém campos não permitidos."
            })

        imagem_id = item.get("versao_imagem_id")
        campo = item.get("campo")
        posicao = item.get("posicao", 0)

        if (
            isinstance(imagem_id, bool)
            or not isinstance(imagem_id, int)
            or imagem_id <= 0
        ):
            raise ValidationError({
                "imagens": "Informe uma versão de imagem válida."
            })

        if not isinstance(campo, str) or not campo.strip():
            raise ValidationError({
                "imagens": "Informe o campo associado à imagem."
            })

        image_services.vincular_imagem_a_versao_conteudo(
            versao_conteudo_id=versao.pk,
            versao_imagem_id=imagem_id,
            usuario=usuario,
            campo=campo,
            posicao=posicao,
        )


def criar_conteudo(
    *,
    usuario,
    tipo,
    chave,
    titulo,
    dados,
    imagens=None,
):
    """
    Cria um conteúdo e sua primeira versão em rascunho.
    Nada é publicado automaticamente.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="add",
        )
        dados = _validar_dados(dados)
        titulo = _validar_titulo(titulo)

        # O título integra a versão, não apenas o cadastro principal.
        dados = dados.copy()
        dados["titulo"] = titulo

        conteudo = ConteudoInstitucional(
            tipo=tipo,
            chave=chave,
            titulo=titulo,
            status=ConteudoInstitucional.Status.RASCUNHO,
            controle_versao=0,
            criado_por=usuario_atual,
            atualizado_por=usuario_atual,
        )
        conteudo.full_clean()
        with _permitir_gravacao_conteudo():
            conteudo.save()

        versao = _criar_versao(
            conteudo=conteudo,
            usuario=usuario_atual,
            dados=dados,
        )

        _aplicar_imagens_a_versao(
            versao=versao,
            usuario=usuario_atual,
            imagens=imagens,
        )

        _registrar_historico(
            conteudo=conteudo,
            versao=versao,
            usuario=usuario_atual,
            tipo_evento=HistoricoConteudoInstitucional.TipoEvento.CRIACAO,
            descricao="Conteúdo institucional criado como rascunho.",
            campos_alterados=["tipo", "chave", "titulo", "dados"],
            dados_novos={
                "conteudo": _resumo_conteudo(conteudo),
                "versao": versao.numero,
                "dados": versao.dados,
            },
        )

        return conteudo


def salvar_rascunho(
    *,
    conteudo_id,
    usuario,
    dados,
    titulo=None,
    imagens=None,
):
    """
    Cria uma nova versão em rascunho sem modificar a versão publicada.
    Cada salvamento gera uma versão independente e imutável.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="change",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status == ConteudoInstitucional.Status.ARQUIVADO:
            raise ValidationError(
                "Não é possível editar um conteúdo arquivado. "
                "Restaure-o primeiro."
            )

        dados = _validar_dados(dados)
        dados = dados.copy()

        # Prioridade do título:
        # 1. Argumento explícito.
        # 2. Título enviado dentro dos dados.
        # 3. Título do rascunho mais recente.
        # 4. Título atualmente registrado no conteúdo.
        if titulo is not None:
            titulo_rascunho = titulo
        elif "titulo" in dados:
            titulo_rascunho = dados["titulo"]
        else:
            ultimo_rascunho = (
                VersaoConteudoInstitucional.objects
                .filter(
                    conteudo=conteudo,
                    status=VersaoConteudoInstitucional.Status.RASCUNHO,
                )
                .order_by("-numero")
                .first()
            )

            if ultimo_rascunho:
                titulo_rascunho = ultimo_rascunho.dados.get(
                    "titulo",
                    conteudo.titulo,
                )
            else:
                titulo_rascunho = conteudo.titulo

        titulo_rascunho = _validar_titulo(titulo_rascunho)
        dados["titulo"] = titulo_rascunho

        dados_anteriores = _resumo_conteudo(conteudo)
        campos_alterados = ["dados"]

        if titulo_rascunho != conteudo.titulo:
            campos_alterados.append("titulo")

        # Não atualizar conteudo.titulo aqui: ele representa o
        # título da versão atualmente publicada.
        conteudo.atualizado_por = usuario_atual
        with _permitir_gravacao_conteudo():
            conteudo.save(update_fields=["atualizado_por", "atualizado_em"])

        versao_origem = (
            VersaoConteudoInstitucional.objects
            .filter(
                conteudo=conteudo,
                status=VersaoConteudoInstitucional.Status.RASCUNHO,
            )
            .order_by("-numero")
            .first()
        )

        if versao_origem is None:
            versao_origem = conteudo.versao_publicada

        versao = _criar_versao(
            conteudo=conteudo,
            usuario=usuario_atual,
            dados=dados,
        )

        _aplicar_imagens_a_versao(
            versao=versao,
            usuario=usuario_atual,
            imagens=imagens,
            versao_origem=versao_origem,
        )

        _registrar_historico(
            conteudo=conteudo,
            versao=versao,
            usuario=usuario_atual,
            tipo_evento=HistoricoConteudoInstitucional.TipoEvento.RASCUNHO,
            descricao="Nova versão de rascunho salva.",
            campos_alterados=campos_alterados,
            dados_anteriores=dados_anteriores,
            dados_novos={
                "conteudo": _resumo_conteudo(conteudo),
                "versao": versao.numero,
                "dados": versao.dados,
            },
        )

        return versao


def publicar_versao(
    *,
    conteudo_id,
    versao_id,
    usuario,
):
    """
    Publica uma versão de rascunho.

    A versão nova, o ponteiro do conteúdo e a substituição da versão
    anterior são atualizados dentro da mesma transação.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            codename="publicar_conteudo",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status == ConteudoInstitucional.Status.ARQUIVADO:
            raise ValidationError(
                "Não é possível publicar um conteúdo arquivado."
            )

        nova_versao = _obter_versao_bloqueada(
            conteudo,
            versao_id,
        )

        if nova_versao.status != VersaoConteudoInstitucional.Status.RASCUNHO:
            raise ValidationError(
                "Somente versões em rascunho podem ser publicadas."
            )

        dados_anteriores = _resumo_conteudo(conteudo)
        versao_anterior = None

        if conteudo.versao_publicada_id:
            versao_anterior = VersaoConteudoInstitucional.objects.select_for_update().get(
                pk=conteudo.versao_publicada_id,
                conteudo=conteudo,
            )

            if versao_anterior.status != VersaoConteudoInstitucional.Status.PUBLICADA:
                raise ValidationError(
                    "A versão atualmente vinculada não está publicada."
                )

        # A publicação não pode apontar para imagens arquivadas ou ausentes.
        from apps.site_institucional.image_services import (
            validar_imagens_para_publicacao,
        )

        validar_imagens_para_publicacao(versao_conteudo=nova_versao)

        agora = timezone.now()

        # Primeiro publica a nova versão para que o conteúdo possa apontar
        # para ela sem violar a validação do modelo.
        nova_versao.status = VersaoConteudoInstitucional.Status.PUBLICADA
        nova_versao.publicado_em = agora
        nova_versao.full_clean()
        nova_versao.save()

        titulo_anterior = conteudo.titulo
        titulo_publicado = _validar_titulo(
            nova_versao.dados.get("titulo", conteudo.titulo)
        )

        conteudo.titulo = titulo_publicado
        conteudo.versao_publicada = nova_versao
        conteudo.status = ConteudoInstitucional.Status.PUBLICADO
        conteudo.publicado_em = agora
        conteudo.arquivado_em = None
        conteudo.atualizado_por = usuario_atual
        conteudo.full_clean()
        with _permitir_gravacao_conteudo():
            conteudo.save()

        # A versão anterior só é substituída depois da troca do ponteiro.
        if versao_anterior:
            versao_anterior.status = (
                VersaoConteudoInstitucional.Status.SUBSTITUIDA
            )
            versao_anterior.full_clean()
            versao_anterior.save()

        _registrar_historico(
            conteudo=conteudo,
            versao=nova_versao,
            usuario=usuario_atual,
            tipo_evento=HistoricoConteudoInstitucional.TipoEvento.PUBLICACAO,
            descricao="Nova versão do conteúdo publicada.",
            campos_alterados=[
                "status",
                "versao_publicada",
                "publicado_em",
                *(
                    ["titulo"]
                    if titulo_anterior != titulo_publicado
                    else []
                ),
            ],
            dados_anteriores=dados_anteriores,
            dados_novos={
                "conteudo": _resumo_conteudo(conteudo),
                "titulo_publicado": titulo_publicado,
                "versao_publicada": nova_versao.numero,
                "versao_substituida": (
                    versao_anterior.numero if versao_anterior else None
                ),
            },
        )

        return conteudo


def despublicar_conteudo(
    *,
    conteudo_id,
    usuario,
):
    """
    Retira o conteúdo do ar, preservando a versão publicada e seu histórico.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            codename="publicar_conteudo",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status != ConteudoInstitucional.Status.PUBLICADO:
            raise ValidationError(
                "Somente conteúdos publicados podem ser despublicados."
            )

        dados_anteriores = _resumo_conteudo(conteudo)

        conteudo.status = ConteudoInstitucional.Status.DESPUBLICADO
        conteudo.atualizado_por = usuario_atual
        conteudo.full_clean()
        with _permitir_gravacao_conteudo():
            conteudo.save()

        _registrar_historico(
            conteudo=conteudo,
            usuario=usuario_atual,
            tipo_evento=HistoricoConteudoInstitucional.TipoEvento.DESPUBLICACAO,
            descricao="Conteúdo despublicado.",
            campos_alterados=["status"],
            dados_anteriores=dados_anteriores,
            dados_novos={"conteudo": _resumo_conteudo(conteudo)},
        )

        return conteudo


def arquivar_conteudo(
    *,
    conteudo_id,
    usuario,
):
    """
    Arquiva o conteúdo sem apagar versões ou histórico.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            codename="arquivar_conteudo",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status == ConteudoInstitucional.Status.ARQUIVADO:
            raise ValidationError("Este conteúdo já está arquivado.")

        dados_anteriores = _resumo_conteudo(conteudo)

        conteudo.status = ConteudoInstitucional.Status.ARQUIVADO
        conteudo.arquivado_em = timezone.now()
        conteudo.atualizado_por = usuario_atual
        conteudo.full_clean()
        with _permitir_gravacao_conteudo():
            conteudo.save()

        _registrar_historico(
            conteudo=conteudo,
            usuario=usuario_atual,
            tipo_evento=HistoricoConteudoInstitucional.TipoEvento.ARQUIVAMENTO,
            descricao="Conteúdo arquivado.",
            campos_alterados=["status", "arquivado_em"],
            dados_anteriores=dados_anteriores,
            dados_novos={"conteudo": _resumo_conteudo(conteudo)},
        )

        return conteudo


def restaurar_conteudo(
    *,
    conteudo_id,
    usuario,
):
    """
    Restaura um conteúdo arquivado sem publicá-lo automaticamente.
    Se havia uma versão publicada, ela permanece preservada, mas o conteúdo
    volta como despublicado e exige uma nova publicação explícita.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            codename="arquivar_conteudo",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status != ConteudoInstitucional.Status.ARQUIVADO:
            raise ValidationError(
                "Somente conteúdos arquivados podem ser restaurados."
            )

        dados_anteriores = _resumo_conteudo(conteudo)

        if conteudo.versao_publicada_id:
            conteudo.status = ConteudoInstitucional.Status.DESPUBLICADO
        else:
            conteudo.status = ConteudoInstitucional.Status.RASCUNHO

        conteudo.arquivado_em = None
        conteudo.atualizado_por = usuario_atual
        conteudo.full_clean()
        with _permitir_gravacao_conteudo():
            conteudo.save()

        _registrar_historico(
            conteudo=conteudo,
            usuario=usuario_atual,
            tipo_evento=HistoricoConteudoInstitucional.TipoEvento.RESTAURACAO,
            descricao="Conteúdo restaurado sem publicação automática.",
            campos_alterados=["status", "arquivado_em"],
            dados_anteriores=dados_anteriores,
            dados_novos={"conteudo": _resumo_conteudo(conteudo)},
        )

        return conteudo


def restaurar_versao_anterior(
    *,
    conteudo_id,
    versao_id,
    usuario,
):
    """
    Copia os dados de uma versão anterior para uma nova versão em rascunho.
    Nenhuma versão existente é sobrescrita.
    """
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="change",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status == ConteudoInstitucional.Status.ARQUIVADO:
            raise ValidationError(
                "Restaure o conteúdo arquivado antes de recuperar uma versão."
            )

        versao_origem = _obter_versao_bloqueada(
            conteudo,
            versao_id,
        )

        dados_anteriores = _resumo_conteudo(conteudo)

        nova_versao = _criar_versao(
            conteudo=conteudo,
            usuario=usuario_atual,
            dados=versao_origem.dados.copy(),
        )

        from apps.site_institucional.image_services import (
            copiar_vinculos_para_nova_versao,
        )

        copiar_vinculos_para_nova_versao(
            versao_origem=versao_origem,
            nova_versao=nova_versao,
        )

        _registrar_historico(
            conteudo=conteudo,
            versao=nova_versao,
            usuario=usuario_atual,
            tipo_evento=(
                HistoricoConteudoInstitucional.TipoEvento.RESTAURACAO_VERSAO
            ),
            descricao=(
                f"Dados da versão {versao_origem.numero} "
                f"copiados para a nova versão {nova_versao.numero}."
            ),
            campos_alterados=["dados", "titulo"],
            dados_anteriores=dados_anteriores,
            dados_novos={
                "versao_origem": versao_origem.numero,
                "titulo_restaurado": nova_versao.dados.get("titulo"),
                "nova_versao": nova_versao.numero,
                "dados": nova_versao.dados,
            },
        )

        return nova_versao


def obter_conteudo_para_gestao(
    *,
    conteudo_id,
    usuario,
):
    """Obtém um conteúdo administrativo com permissão individual de leitura."""
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="view",
        )
        return _obter_conteudo_bloqueado(conteudo_id)


def obter_historico_conteudo(
    *,
    conteudo_id,
    usuario,
):
    """Consulta o histórico mediante permissão individual específica."""
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_HISTORICO,
            operacao="view",
        )
        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        return HistoricoConteudoInstitucional.objects.filter(
            conteudo=conteudo
        ).select_related(
            "usuario",
            "versao",
        )


def listar_conteudos_para_gestao(
    *,
    usuario,
    tipo=None,
    status=None,
):
    """Lista conteúdos administrativos após validar permissão individual."""
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="view",
        )

        filtros = {}

        if tipo is not None:
            tipos_validos = {
                escolha for escolha, _ in ConteudoInstitucional.Tipo.choices
            }
            if tipo not in tipos_validos:
                raise ValidationError({"tipo": "Tipo de conteúdo inválido."})
            filtros["tipo"] = tipo

        if status is not None:
            status_validos = {
                escolha for escolha, _ in ConteudoInstitucional.Status.choices
            }
            if status not in status_validos:
                raise ValidationError({"status": "Situação inválida."})
            filtros["status"] = status

        return (
            ConteudoInstitucional.objects
            .filter(**filtros)
            .select_related("versao_publicada")
            .prefetch_related("versoes")
        )


def obter_preview_conteudo(
    *,
    conteudo_id,
    usuario,
):
    """
    Obtém conteúdo para preview mediante permissão individual de edição.
    Conteúdos arquivados não podem ser pré-visualizados.
    """
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="change",
        )

        conteudo = _obter_conteudo_bloqueado(conteudo_id)

        if conteudo.status == ConteudoInstitucional.Status.ARQUIVADO:
            raise ValidationError(
                "Conteúdos arquivados não podem ser pré-visualizados."
            )

        return (
            ConteudoInstitucional.objects
            .filter(pk=conteudo.pk)
            .select_related("versao_publicada")
            .prefetch_related("versoes")
            .get()
        )
