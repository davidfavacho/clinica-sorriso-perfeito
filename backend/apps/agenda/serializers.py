
from rest_framework import serializers

from apps.agenda.models import Consulta


class ConsultaSerializer(serializers.ModelSerializer):

    paciente_nome = serializers.CharField(
        source="paciente.nome_completo",
        read_only=True
    )

    profissional_nome = serializers.CharField(
        source="profissional.nome_completo",
        read_only=True
    )

    status_display = serializers.CharField(
        source="get_status_display",
        read_only=True
    )

    TRANSICOES_STATUS = {
        "AGENDADA": ["CONFIRMADA", "CANCELADA", "FALTOU"],
        "CONFIRMADA": ["EM_ANDAMENTO", "CANCELADA", "FALTOU"],
        "EM_ANDAMENTO": ["CONCLUIDA", "FALTOU"],
        "CONCLUIDA": [],
        "CANCELADA": [],
        "FALTOU": [],
    }

    class Meta:
        model = Consulta

        fields = [
            "id",
            "paciente",
            "paciente_nome",
            "profissional",
            "profissional_nome",
            "data",
            "horario_inicio",
            "horario_fim",
            "procedimento",
            "observacoes",
            "status",
            "status_display",
            "criado_em",
            "atualizado_em",
        ]

        read_only_fields = [
            "id",
            "criado_em",
            "atualizado_em",
        ]

    def validate(self, attrs):

        if attrs.get("status") == "CANCELADA":
            raise serializers.ValidationError({
                "status": (
                    "Para cancelar uma consulta, utilize a operação "
                    "DELETE informando o motivo do cancelamento."
                )
            })

        request = self.context.get("request")

        # Regras específicas para dentistas
        if request and self.instance is not None:

            user = request.user

            if (
                user.is_authenticated
                and user.tipo == "DENTISTA"
            ):

                campos_enviados = set(
                    self.initial_data.keys()
                )

                campos_permitidos = {"status"}

                campos_proibidos = (
                    campos_enviados - campos_permitidos
                )

                if campos_proibidos:
                    raise serializers.ValidationError({
                        "detail": (
                            "O dentista só pode alterar "
                            "o status da consulta."
                        ),
                        "campos_proibidos": sorted(
                            campos_proibidos
                        )
                    })

                if attrs.get("status") == "CANCELADA":
                    raise serializers.ValidationError({
                        "status": (
                            "O dentista não possui permissão "
                            "para cancelar consultas."
                        )
                    })

        paciente = attrs.get(
            "paciente",
            getattr(self.instance, "paciente", None)
        )

        profissional = attrs.get(
            "profissional",
            getattr(self.instance, "profissional", None)
        )

        data = attrs.get(
            "data",
            getattr(self.instance, "data", None)
        )

        horario_inicio = attrs.get(
            "horario_inicio",
            getattr(self.instance, "horario_inicio", None)
        )

        horario_fim = attrs.get(
            "horario_fim",
            getattr(self.instance, "horario_fim", None)
        )

        status_atual = getattr(
            self.instance,
            "status",
            "AGENDADA"
        )

        status_novo = attrs.get(
            "status",
            status_atual
        )

        # Valida a transição de status
        if status_novo != status_atual:

            status_permitidos = self.TRANSICOES_STATUS.get(
                status_atual,
                []
            )

            if status_novo not in status_permitidos:
                raise serializers.ValidationError({
                    "status": (
                        f"Não é permitido alterar o status "
                        f"de {status_atual} para {status_novo}."
                    )
                })

        # Valida o horário da consulta
        if horario_inicio and horario_fim:
            if horario_fim <= horario_inicio:
                raise serializers.ValidationError({
                    "horario_fim": (
                        "O horário de término deve ser posterior ao início."
                    )
                })

        # Não permite paciente inativo
        if paciente and not paciente.ativo:
            raise serializers.ValidationError({
                "paciente": (
                    "Não é possível agendar para um paciente inativo."
                )
            })

        # Não permite profissional inativo
        if profissional and not profissional.ativo:
            raise serializers.ValidationError({
                "profissional": (
                    "Não é possível agendar com um profissional inativo."
                )
            })

        # Status considerados ativos para conflitos
        status_ativos = [
            "AGENDADA",
            "CONFIRMADA",
            "EM_ANDAMENTO",
        ]

        if (
            status_novo in status_ativos
            and data
            and horario_inicio
            and horario_fim
        ):

            conflitos = Consulta.objects.filter(
                data=data,
                status__in=status_ativos,
                horario_inicio__lt=horario_fim,
                horario_fim__gt=horario_inicio,
            )

            if self.instance:
                conflitos = conflitos.exclude(
                    pk=self.instance.pk
                )

            if profissional and conflitos.filter(
                profissional=profissional
            ).exists():

                raise serializers.ValidationError({
                    "profissional": (
                        "Este profissional já possui uma consulta "
                        "nesse horário."
                    )
                })

            if paciente and conflitos.filter(
                paciente=paciente
            ).exists():

                raise serializers.ValidationError({
                    "paciente": (
                        "Este paciente já possui uma consulta "
                        "nesse horário."
                    )
                })

        return attrs



from apps.profissionais.models import Profissional


class ProfissionalAgendaSerializer(serializers.ModelSerializer):
    especialidade_display = serializers.CharField(
        source="get_especialidade_display",
        read_only=True,
    )

    class Meta:
        model = Profissional
        fields = [
            "id",
            "nome_completo",
            "cro",
            "especialidade",
            "especialidade_display",
            "ativo",
        ]
        read_only_fields = fields
