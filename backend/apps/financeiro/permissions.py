from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.usuarios.access import usuario_tem_permissao_individual


def usuario_ativo(request):
    user = request.user
    return bool(
        user
        and user.is_authenticated
        and user.is_active
    )


def tem_permissao_financeira(user, modelo, operacao):
    return usuario_tem_permissao_individual(
        usuario=user,
        app_label="financeiro",
        modelo=modelo,
        operacao=operacao,
    )


def operacao_da_requisicao(request, view):
    acao = getattr(view, "action", None)

    if acao in ("estornar", "cancelar"):
        return "change"

    if request.method in SAFE_METHODS:
        return "view"

    if request.method == "POST":
        return "add"

    if request.method in ("PUT", "PATCH", "DELETE"):
        return "change"

    return None


class PermissaoFinanceiro(BasePermission):
    """
    Acesso ao financeiro controlado por permissões individuais.

    Estornos e cancelamentos exigem permissão de alteração.
    Consultas de histórico gerencial exigem permissões gerenciais.
    """

    message = "Você não possui permissão para esta operação financeira."

    MODELOS_VIEWSETS = {
        "ContaReceberViewSet": "contareceber",
        "PagamentoViewSet": "pagamento",
        "ParcelaViewSet": "parcela",
        "AlocacaoPagamentoViewSet": "alocacaopagamento",
        "EstornoPagamentoViewSet": "pagamento",
        "CancelamentoContaViewSet": "contareceber",
    }

    def permissao_exigida(self, request, view):
        nome_view = view.__class__.__name__

        if nome_view == "HistoricoFinanceiroViewSet":
            return (
                tem_permissao_financeira(
                    request.user, "contareceber", "change"
                )
                and tem_permissao_financeira(
                    request.user, "pagamento", "change"
                )
            )

        modelo = self.MODELOS_VIEWSETS.get(nome_view)
        if not modelo:
            return False

        if nome_view == "EstornoPagamentoViewSet":
            operacao = "change"
        elif nome_view == "CancelamentoContaViewSet":
            operacao = "change"
        else:
            operacao = operacao_da_requisicao(request, view)

        if not operacao:
            return False

        return tem_permissao_financeira(
            request.user,
            modelo,
            operacao,
        )

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        return self.permissao_exigida(request, view)

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class PermissaoCatalogoProcedimentos(BasePermission):
    """
    Catálogo de procedimentos controlado por permissões individuais.
    """

    message = "Você não possui permissão para acessar o catálogo."

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        operacao = operacao_da_requisicao(request, view)
        if not operacao:
            return False

        return tem_permissao_financeira(
            request.user,
            "procedimento",
            operacao,
        )

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class PermissaoUnidade(BasePermission):
    """Acesso às unidades restrito a usuários ADMIN com permissão individual."""

    message = "Somente usuários ADMIN autorizados podem administrar unidades."

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        user = request.user
        if getattr(user, "tipo", None) != "ADMIN":
            return False

        operacao = operacao_da_requisicao(request, view)
        if not operacao:
            return False

        return tem_permissao_financeira(
            user,
            "unidade",
            operacao,
        )

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class PermissaoCartao(BasePermission):
    """
    Permissões individuais para operadoras, maquininhas e taxas de cartão.
    """

    message = "Você não possui permissão para esta operação."

    MODELOS_VIEWSETS = {
        "OperadoraCartaoViewSet": "operadoracartao",
        "MaquininhaViewSet": "maquininha",
        "TaxaCartaoViewSet": "taxacartao",
        "RecebivelCartaoViewSet": "recebivelcartao",
        "EstornoRecebivelCartaoViewSet": "estornorecebivelcartao",
    }

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        modelo = self.MODELOS_VIEWSETS.get(view.__class__.__name__)
        operacao = operacao_da_requisicao(request, view)

        if not modelo or not operacao:
            return False

        return tem_permissao_financeira(
            request.user,
            modelo,
            operacao,
        )

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class PermissaoEtapa3(BasePermission):
    """
    Permissões individuais para fornecedores, categorias e despesas.
    """

    message = "Você não possui permissão para esta operação."

    MODELOS_VIEWSETS = {
        "FornecedorViewSet": "fornecedor",
        "CategoriaDespesaViewSet": "categoriadespesa",
        "DespesaViewSet": "despesa",
        "ContaPagarViewSet": "contapagar",
        "ParcelaPagarViewSet": "parcelapagar",
        "HistoricoDespesaViewSet": "despesa",
    }

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        nome_view = view.__class__.__name__
        modelo = self.MODELOS_VIEWSETS.get(nome_view)

        if not modelo:
            return False

        acao = getattr(view, "action", None)

        if nome_view == "HistoricoDespesaViewSet":
            operacao = "view"
        elif nome_view == "DespesaViewSet" and acao == "gerar_conta_pagar":
            return (
                tem_permissao_financeira(
                    request.user, "contapagar", "add"
                )
                and tem_permissao_financeira(
                    request.user, "parcelapagar", "add"
                )
            )
        elif acao == "registrar_pagamento":
            return all((
                tem_permissao_financeira(
                    request.user, "pagamentopagar", "add"
                ),
                tem_permissao_financeira(
                    request.user, "parcelapagar", "change"
                ),
                tem_permissao_financeira(
                    request.user, "contapagar", "change"
                ),
            ))
        elif acao == "estornar_pagamento":
            return all((
                tem_permissao_financeira(
                    request.user, "estornopagamentopagar", "add"
                ),
                tem_permissao_financeira(
                    request.user, "parcelapagar", "change"
                ),
                tem_permissao_financeira(
                    request.user, "contapagar", "change"
                ),
            ))
        elif acao in ("confirmar", "cancelar"):
            operacao = "change"
        else:
            operacao = operacao_da_requisicao(request, view)

        if not operacao:
            return False

        return tem_permissao_financeira(
            request.user,
            modelo,
            operacao,
        )

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)
class PermissaoDashboardFinanceiro(BasePermission):
    """
    Dashboard financeiro somente para usuários com acesso
    de consulta a todos os módulos financeiros necessários.
    """

    message = (
        "Você não possui todas as permissões necessárias "
        "para consultar o dashboard financeiro."
    )

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        if request.method not in SAFE_METHODS:
            return False

        permissoes_necessarias = (
            ("contareceber", "view"),
            ("pagamento", "view"),
            ("parcela", "view"),
            ("despesa", "view"),
            ("rateiodespesa", "view"),
            ("contapagar", "view"),
            ("parcelapagar", "view"),
            ("pagamentopagar", "view"),
            ("estornopagamentopagar", "view"),
        )

        return all(
            tem_permissao_financeira(
                request.user,
                modelo,
                operacao,
            )
            for modelo, operacao in permissoes_necessarias
        )


