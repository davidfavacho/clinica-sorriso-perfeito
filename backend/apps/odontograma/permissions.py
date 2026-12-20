from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.usuarios.access import usuario_tem_permissao_clinica
from apps.profissionais.access import dentista_tem_profissional_ativo
from apps.profissionais.models import Profissional
from apps.prontuarios.access import dentista_tem_vinculo_assistencial

from apps.odontograma.models import (
    Odontograma,
    Dente,
    FaceDentaria,
    RegistroOdontologico,
    ProcedimentoOdontologico,
    HistoricoProcedimentoOdontologico,
    HistoricoOdontograma,
)


class PermissaoOdontograma(BasePermission):
    """
    Controla o acesso individual aos recursos do odontograma.

    ADMIN:
        Pode consultar dados clínicos com permissão individual.
        Não pode executar operações clínicas de escrita.

    DENTISTA:
        Pode consultar e executar operações clínicas conforme
        suas permissões individuais, vínculo profissional ativo
        e escopo de atendimento do paciente.

    SUPERUSUÁRIO:
        Não recebe autorização clínica automática.
        Deve respeitar o perfil e as permissões individuais.

    Catálogo FDI:
        Consulta compartilhada, somente leitura, mediante
        permissão individual de visualização do odontograma.
    """

    MODELOS_PERMISSAO = {
        Odontograma: ("odontograma", "odontograma"),
        RegistroOdontologico: (
            "odontograma",
            "registroodontologico",
        ),
        ProcedimentoOdontologico: (
            "odontograma",
            "procedimentoodontologico",
        ),
        HistoricoProcedimentoOdontologico: (
            "odontograma",
            "procedimentoodontologico",
        ),
        HistoricoOdontograma: (
            "odontograma",
            "odontograma",
        ),
        Dente: ("odontograma", "odontograma"),
        FaceDentaria: ("odontograma", "odontograma"),
    }

    def usuario_ativo(self, user):
        return bool(
            user
            and user.is_authenticated
            and user.is_active
        )

    def obter_modelo(self, view):
        queryset = getattr(view, "queryset", None)

        if queryset is None:
            try:
                queryset = view.get_queryset()
            except (AttributeError, TypeError):
                return None

        return getattr(queryset, "model", None)

    def obter_operacao(self, request, view):
        if request.method in SAFE_METHODS:
            return "view"

        if getattr(view, "action", None) == "alterar_status":
            return "change"

        operacoes = {
            "POST": "add",
            "PUT": "change",
            "PATCH": "change",
            "DELETE": "delete",
        }

        return operacoes.get(request.method)

    def obter_permissao(self, modelo):
        return self.MODELOS_PERMISSAO.get(modelo)

    def usuario_eh_admin(self, user):
        return user.tipo == "ADMIN"

    def usuario_eh_dentista(self, user):
        return user.tipo == "DENTISTA"

    def possui_permissao(self, user, modelo, operacao):
        permissao = self.obter_permissao(modelo)

        if not permissao or not operacao:
            return False

        app_label, nome_modelo = permissao

        return usuario_tem_permissao_clinica(
            user,
            app_label,
            nome_modelo,
            operacao,
        )

    def has_permission(self, request, view):
        user = request.user

        if not self.usuario_ativo(user):
            return False

        modelo = self.obter_modelo(view)

        if modelo not in self.MODELOS_PERMISSAO:
            return False

        operacao = self.obter_operacao(request, view)

        if not operacao:
            return False

        # ADMIN e superusuário com perfil ADMIN
        # possuem somente acesso de consulta.
        if self.usuario_eh_admin(user):
            return (
                operacao == "view"
                and self.possui_permissao(
                    user,
                    modelo,
                    "view",
                )
            )

        if not self.usuario_eh_dentista(user):
            return False

        # O catálogo FDI é compartilhado e somente para leitura.
        if modelo in (Dente, FaceDentaria):
            return (
                operacao == "view"
                and self.possui_permissao(
                    user,
                    modelo,
                    "view",
                )
            )

        # Dados clínicos exigem vínculo profissional ativo.
        if not dentista_tem_profissional_ativo(user):
            return False

        return self.possui_permissao(
            user,
            modelo,
            operacao,
        )

    def obter_odontograma(self, obj):
        if isinstance(obj, Odontograma):
            return obj

        if isinstance(
            obj,
            (RegistroOdontologico, ProcedimentoOdontologico),
        ):
            return obj.odontograma

        if isinstance(obj, HistoricoProcedimentoOdontologico):
            return obj.procedimento.odontograma

        if isinstance(obj, HistoricoOdontograma):
            return obj.odontograma

        return None

    def has_object_permission(self, request, view, obj):
        user = request.user

        if not self.usuario_ativo(user):
            return False

        modelo = type(obj)

        if modelo not in self.MODELOS_PERMISSAO:
            return False

        operacao = self.obter_operacao(request, view)

        if not operacao:
            return False

        if self.usuario_eh_admin(user):
            return (
                operacao == "view"
                and self.possui_permissao(
                    user,
                    modelo,
                    "view",
                )
            )

        if not self.usuario_eh_dentista(user):
            return False

        # Catálogo FDI: leitura compartilhada.
        if isinstance(obj, (Dente, FaceDentaria)):
            return (
                operacao == "view"
                and self.possui_permissao(
                    user,
                    modelo,
                    "view",
                )
            )

        if not dentista_tem_profissional_ativo(user):
            return False

        if not self.possui_permissao(
            user,
            modelo,
            operacao,
        ):
            return False

        odontograma = self.obter_odontograma(obj)

        if not odontograma:
            return False

        profissional = Profissional.objects.filter(
            usuario=user,
            ativo=True,
        ).first()

        return dentista_tem_vinculo_assistencial(
            prontuario_id=odontograma.prontuario_id,
            profissional=profissional,
        )
