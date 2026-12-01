from django.contrib import admin

from apps.subscriptions.models import Plan, PlanActivation


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ('code', 'name_fa', 'coin_allocation', 'price_minor_units', 'is_active')
    search_fields = ('code', 'name_fa')


@admin.register(PlanActivation)
class PlanActivationAdmin(admin.ModelAdmin):
    list_display = ('user', 'plan', 'status', 'activated_at')
    list_filter = ('status', 'plan__code')
    search_fields = ('user__email',)
    readonly_fields = ('id', 'user', 'plan', 'status', 'activated_at', 'expires_at', 'source_order_id', 'created_at')
