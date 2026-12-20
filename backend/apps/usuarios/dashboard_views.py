from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import (
    DecimalField,
    F,
    OuterRef,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agenda.models import Consulta
from apps.financeiro.models import EstornoPagamento, Pagamento
from apps.pacientes.models import Paciente
from apps.profissionais.access import obter_profissional_ativo
from apps.profissionais.models import Profissional
from apps.usuarios.access import usuario_tem_permissao_individual


FUSO_CLINICA = ZoneInfo("America/Sao_Paulo")
CAMPO_DECIMAL = DecimalField(max_digits=14, decimal_places=2)


def possui_permissao_direta(usuario, app, modelo, operacao="view"):
    return usuario_tem_permissao_individual(
        usuario=usuario,
        app_label=app,
        modelo=modelo,
        operacao=operacao,
    )


def permissao_agenda(usuario):
    if usuario.tipo == "DENTISTA":
        profissional = obter_profissional_ativo(usuario)
        possui_view = usuario.user_permissions.filter(
            content_type__app_label="agenda",
            content_type__model="consulta",
            codename="view_consulta",
        ).exists()
        return profissional, bool(profissional and possui_view)

    if usuario.is_superuser:
        return None, True

    return None, possui_permissao_direta(
        usuario, "agenda", "consulta"
    )


class DashboardPrincipalView(APIView):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        usuario = request.user

        if not usuario.is_active:
            return Response(
                {"detail": "Usuário inativo."},
                status=403,
            )

        hoje = timezone.now().astimezone(FUSO_CLINICA).date()

        # PACIENTES: reproduz o escopo do PacienteViewSet.
        if usuario.is_superuser:
            acesso_pacientes = True
            pacientes = Paciente.objects.all()

        elif usuario.tipo == "DENTISTA":
            profissional = obter_profissional_ativo(usuario)
            acesso_pacientes = bool(
                profissional
                and possui_permissao_direta(
                    usuario, "pacientes", "paciente"
                )
            )
            pacientes = Paciente.objects.none()

            if acesso_pacientes:
                pacientes = Paciente.objects.filter(
                    ativo=True,
                    consultas__profissional=profissional,
                ).distinct()

        else:
            acesso_pacientes = possui_permissao_direta(
                usuario, "pacientes", "paciente"
            )
            pacientes = (
                Paciente.objects.all()
                if acesso_pacientes
                else Paciente.objects.none()
            )

        # PROFISSIONAIS: quem tem change também pode consultar.
        acesso_profissionais = (
            usuario.is_superuser
            or possui_permissao_direta(
                usuario, "profissionais", "profissional", "view"
            )
            or possui_permissao_direta(
                usuario, "profissionais", "profissional", "change"
            )
        )

        total_profissionais = (
            Profissional.objects.filter(ativo=True).count()
            if acesso_profissionais
            else None
        )

        # AGENDA: dentistas veem somente suas próprias consultas.
        profissional_agenda, acesso_agenda = permissao_agenda(usuario)

        consultas = Consulta.objects.none()
        if acesso_agenda:
            consultas = Consulta.objects.filter(data=hoje).select_related(
                "paciente", "profissional"
            )

            if usuario.tipo == "DENTISTA":
                consultas = consultas.filter(
                    profissional=profissional_agenda,
                    profissional__ativo=True,
                )

        consultas_hoje = list(consultas.order_by(
            "horario_inicio", "id"
        ))

        total_concluidas = sum(
            consulta.status == "CONCLUIDA"
            for consulta in consultas_hoje
        )
        total_canceladas = sum(
            consulta.status == "CANCELADA"
            for consulta in consultas_hoje
        )
        total_faltas = sum(
            consulta.status == "FALTOU"
            for consulta in consultas_hoje
        )
        total_pendentes = sum(
            consulta.status in {
                "AGENDADA",
                "CONFIRMADA",
                "EM_ANDAMENTO",
            }
            for consulta in consultas_hoje
        )

        lista_consultas = [
            {
                "id": consulta.pk,
                "horario_inicio": consulta.horario_inicio.strftime("%H:%M"),
                "horario_fim": consulta.horario_fim.strftime("%H:%M"),
                "paciente": consulta.paciente.nome_completo,
                "profissional": consulta.profissional.nome_completo,
                "procedimento": consulta.procedimento,
                "status": consulta.status,
                "status_display": consulta.get_status_display(),
            }
            for consulta in consultas_hoje
        ]

        # FINANCEIRO: total histórico líquido dos estornos.
        acesso_financeiro = (
            usuario.is_superuser
            or possui_permissao_direta(
                usuario, "financeiro", "pagamento"
            )
        )

        total_pagamentos = None
        quantidade_pagamentos = None
        if acesso_financeiro:
            quantidade_pagamentos = Pagamento.objects.count()

            estornos_por_pagamento = (
                EstornoPagamento.objects
                .filter(pagamento_id=OuterRef("pk"))
                .values("pagamento_id")
                .annotate(total=Sum("valor"))
                .values("total")[:1]
            )

            total = (
                Pagamento.objects
                .annotate(
                    total_estornado=Coalesce(
                        Subquery(
                            estornos_por_pagamento,
                            output_field=CAMPO_DECIMAL,
                        ),
                        Value(
                            Decimal("0.00"),
                            output_field=CAMPO_DECIMAL,
                        ),
                    )
                )
                .aggregate(
                    total=Coalesce(
                        Sum(F("valor") - F("total_estornado")),
                        Value(
                            Decimal("0.00"),
                            output_field=CAMPO_DECIMAL,
                        ),
                    )
                )["total"]
            )
            total_pagamentos = str(total)

        return Response({
            "data_referencia": hoje.isoformat(),
            "pacientes": {
                "acesso": acesso_pacientes,
                "total": pacientes.count() if acesso_pacientes else None,
            },
            "profissionais": {
                "acesso": acesso_profissionais,
                "ativos": total_profissionais,
            },
            "agenda": {
                "acesso": acesso_agenda,
                "total_hoje": len(consultas_hoje) if acesso_agenda else None,
                "consultas": lista_consultas if acesso_agenda else None,
                "resumo": {
                    "realizadas": total_concluidas,
                    "pendentes": total_pendentes,
                    "canceladas": total_canceladas,
                    "faltas": total_faltas,
                } if acesso_agenda else None,
            },
            "financeiro": {
                "acesso": acesso_financeiro,
                "pagamentos_liquidos": total_pagamentos,
                "quantidade_registros": quantidade_pagamentos,
            },
        })
