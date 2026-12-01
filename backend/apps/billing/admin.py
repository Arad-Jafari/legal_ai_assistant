from django.contrib import admin

from apps.billing.models import CouponRedemption, DiscountCode, Order


@admin.register(DiscountCode)
class DiscountCodeAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_percent', 'applicable_plan', 'is_active', 'development_only')
    list_filter = ('is_active', 'development_only')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'plan', 'final_amount', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('user__email', 'idempotency_key')
    readonly_fields = (
        'id', 'user', 'plan', 'original_amount', 'discount_amount', 'final_amount',
        'currency', 'status', 'discount_code', 'idempotency_key', 'created_at', 'completed_at', 'metadata',
    )


@admin.register(CouponRedemption)
class CouponRedemptionAdmin(admin.ModelAdmin):
    list_display = ('user', 'discount_code', 'order', 'created_at')
    readonly_fields = ('id', 'user', 'discount_code', 'order', 'created_at')
