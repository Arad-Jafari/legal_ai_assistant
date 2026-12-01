"""Registration and provisioning services."""
from __future__ import annotations

from django.db import transaction

from apps.subscriptions.models import Plan, PlanActivation
from apps.wallet.services import credit_initial_free


@transaction.atomic
def register_user(*, email: str, password: str, full_name: str):
    from apps.accounts.models import User

    user = User.objects.create_user(email=email, password=password, full_name=full_name.strip())
    free_plan = Plan.objects.get(code='free')
    PlanActivation.objects.create(user=user, plan=free_plan, status=PlanActivation.Status.ACTIVE)
    credit_initial_free(user)
    return user
