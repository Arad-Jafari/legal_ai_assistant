from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.subscriptions.models import Plan, PlanActivation


class PlanListView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        plans = Plan.objects.filter(is_active=True).order_by('coin_allocation')
        return Response([
            {
                'code': p.code,
                'name_fa': p.name_fa,
                'description_fa': p.description_fa,
                'coin_allocation': p.coin_allocation,
                'message_cost': p.message_cost,
                'message_capacity': p.coin_allocation // p.message_cost if p.message_cost else 0,
                'price_minor_units': p.price_minor_units,
                'currency': p.currency,
                'price_is_demonstration': p.code == 'pro',
            }
            for p in plans
        ])


class SubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        activation = (
            PlanActivation.objects.select_related('plan')
            .filter(user=request.user, status=PlanActivation.Status.ACTIVE)
            .first()
        )
        if not activation:
            return Response({'plan': None})
        return Response({
            'plan': {
                'code': activation.plan.code,
                'name_fa': activation.plan.name_fa,
                'coin_allocation': activation.plan.coin_allocation,
            },
            'activated_at': activation.activated_at,
            'expires_at': activation.expires_at,
        })
