from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.billing.models import Order
from apps.billing.services import BillingError, create_order, preview_checkout


class CheckoutThrottle(UserRateThrottle):
    scope = 'checkout'


class CheckoutPreviewView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [CheckoutThrottle]

    def post(self, request):
        try:
            data = preview_checkout(
                request.user,
                plan_code=request.data.get('plan_code', 'pro'),
                coupon_code=request.data.get('coupon_code'),
            )
        except BillingError as error:
            return Response(
                {'code': error.code, 'message': error.message, 'details': error.details},
                status=400,
            )
        return Response(data)


class OrderListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [CheckoutThrottle]

    def get(self, request):
        orders = Order.objects.filter(user=request.user).select_related('plan')[:50]
        return Response([
            {
                'id': str(o.id),
                'plan_code': o.plan.code,
                'original_amount': o.original_amount,
                'discount_amount': o.discount_amount,
                'final_amount': o.final_amount,
                'currency': o.currency,
                'status': o.status,
                'created_at': o.created_at,
                'completed_at': o.completed_at,
            }
            for o in orders
        ])

    def post(self, request):
        key = request.data.get('idempotency_key')
        if not key:
            return Response(
                {'code': 'INVALID_REQUEST', 'message': 'کلید یکتای سفارش الزامی است.', 'details': {}},
                status=400,
            )
        try:
            order = create_order(
                request.user,
                plan_code=request.data.get('plan_code', 'pro'),
                coupon_code=request.data.get('coupon_code'),
                idempotency_key=str(key),
            )
        except BillingError as error:
            return Response(
                {'code': error.code, 'message': error.message, 'details': error.details},
                status=409 if error.code == 'IDEMPOTENCY_CONFLICT' else 400,
            )
        return Response({
            'id': str(order.id),
            'status': order.status,
            'final_amount': order.final_amount,
            'message': 'پلن حرفه‌ای شما با موفقیت فعال شد.' if order.status == Order.Status.COMPLETED else '',
        }, status=status.HTTP_201_CREATED)


class OrderDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, id):
        order = Order.objects.filter(user=request.user, id=id).select_related('plan').first()
        if not order:
            return Response({'code': 'NOT_FOUND', 'message': 'سفارش یافت نشد.', 'details': {}}, status=404)
        return Response({
            'id': str(order.id),
            'plan_code': order.plan.code,
            'original_amount': order.original_amount,
            'discount_amount': order.discount_amount,
            'final_amount': order.final_amount,
            'currency': order.currency,
            'status': order.status,
            'created_at': order.created_at,
            'completed_at': order.completed_at,
        })
