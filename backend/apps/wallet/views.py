from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.subscriptions.models import PlanActivation
from apps.wallet.models import CoinTransaction
from apps.wallet.services import get_or_create_wallet, wallet_snapshot


class WalletView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        wallet = get_or_create_wallet(request.user)
        activation = (
            PlanActivation.objects.select_related('plan')
            .filter(user=request.user, status=PlanActivation.Status.ACTIVE)
            .first()
        )
        data = wallet_snapshot(wallet)
        data['plan'] = None
        if activation:
            data['plan'] = {
                'code': activation.plan.code,
                'name_fa': activation.plan.name_fa,
            }
        return Response(data)


class WalletTransactionsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        wallet = get_or_create_wallet(request.user)
        qs = CoinTransaction.objects.filter(wallet=wallet).order_by('-created_at')[:100]
        rows = [
            {
                'id': str(tx.id),
                'transaction_type': tx.transaction_type,
                'description': tx.description or tx.get_transaction_type_display(),
                'amount': tx.amount,
                'available_balance_after': tx.available_balance_after,
                'reserved_balance_after': tx.reserved_balance_after,
                'created_at': tx.created_at,
            }
            for tx in qs
        ]
        return Response({'results': rows})