class PermissaoRelatoriosFinanceiros(BasePermission):
    """
    Autoriza cada relatório financeiro conforme suas permissões individuais.
    Somente usuários ativos podem consultar os relatórios.
    """

    message = (
        "Você não possui as permissões necessárias "
        "para consultar este relatório financeiro."
    )

    PERMISSOES_POR_ACAO = {
        "receitas": (
            ("contareceber", "view"),
            ("pagamento", "view"),
        ),
        "despesas": (
            ("despesa", "view"),
            ("rateiodespesa", "view"),
            ("contapagar", "view"),
            ("parcelapagar", "view"),
            ("pagamentopagar", "view"),
            ("estornopagamentopagar", "view"),
        ),
        "cartoes": (
            ("recebivelcartao", "view"),
            ("estornorecebivelcartao", "view"),
        ),
        "resultado": (
            ("contareceber", "view"),
            ("pagamento", "view"),
            ("despesa", "view"),
            ("rateiodespesa", "view"),
            ("contapagar", "view"),
            ("parcelapagar", "view"),
            ("pagamentopagar", "view"),
            ("estornopagamentopagar", "view"),
        ),
        "inadimplencia": (
            ("contareceber", "view"),
            ("parcela", "view"),
            ("alocacaopagamento", "view"),
        ),
        "fluxo_caixa": (
            ("movimentacaocaixa", "view"),
        ),
    }

    def has_permission(self, request, view):
        if not usuario_ativo(request):
            return False

        if request.method not in SAFE_METHODS:
            return False

        acao = getattr(view, "action", None)

        if acao == "producao_clinica":
            if not usuario_tem_permissao_individual(
                request.user,
                "odontograma",
                "procedimentoodontologico",
                "relatorio",
            ):
                return False

            if getattr(request.user, "tipo", None) == "DENTISTA":
                from apps.profissionais.access import obter_profissional_ativo
                return obter_profissional_ativo(request.user) is not None

            return True
        permissoes = self.PERMISSOES_POR_ACAO.get(acao)

        if not permissoes:
            return False

        return all(
            tem_permissao_financeira(
                request.user,
                modelo,
                operacao,
            )
            for modelo, operacao in permissoes
        )
