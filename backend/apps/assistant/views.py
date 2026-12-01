from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assistant.models import AIRequest
from apps.assistant.services import serialize_ai_request


class AIRequestDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, id):
        ai_request = AIRequest.objects.filter(user=request.user, id=id).first()
        if not ai_request:
            return Response({'code': 'NOT_FOUND', 'message': 'درخواست یافت نشد.', 'details': {}}, status=404)
        return Response(serialize_ai_request(ai_request))
