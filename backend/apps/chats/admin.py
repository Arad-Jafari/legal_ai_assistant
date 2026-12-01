from django.contrib import admin

from apps.chats.models import Conversation, Message, MessageCitation


class CitationInline(admin.TabularInline):
    model = MessageCitation
    extra = 0
    readonly_fields = [f.name for f in MessageCitation._meta.fields]


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'updated_at', 'deleted_at')
    search_fields = ('title', 'user__email')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('conversation', 'role', 'status', 'sequence', 'charged_coins', 'created_at')
    list_filter = ('role', 'status')
    inlines = [CitationInline]
    readonly_fields = ('id', 'conversation', 'role', 'content', 'status', 'sequence', 'request_id', 'charged_coins')
