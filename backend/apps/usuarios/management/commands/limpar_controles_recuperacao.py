from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.usuarios.models import ControleSolicitacaoRecuperacao


class Command(BaseCommand):
    help = (
        "Remove controles antigos de solicitações de recuperação de senha."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--days",
            type=int,
            default=30,
            help="Idade mínima dos registros a remover. Padrão: 30 dias.",
        )

    def handle(self, *args, **options):
        dias = options["days"]

        if dias < 1:
            raise CommandError("--days deve ser um número inteiro maior que zero.")

        limite = timezone.now() - timedelta(days=dias)

        registros_antigos = ControleSolicitacaoRecuperacao.objects.filter(
            solicitado_em__lt=limite,
        )

        quantidade = registros_antigos.count()
        registros_antigos.delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Limpeza concluída: {quantidade} registro(s) removido(s). "
                f"Retenção aplicada: {dias} dia(s)."
            )
        )
