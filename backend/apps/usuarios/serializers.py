from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from apps.colaboradores.models import Colaborador

from .models import Usuario
from .services import ErroServicoPermissoes, conceder_permissoes_iniciais
from .vinculos import (
    VinculoInvalido,
    atualizar_vinculo_usuario,
    vincular_colaborador,
    vincular_dentista,
)


class UsuarioSerializer(serializers.ModelSerializer):

    senha = serializers.CharField(
        write_only=True,
        required=False,
        trim_whitespace=False
    )

    profissional_id = serializers.IntegerField(
        write_only=True,
        required=False,
        min_value=1,
    )

    colaborador_id = serializers.IntegerField(
        write_only=True,
        required=False,
        min_value=1,
    )

    cargo = serializers.ChoiceField(
        choices=Colaborador.Cargo.choices,
        write_only=True,
        required=False,
    )

    tipo_display = serializers.CharField(
        source="get_tipo_display",
        read_only=True
    )

    nome_completo = serializers.SerializerMethodField()

    vinculo = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "nome_completo",
            "telefone",
            "tipo",
            "tipo_display",
            "senha",
            "profissional_id",
            "colaborador_id",
            "cargo",
            "is_active",
            "vinculo",
            "last_login",
            "date_joined",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = [
            "id",
            "nome_completo",
            "tipo_display",
            "vinculo",
            "last_login",
            "date_joined",
            "criado_em",
            "atualizado_em",
        ]

    def get_nome_completo(self, obj):
        return obj.get_full_name() or obj.email

    def get_vinculo(self, obj):
        vinculos = []

        if hasattr(obj, "perfil_profissional"):
            profissional = obj.perfil_profissional
            vinculos.append({
                "tipo": "DENTISTA",
                "id": profissional.id,
                "nome": profissional.nome_completo,
            })

        if hasattr(obj, "perfil_colaborador"):
            colaborador = obj.perfil_colaborador
            vinculos.append({
                "tipo": "COLABORADOR",
                "id": colaborador.id,
                "nome": colaborador.nome_completo,
                "cargo": colaborador.cargo,
                "cargo_display": colaborador.get_cargo_display(),
            })

        return vinculos

    def validate_email(self, value):
        email = Usuario.objects.normalize_email(value.strip())

        consulta = Usuario.objects.filter(email__iexact=email)

        if self.instance:
            consulta = consulta.exclude(pk=self.instance.pk)

        if consulta.exists():
            raise serializers.ValidationError(
                "Já existe uma conta cadastrada com este e-mail."
            )

        return email

    def validate(self, attrs):
        request = self.context.get("request")
        tipo = attrs.get(
            "tipo",
            getattr(self.instance, "tipo", None)
        )

        if (
            tipo == Usuario.TipoUsuario.ADMINISTRADOR
            and (not self.instance or "tipo" in attrs)
            and not (
                request
                and request.user.is_authenticated
                and request.user.is_superuser
            )
        ):
            raise serializers.ValidationError({
                "tipo": (
                    "Somente um superusuário pode atribuir "
                    "o perfil de administrador."
                )
            })

        senha = attrs.get("senha")

        if not self.instance and not senha:
            raise serializers.ValidationError({
                "senha": "Informe uma senha para criar a conta."
            })

        if not self.instance:
            profissional_id = attrs.get("profissional_id")
            colaborador_id = attrs.get("colaborador_id")

            if tipo == Usuario.TipoUsuario.ADMINISTRADOR:
                if profissional_id or colaborador_id:
                    raise serializers.ValidationError({
                        "vinculo": (
                            "Contas ADMIN não precisam e não podem "
                            "receber vínculo por esta operação."
                        )
                    })

            elif tipo == Usuario.TipoUsuario.DENTISTA:
                if not profissional_id:
                    raise serializers.ValidationError({
                        "profissional_id": (
                            "Selecione um cadastro de Dentista ativo "
                            "para criar esta conta."
                        )
                    })

                if colaborador_id:
                    raise serializers.ValidationError({
                        "colaborador_id": (
                            "Contas DENTISTA não podem ser vinculadas "
                            "a cadastros de Colaboradores."
                        )
                    })

            elif tipo in (
                Usuario.TipoUsuario.RECEPCIONISTA,
                Usuario.TipoUsuario.AUXILIAR,
            ):
                if not colaborador_id:
                    raise serializers.ValidationError({
                        "colaborador_id": (
                            "Selecione um cadastro de Colaborador ativo "
                            "para criar esta conta."
                        )
                    })

                if profissional_id:
                    raise serializers.ValidationError({
                        "profissional_id": (
                            "Contas de Colaboradores não podem ser "
                            "vinculadas a cadastros de Dentistas."
                        )
                    })

        cargo_informado = "cargo" in attrs
        cargo = attrs.get("cargo")
        colaborador_id = attrs.get("colaborador_id")

        if tipo in (
            Usuario.TipoUsuario.ADMINISTRADOR,
            Usuario.TipoUsuario.DENTISTA,
        ) and cargo_informado:
            raise serializers.ValidationError({
                "cargo": "Este tipo de usuário não utiliza cargo de colaborador."
            })

        if tipo == Usuario.TipoUsuario.RECEPCIONISTA:
            if cargo and cargo != Colaborador.Cargo.RECEPCIONISTA:
                raise serializers.ValidationError({
                    "cargo": "O perfil Recepcionista exige o cargo RECEPCIONISTA."
                })

        elif tipo == Usuario.TipoUsuario.AUXILIAR:
            cargos_auxiliares = {
                valor for valor, _ in Colaborador.Cargo.choices
                if valor != Colaborador.Cargo.RECEPCIONISTA
            }

            if cargo_informado and cargo not in cargos_auxiliares:
                raise serializers.ValidationError({
                    "cargo": "Selecione um cargo auxiliar válido."
                })

            exige_vinculo_novo = (
                not self.instance
                or tipo != self.instance.tipo
                or colaborador_id is not None
            )

            if exige_vinculo_novo and not cargo:
                raise serializers.ValidationError({
                    "cargo": "Selecione o cargo do perfil auxiliar."
                })

            if exige_vinculo_novo and not colaborador_id:
                raise serializers.ValidationError({
                    "colaborador_id": (
                        "Selecione um colaborador com o cargo informado."
                    )
                })

            if colaborador_id:
                if not cargo:
                    raise serializers.ValidationError({
                        "cargo": (
                            "Informe o cargo correspondente ao colaborador."
                        )
                    })

                if not Colaborador.objects.filter(
                    pk=colaborador_id,
                    cargo=cargo,
                ).exists():
                    raise serializers.ValidationError({
                        "cargo": (
                            "O cargo informado não corresponde "
                            "ao colaborador selecionado."
                        )
                    })

            elif cargo_informado and self.instance:
                try:
                    cargo_atual = self.instance.perfil_colaborador.cargo
                except Colaborador.DoesNotExist:
                    cargo_atual = None
                except AttributeError:
                    cargo_atual = None

                if cargo_atual != cargo:
                    raise serializers.ValidationError({
                        "colaborador_id": (
                            "Para trocar o cargo, selecione um novo "
                            "cadastro de colaborador compatível."
                        )
                    })

        if senha:
            dados_usuario = {
                "email": attrs.get(
                    "email",
                    getattr(self.instance, "email", "")
                ),
                "first_name": attrs.get(
                    "first_name",
                    getattr(self.instance, "first_name", "")
                ),
                "last_name": attrs.get(
                    "last_name",
                    getattr(self.instance, "last_name", "")
                ),
            }

            usuario = Usuario(**dados_usuario)

            try:
                validate_password(senha, user=usuario)
            except DjangoValidationError as erro:
                raise serializers.ValidationError({
                    "senha": list(erro.messages)
                })

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        senha = validated_data.pop("senha")
        profissional_id = validated_data.pop("profissional_id", None)
        colaborador_id = validated_data.pop("colaborador_id", None)
        validated_data.pop("cargo", None)

        usuario = Usuario.objects.create_user(
            password=senha,
            is_staff=False,
            is_superuser=False,
            **validated_data
        )

        try:
            if profissional_id:
                vincular_dentista(
                    usuario_id=usuario.pk,
                    profissional_id=profissional_id,
                )

            elif colaborador_id:
                vincular_colaborador(
                    usuario_id=usuario.pk,
                    colaborador_id=colaborador_id,
                )

        except VinculoInvalido as erro:
            raise serializers.ValidationError({
                "vinculo": str(erro)
            })

        request = self.context.get("request")
        ator = request.user if request else None

        try:
            conceder_permissoes_iniciais(
                ator=ator,
                usuario=usuario,
            )
        except ErroServicoPermissoes as erro:
            raise serializers.ValidationError({
                "permissoes": str(erro)
            })

        return usuario

    @transaction.atomic
    def update(self, instance, validated_data):
        tipo_anterior = instance.tipo

        senha = validated_data.pop("senha", None)
        profissional_id = validated_data.pop("profissional_id", None)
        colaborador_id = validated_data.pop("colaborador_id", None)
        validated_data.pop("cargo", None)

        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)

        if senha:
            instance.set_password(senha)

        instance.save()

        try:
            atualizar_vinculo_usuario(
                usuario_id=instance.pk,
                tipo_anterior=tipo_anterior,
                profissional_id=profissional_id,
                colaborador_id=colaborador_id,
            )
        except VinculoInvalido as erro:
            raise serializers.ValidationError({
                "vinculo": str(erro)
            })

        # Recarrega os relacionamentos para evitar resposta com vínculo em cache.
        instance.refresh_from_db()

        return instance
