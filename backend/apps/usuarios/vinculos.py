"""
Serviço central de associação entre contas de acesso e cadastros
de Dentistas ou Colaboradores.

As permissões de acesso à API devem ser verificadas na camada
de autorização. Este módulo concentra as regras de integridade
dos vínculos.
"""

from django.db import transaction

from .models import Usuario


class ErroServicoVinculos(Exception):
    """Erro nas operações de associação entre usuários e cadastros."""


class VinculoInvalido(ErroServicoVinculos):
    """O vínculo solicitado viola as regras da clínica."""


@transaction.atomic
def vincular_dentista(*, usuario_id, profissional_id):
    """
    Associa uma conta DENTISTA a um cadastro de Dentista ativo.

    Não realiza associações por nome ou e-mail.
    Retorna False quando o vínculo já existe.
    """
    from apps.profissionais.models import Profissional
    from apps.colaboradores.models import Colaborador

    try:
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
    except Usuario.DoesNotExist:
        raise VinculoInvalido("Conta de usuário não encontrada.")

    try:
        profissional = (
            Profissional.objects
            .select_for_update()
            .get(pk=profissional_id)
        )
    except Profissional.DoesNotExist:
        raise VinculoInvalido("Cadastro de Dentista não encontrado.")

    if usuario.tipo != Usuario.TipoUsuario.DENTISTA:
        raise VinculoInvalido(
            "Somente contas do tipo DENTISTA podem ser vinculadas "
            "a cadastros de Dentistas."
        )

    if not profissional.ativo:
        raise VinculoInvalido(
            "Não é possível vincular uma conta a um Dentista inativo."
        )

    if Colaborador.objects.filter(usuario_id=usuario.pk).exists():
        raise VinculoInvalido(
            "Esta conta já está vinculada a um Colaborador."
        )

    if profissional.usuario_id == usuario.pk:
        return False

    if profissional.usuario_id is not None:
        raise VinculoInvalido(
            "Este cadastro de Dentista já está vinculado a outra conta."
        )

    if Profissional.objects.filter(usuario_id=usuario.pk).exists():
        raise VinculoInvalido(
            "Esta conta já está vinculada a outro cadastro de Dentista."
        )

    profissional.usuario = usuario
    profissional.save(update_fields=["usuario", "atualizado_em"])

    return True


@transaction.atomic
def vincular_colaborador(*, usuario_id, colaborador_id):
    """
    Associa uma conta RECEP ou AUXILIAR a um Colaborador ativo.

    RECEP aceita exclusivamente o cargo RECEPCIONISTA.
    AUXILIAR aceita os demais cargos cadastrados.
    Retorna False quando o vínculo já existe.
    """
    from apps.colaboradores.models import Colaborador
    from apps.profissionais.models import Profissional

    try:
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
    except Usuario.DoesNotExist:
        raise VinculoInvalido("Conta de usuário não encontrada.")

    try:
        colaborador = (
            Colaborador.objects
            .select_for_update()
            .get(pk=colaborador_id)
        )
    except Colaborador.DoesNotExist:
        raise VinculoInvalido("Cadastro de Colaborador não encontrado.")

    if usuario.tipo not in (
        Usuario.TipoUsuario.RECEPCIONISTA,
        Usuario.TipoUsuario.AUXILIAR,
    ):
        raise VinculoInvalido(
            "Somente contas RECEP ou AUXILIAR podem ser vinculadas "
            "a cadastros de Colaboradores."
        )

    if not colaborador.ativo:
        raise VinculoInvalido(
            "Não é possível vincular uma conta a um Colaborador inativo."
        )

    if (
        usuario.tipo == Usuario.TipoUsuario.RECEPCIONISTA
        and colaborador.cargo != Colaborador.Cargo.RECEPCIONISTA
    ):
        raise VinculoInvalido(
            "Contas RECEP só podem ser vinculadas a Colaboradores "
            "com cargo de Recepcionista."
        )

    if (
        usuario.tipo == Usuario.TipoUsuario.AUXILIAR
        and colaborador.cargo == Colaborador.Cargo.RECEPCIONISTA
    ):
        raise VinculoInvalido(
            "Contas AUXILIAR não podem ser vinculadas a cadastros "
            "com cargo de Recepcionista."
        )

    if Profissional.objects.filter(usuario_id=usuario.pk).exists():
        raise VinculoInvalido(
            "Esta conta já está vinculada a um Dentista."
        )

    if colaborador.usuario_id == usuario.pk:
        return False

    if colaborador.usuario_id is not None:
        raise VinculoInvalido(
            "Este cadastro de Colaborador já está vinculado a outra conta."
        )

    if Colaborador.objects.filter(usuario_id=usuario.pk).exists():
        raise VinculoInvalido(
            "Esta conta já está vinculada a outro Colaborador."
        )

    colaborador.usuario = usuario
    colaborador.save(update_fields=["usuario", "atualizado_em"])

    return True


