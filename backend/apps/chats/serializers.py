from rest_framework import serializers

from apps.assistant.status_map import status_label_fa
from apps.chats.models import Conversation, Message, MessageCitation


class ConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = ('id', 'title', 'created_at', 'updated_at', 'archived_at')
        read_only_fields = ('id', 'created_at', 'updated_at', 'archived_at')


class ConversationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = ('id', 'title')
        read_only_fields = ('id',)
        extra_kwargs = {'title': {'required': False}}


class CitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageCitation
        fields = (
            'source_id', 'record_id', 'law_name', 'instrument_label', 'article_number',
            'article_label', 'page_start', 'page_end', 'source_url', 'legal_status',
            'requires_review', 'citation_label',
        )


class MessageSerializer(serializers.ModelSerializer):
    sources = CitationSerializer(source='citations', many=True, read_only=True)
    status_fa = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = (
            'id', 'role', 'content', 'status', 'status_fa', 'sequence', 'request_id',
            'charged_coins', 'warnings', 'limitations', 'created_at', 'sources',
        )

    def get_status_fa(self, obj):
        return status_label_fa(obj.status) if obj.status else ''
