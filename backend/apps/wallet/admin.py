from django.contrib import admin

from apps.wallet.models import CoinTransaction, Wallet


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ('user', 'available_balance', 'reserved_balance', 'updated_at')
    search_fields = ('user__email',)
    readonly_fields = ('id', 'user', 'available_balance', 'reserved_balance', 'created_at', 'updated_at')


@admin.register(CoinTransaction)
class CoinTransactionAdmin(admin.ModelAdmin):
    list_display = ('wallet', 'transaction_type', 'amount', 'available_balance_after', 'created_at')
    list_filter = ('transaction_type',)
    search_fields = ('wallet__user__email', 'idempotency_key', 'reference_id')
    readonly_fields = [f.name for f in CoinTransaction._meta.fields]
