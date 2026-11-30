from rest_framework.throttling import AnonRateThrottle


class SolicitacaoAnonimaThrottle(AnonRateThrottle):
    rate = "5/hour"
