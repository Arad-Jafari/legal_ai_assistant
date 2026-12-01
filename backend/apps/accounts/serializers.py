from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.services import register_user
from apps.subscriptions.models import PlanActivation
from apps.wallet.services import wallet_snapshot


class RegisterSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True, min_length=8)

    def validate_email(self, value):
        email = User.objects.normalize_email(value)
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError('امکان ثبت‌نام با این ایمیل وجود ندارد.')
        return email

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password_confirm': 'تکرار رمز عبور مطابقت ندارد.'})
        try:
            validate_password(attrs['password'])
        except DjangoValidationError as error:
            raise serializers.ValidationError({'password': list(error.messages)}) from error
        return attrs

    def create(self, validated_data):
        validated_data.pop('password_confirm')
        return register_user(
            email=validated_data['email'],
            password=validated_data['password'],
            full_name=validated_data['full_name'],
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = User.objects.normalize_email(attrs['email'])
        user = authenticate(username=email, password=attrs['password'])
        if user is None or not user.is_active:
            raise serializers.ValidationError('ایمیل یا رمز عبور واردشده صحیح نیست.')
        attrs['user'] = user
        return attrs


class UserSerializer(serializers.ModelSerializer):
    wallet = serializers.SerializerMethodField()
    plan = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ('id', 'email', 'full_name', 'date_joined', 'wallet', 'plan')
        read_only_fields = fields

    def get_wallet(self, obj):
        wallet = getattr(obj, 'wallet', None)
        if wallet is None:
            return None
        return wallet_snapshot(wallet)

    def get_plan(self, obj):
        activation = (
            PlanActivation.objects.select_related('plan')
            .filter(user=obj, status=PlanActivation.Status.ACTIVE)
            .first()
        )
        if not activation:
            return None
        return {
            'code': activation.plan.code,
            'name_fa': activation.plan.name_fa,
            'coin_allocation': activation.plan.coin_allocation,
        }


class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('full_name',)
