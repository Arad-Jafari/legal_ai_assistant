from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assistant.services import AssistantServiceError, submit_message
from apps.chats.models import Conversation, Message
from apps.chats.serializers import (
    ConversationCreateSerializer, ConversationSerializer, MessageSerializer,
)


class ConversationListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user, deleted_at__isnull=True)

    def get_serializer_class(self):
        return ConversationCreateSerializer if self.request.method == 'POST' else ConversationSerializer

    def perform_create(self, serializer):
        title = serializer.validated_data.get('title') or 'گفتگوی جدید'
        serializer.save(user=self.request.user, title=title)


class ConversationDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ConversationSerializer
    lookup_field = 'id'

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user, deleted_at__isnull=True)

    def perform_destroy(self, instance):
        instance.soft_delete()


class MessageListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, id):
        conversation = Conversation.objects.filter(
            id=id, user=request.user, deleted_at__isnull=True,
        ).first()
        if not conversation:
            return Response(
                {'code': 'NOT_FOUND', 'message': 'گفتگو یافت نشد.', 'details': {}},
                status=status.HTTP_404_NOT_FOUND,
            )
        messages = Message.objects.filter(conversation=conversation).prefetch_related('citations')
        page = self.paginate(request, messages)
        return Response(MessageSerializer(page, many=True).data)

    def post(self, request, id):
        content = request.data.get('content', '')
        idempotency_key = request.data.get('idempotency_key')
        if not idempotency_key:
            return Response(
                {'code': 'INVALID_REQUEST', 'message': 'کلید یکتای درخواست الزامی است.', 'details': {}},
                status=400,
            )
        try:
            result = submit_message(
                request.user,
                conversation_id=id,
                content=content,
                idempotency_key=str(idempotency_key),
            )
        except AssistantServiceError as error:
            return Response(
                {'code': error.code, 'message': error.message, 'details': error.details},
                status=error.http_status,
            )
        return Response(result, status=status.HTTP_201_CREATED)

    def paginate(self, request, qs):
        try:
            limit = min(int(request.query_params.get('page_size', 50)), 100)
        except ValueError:
            limit = 50
        return list(qs[:limit])
