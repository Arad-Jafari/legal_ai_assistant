"""Auditable Tax Coin wallet operations using short atomic transactions."""
from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.db.models import F

from apps.wallet.models import CoinTransaction, Wallet


class WalletError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def get_or_create_wallet(user) -> Wallet:
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet


def _record(wallet: Wallet, *, tx_type: str, amount: int, before_a: int, after_a: int,
            before_r: int, after_r: int, idempotency_key: str, reference_id: str = '',
            description: str = '', metadata: dict | None = None) -> CoinTransaction:
    return CoinTransaction.objects.create(
        wallet=wallet,
        transaction_type=tx_type,
        amount=amount,
        available_balance_before=before_a,
        available_balance_after=after_a,
        reserved_balance_before=before_r,
        reserved_balance_after=after_r,
        reference_id=reference_id,
        idempotency_key=idempotency_key,
        description=description,
        metadata=metadata or {},
    )


@transaction.atomic
def credit_initial_free(user, *, coins: int | None = None) -> Wallet:
    coins = coins if coins is not None else settings.FREE_PLAN_COINS
    wallet = Wallet.objects.select_for_update().get_or_create(user=user)[0]
    key = f'initial-free:{user.id}'
    if CoinTransaction.objects.filter(wallet=wallet, idempotency_key=key).exists():
        return wallet
    before_a, before_r = wallet.available_balance, wallet.reserved_balance
    wallet.available_balance = before_a + coins
    wallet.save(update_fields=['available_balance', 'updated_at'])
    _record(
        wallet, tx_type=CoinTransaction.Type.INITIAL_FREE_GRANT, amount=coins,
        before_a=before_a, after_a=wallet.available_balance, before_r=before_r, after_r=before_r,
        idempotency_key=key, description='هدیه ثبت‌نام',
    )
    return wallet


@transaction.atomic
def apply_pro_balance(user, *, coins: int | None = None, reference_id: str = '',
                      idempotency_key: str) -> Wallet:
    """First Free→Pro upgrade sets available balance to PRO allocation (auditable)."""
    coins = coins if coins is not None else settings.PRO_PLAN_COINS
    wallet = Wallet.objects.select_for_update().get(user=user)
    if CoinTransaction.objects.filter(wallet=wallet, idempotency_key=idempotency_key).exists():
        return wallet
    if wallet.reserved_balance > 0:
        raise WalletError(
            'PENDING_RESERVATIONS',
            'تا نهایی‌شدن درخواست‌های در حال پردازش نمی‌توانید پلن را ارتقا دهید.',
            {'reserved_balance': wallet.reserved_balance},
        )
    before_a, before_r = wallet.available_balance, wallet.reserved_balance
    wallet.available_balance = coins
    wallet.save(update_fields=['available_balance', 'updated_at'])
    _record(
        wallet, tx_type=CoinTransaction.Type.PLAN_BALANCE_ADJUSTMENT, amount=coins - before_a,
        before_a=before_a, after_a=wallet.available_balance, before_r=before_r, after_r=before_r,
        idempotency_key=idempotency_key, reference_id=reference_id,
        description='تعدیل موجودی هنگام فعال‌سازی پلن حرفه‌ای',
        metadata={'policy': 'set_to_pro_allocation_on_first_upgrade'},
    )
    _record(
        wallet, tx_type=CoinTransaction.Type.PRO_PLAN_GRANT, amount=coins,
        before_a=before_a, after_a=wallet.available_balance, before_r=before_r, after_r=before_r,
        idempotency_key=f'{idempotency_key}:grant', reference_id=reference_id,
        description='فعال‌سازی پلن حرفه‌ای',
    )
    return wallet


@transaction.atomic
def reserve_message_coins(user, *, amount: int | None = None, idempotency_key: str,
                          reference_id: str = '') -> Wallet:
    amount = amount if amount is not None else settings.TAX_COIN_MESSAGE_COST
    wallet = Wallet.objects.select_for_update().get(user=user)
    if CoinTransaction.objects.filter(wallet=wallet, idempotency_key=idempotency_key).exists():
        return wallet
    if wallet.available_balance < amount:
        raise WalletError(
            'INSUFFICIENT_COINS',
            'موجودی تکس کوین شما برای ارسال پیام کافی نیست.',
            {'required_coins': amount, 'available_coins': wallet.available_balance},
        )
    before_a, before_r = wallet.available_balance, wallet.reserved_balance
    wallet.available_balance = before_a - amount
    wallet.reserved_balance = before_r + amount
    wallet.save(update_fields=['available_balance', 'reserved_balance', 'updated_at'])
    _record(
        wallet, tx_type=CoinTransaction.Type.MESSAGE_RESERVATION, amount=-amount,
        before_a=before_a, after_a=wallet.available_balance, before_r=before_r,
        after_r=wallet.reserved_balance, idempotency_key=idempotency_key,
        reference_id=reference_id, description='تکس کوین رزروشده',
    )
    return wallet


@transaction.atomic
def finalize_message_charge(user, *, amount: int | None = None, idempotency_key: str,
                            reference_id: str = '') -> Wallet:
    amount = amount if amount is not None else settings.TAX_COIN_MESSAGE_COST
    wallet = Wallet.objects.select_for_update().get(user=user)
    if CoinTransaction.objects.filter(wallet=wallet, idempotency_key=idempotency_key).exists():
        return wallet
    if wallet.reserved_balance < amount:
        raise WalletError('INVALID_RESERVATION', 'رزرو معتبری برای نهایی‌سازی وجود ندارد.')
    before_a, before_r = wallet.available_balance, wallet.reserved_balance
    wallet.reserved_balance = before_r - amount
    wallet.save(update_fields=['reserved_balance', 'updated_at'])
    _record(
        wallet, tx_type=CoinTransaction.Type.MESSAGE_CHARGE, amount=-amount,
        before_a=before_a, after_a=before_a, before_r=before_r, after_r=wallet.reserved_balance,
        idempotency_key=idempotency_key, reference_id=reference_id, description='هزینه ارسال پیام',
    )
    return wallet


@transaction.atomic
def release_reservation(user, *, amount: int | None = None, idempotency_key: str,
                        reference_id: str = '') -> Wallet:
    amount = amount if amount is not None else settings.TAX_COIN_MESSAGE_COST
    wallet = Wallet.objects.select_for_update().get(user=user)
    if CoinTransaction.objects.filter(wallet=wallet, idempotency_key=idempotency_key).exists():
        return wallet
    if wallet.reserved_balance < amount:
        raise WalletError('INVALID_RESERVATION', 'رزرو معتبری برای آزادسازی وجود ندارد.')
    before_a, before_r = wallet.available_balance, wallet.reserved_balance
    wallet.reserved_balance = before_r - amount
    wallet.available_balance = before_a + amount
    wallet.save(update_fields=['available_balance', 'reserved_balance', 'updated_at'])
    _record(
        wallet, tx_type=CoinTransaction.Type.RESERVATION_RELEASE, amount=amount,
        before_a=before_a, after_a=wallet.available_balance, before_r=before_r,
        after_r=wallet.reserved_balance, idempotency_key=idempotency_key,
        reference_id=reference_id, description='آزادسازی موجودی رزروشده',
    )
    return wallet


def wallet_snapshot(wallet: Wallet) -> dict:
    cost = settings.TAX_COIN_MESSAGE_COST
    return {
        'available_balance': wallet.available_balance,
        'reserved_balance': wallet.reserved_balance,
        'message_cost': cost,
        'remaining_messages': wallet.available_balance // cost if cost else 0,
    }
