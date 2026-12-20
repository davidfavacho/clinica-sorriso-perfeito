from django.db.models import F, Q, Subquery
from django.db.models.functions import Trim

from apps.prontuarios.models import EvolucaoClinica


def evolucoes_validas_do_profissional(profissional):
    """
    Retorna somente evoluções que podem estabelecer vínculo assistencial.

    Requisitos:
    - profissional existente e ativo;
    - evolução com conteúdo efetivamente registrado;
    - sem consulta vinculada, ou vinculada a consulta concluída
      do mesmo paciente e do mesmo profissional.
    """
    if not profissional or not profissional.ativo:
        return EvolucaoClinica.objects.none()

    return (
        EvolucaoClinica.objects.filter(
            profissional=profissional,
            profissional__ativo=True,
        )
        .annotate(_evolucao_limpa=Trim("evolucao"))
        .exclude(_evolucao_limpa="")
        .filter(
            Q(consulta__isnull=True)
            | Q(
                consulta__status="CONCLUIDA",
                consulta__paciente_id=F("prontuario__paciente_id"),
                consulta__profissional_id=F("profissional_id"),
            )
        )
    )


def dentista_tem_vinculo_assistencial(*, prontuario_id, profissional):
    if not prontuario_id:
        return False

    return evolucoes_validas_do_profissional(profissional).filter(
        prontuario_id=prontuario_id,
    ).exists()


def filtrar_prontuarios_com_vinculo(queryset, profissional):
    prontuarios_validos = (
        evolucoes_validas_do_profissional(profissional)
        .values("prontuario_id")
    )

    return queryset.filter(
        pk__in=Subquery(prontuarios_validos)
    )


def filtrar_arquivos_com_vinculo(queryset, profissional):
    prontuarios_validos = (
        evolucoes_validas_do_profissional(profissional)
        .values("prontuario_id")
    )

    return queryset.filter(
        prontuario_id__in=Subquery(prontuarios_validos)
    )
