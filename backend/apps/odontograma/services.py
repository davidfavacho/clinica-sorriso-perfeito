from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.odontograma.models import (
    Odontograma,
    HistoricoOdontograma,
)
from apps.profissionais.models import Profissional


@transaction.atomic
def atualizar_observacoes_odontograma(
    odontograma_id,
    observacoes,
    profissional,
    usuario,
):
    """
    Atualiza observações e registra o histórico na mesma transação.
    """

    if not usuario or not getattr(usuario, "is_authenticated", False):
        raise ValidationError("Usuário autenticado é obrigatório.")

    if not profissional or not Profissional.objects.filter(
        pk=profissional.pk,
        ativo=True
    ).exists():
        raise ValidationError({
            "profissional": "É necessário um profissional ativo."
        })

    odontograma = (
        Odontograma.objects
        .select_for_update()
        .get(pk=odontograma_id)
    )

    observacoes_anteriores = odontograma.observacoes

    if observacoes_anteriores == observacoes:
        return odontograma

    Odontograma.objects.filter(pk=odontograma.pk).update(
        observacoes=observacoes,
        atualizado_em=timezone.now()
    )

    HistoricoOdontograma.objects.create(
        odontograma=odontograma,
        profissional=profissional,
        usuario=usuario,
        observacoes_anteriores=observacoes_anteriores,
        observacoes_novas=observacoes,
        acao="ALTERACAO"
    )

    odontograma.refresh_from_db()
    return odontograma
