from django.contrib import admin
from django.urls import include, path

from apps.accounts.views import (
    CookieTokenRefreshView, CsrfCookieView, LoginView, LogoutView, MeView, RegisterView,
)
from apps.assistant.health import LivenessView, ReadinessView
from apps.assistant.views import AIRequestDetailView
from apps.billing.views import CheckoutPreviewView, OrderDetailView, OrderListCreateView
from apps.chats.views import ConversationDetailView, ConversationListCreateView, MessageListCreateView
from apps.subscriptions.views import PlanListView, SubscriptionView
from apps.wallet.views import WalletTransactionsView, WalletView

admin.site.site_header = 'مدیریت تکس یار'
admin.site.site_title = 'تکس یار'
admin.site.index_title = 'پنل مدیریت'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/live/', LivenessView.as_view()),
    path('api/health/ready/', ReadinessView.as_view()),
    path('api/v1/auth/csrf/', CsrfCookieView.as_view()),
    path('api/v1/auth/register/', RegisterView.as_view()),
    path('api/v1/auth/login/', LoginView.as_view()),
    path('api/v1/auth/refresh/', CookieTokenRefreshView.as_view()),
    path('api/v1/auth/logout/', LogoutView.as_view()),
    path('api/v1/auth/me/', MeView.as_view()),
    path('api/v1/conversations/', ConversationListCreateView.as_view()),
    path('api/v1/conversations/<uuid:id>/', ConversationDetailView.as_view()),
    path('api/v1/conversations/<uuid:id>/messages/', MessageListCreateView.as_view()),
    path('api/v1/assistant/requests/<uuid:id>/', AIRequestDetailView.as_view()),
    path('api/v1/wallet/', WalletView.as_view()),
    path('api/v1/wallet/transactions/', WalletTransactionsView.as_view()),
    path('api/v1/plans/', PlanListView.as_view()),
    path('api/v1/subscription/', SubscriptionView.as_view()),
    path('api/v1/checkout/preview/', CheckoutPreviewView.as_view()),
    path('api/v1/orders/', OrderListCreateView.as_view()),
    path('api/v1/orders/<uuid:id>/', OrderDetailView.as_view()),
]