@transaction.atomic
def atualizar_vinculo_usuario(
    *,
    usuario_id,
    tipo_anterior,
    profissional_id=None,
    colaborador_id=None,
):
    """
    Atualiza o vínculo de uma conta, permitindo troca atômica.

    Contas antigas sem vínculo são preservadas em edições comuns.
    Mudanças de tipo exigem um novo cadastro compatível, exceto
    quando a conta passa a ser ADMIN, que pode ficar sem vínculo.
    """
    from apps.colaboradores.models import Colaborador
    from apps.profissionais.models import Profissional

    try:
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
    except Usuario.DoesNotExist:
        raise VinculoInvalido("Conta de usuário não encontrada.")

    if profissional_id and colaborador_id:
        raise VinculoInvalido(
            "Uma conta não pode ser vinculada simultaneamente "
            "a um Dentista e a um Colaborador."
        )

    profissional_atual = Profissional.objects.filter(
        usuario_id=usuario.pk
    ).first()

    colaborador_atual = Colaborador.objects.filter(
        usuario_id=usuario.pk
    ).first()

    tipo_atual = usuario.tipo
    tipo_mudou = tipo_atual != tipo_anterior

    if tipo_atual == Usuario.TipoUsuario.ADMINISTRADOR:
        if profissional_id or colaborador_id:
            raise VinculoInvalido(
                "Contas ADMIN não podem receber vínculo profissional."
            )

        if profissional_atual:
            profissional_atual.usuario = None
            profissional_atual.save(
                update_fields=["usuario", "atualizado_em"]
            )

        if colaborador_atual:
            colaborador_atual.usuario = None
            colaborador_atual.save(
                update_fields=["usuario", "atualizado_em"]
            )

        return True

    if tipo_atual == Usuario.TipoUsuario.DENTISTA:
        if colaborador_id:
            raise VinculoInvalido(
                "Contas DENTISTA não podem ser vinculadas "
                "a cadastros de Colaboradores."
            )

        if tipo_mudou and not profissional_id:
            raise VinculoInvalido(
                "Ao mudar o tipo para DENTISTA, selecione "
                "um cadastro de Dentista."
            )

        if not profissional_id:
            if colaborador_atual:
                raise VinculoInvalido(
                    "A conta possui vínculo incompatível com o tipo DENTISTA."
                )
            return False

    elif tipo_atual in (
        Usuario.TipoUsuario.RECEPCIONISTA,
        Usuario.TipoUsuario.AUXILIAR,
    ):
        if profissional_id:
            raise VinculoInvalido(
                "Contas de Colaboradores não podem ser vinculadas "
                "a cadastros de Dentistas."
            )

        if tipo_mudou and not colaborador_id:
            raise VinculoInvalido(
                "Ao mudar o tipo para RECEP ou AUXILIAR, selecione "
                "um cadastro de Colaborador."
            )

        if not colaborador_id:
            if profissional_atual:
                raise VinculoInvalido(
                    "A conta possui vínculo incompatível "
                    "com o tipo de Colaborador."
                )
            return False

    else:
        raise VinculoInvalido("Tipo de conta inválido.")

    # Libera o vínculo anterior dentro da mesma transação.
    if profissional_atual:
        profissional_atual.usuario = None
        profissional_atual.save(
            update_fields=["usuario", "atualizado_em"]
        )

    if colaborador_atual:
        colaborador_atual.usuario = None
        colaborador_atual.save(
            update_fields=["usuario", "atualizado_em"]
        )

    # A associação nova é validada pelos serviços já existentes.
    # Qualquer erro provoca rollback, restaurando o vínculo anterior.
    if profissional_id:
        vincular_dentista(
            usuario_id=usuario.pk,
            profissional_id=profissional_id,
        )
    else:
        vincular_colaborador(
            usuario_id=usuario.pk,
            colaborador_id=colaborador_id,
        )

    return True
