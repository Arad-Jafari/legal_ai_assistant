from django.contrib import admin

from apps.assistant.models import AIRequest, AIUsageRecord


class UsageInline(admin.StackedInline):
    model = AIUsageRecord
    extra = 0
    readonly_fields = [f.name for f in AIUsageRecord._meta.fields]


@admin.register(AIRequest)
class AIRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'status', 'rag_status', 'charged_coins', 'created_at')
    list_filter = ('status', 'rag_status')
    search_fields = ('user__email', 'idempotency_key')
    readonly_fields = (
        'id', 'user', 'conversation', 'user_message', 'assistant_message', 'idempotency_key',
        'question', 'status', 'rag_status', 'reserved_coins', 'charged_coins', 'error_code',
        'error_message_fa', 'started_at', 'completed_at', 'created_at', 'updated_at', 'response_payload',
    )
    inlines = [UsageInline]
