from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.financeiro.models import ContaPagar, ParcelaPagar
from apps.notificacoes.models import Notificacao
from apps.notificacoes.services import criar_notificacoes


class Command(BaseCommand):
    help = "Notifica usuários sobre parcelas que vencem em três dias."

    def handle(self, *args, **options):
        hoje = timezone.localdate()
        data_limite = hoje + timedelta(days=3)

        parcelas = (
            ParcelaPagar.objects
            .select_related("conta")
            .filter(
                data_vencimento=data_limite,
                status__in=[
                    ParcelaPagar.Status.PENDENTE,
                    ParcelaPagar.Status.PARCIAL,
                ],
                conta__status__in=[
                    ContaPagar.Status.PENDENTE,
                    ContaPagar.Status.PARCIAL,
                ],
            )
            .order_by("data_vencimento", "conta_id", "numero")
        )

        verificadas = 0
        com_saldo = 0
        notificacoes_criadas = 0

        for parcela in parcelas.iterator():
            verificadas += 1

            # Considera pagamentos efetivos e estornos.
            if parcela.saldo_devedor <= 0:
                continue

            com_saldo += 1

            quantidade = criar_notificacoes(
                tipo=Notificacao.Tipo.DESPESA,
                titulo="Despesa próxima do vencimento",
                mensagem=(
                    f"Uma parcela de despesa vence em "
                    f"{parcela.data_vencimento.strftime('%d/%m/%Y')}. "
                    "Consulte o financeiro para verificar o saldo pendente."
                ),
                chave_unica=(
                    f"DESPESA:PARCELA:{parcela.pk}:"
                    f"{parcela.data_vencimento.isoformat()}"
                ),
                referencia_tipo="ParcelaPagar",
                referencia_id=parcela.pk,
            )

            notificacoes_criadas += quantidade

        self.stdout.write(
            self.style.SUCCESS(
                "Verificação de vencimentos concluída.\n"
                f"Data de referência: {hoje:%d/%m/%Y}\n"
                f"Data de vencimento consultada: {data_limite:%d/%m/%Y}\n"
                f"Parcelas verificadas: {verificadas}\n"
                f"Parcelas com saldo: {com_saldo}\n"
                f"Notificações criadas: {notificacoes_criadas}"
            )
        )
