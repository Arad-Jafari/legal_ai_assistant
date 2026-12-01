from django.conf import settings
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class LivenessView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({'status': 'ok'})


class ReadinessView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        checks = {'database': False, 'chroma': False, 'rag_live_enabled': settings.RAG_LIVE_ENABLED}
        try:
            connection.ensure_connection()
            checks['database'] = True
        except Exception:  # noqa: BLE001
            checks['database'] = False
        try:
            from apps.assistant.root_config import load_rag_settings
            rag = load_rag_settings()
            checks['chroma'] = rag.chroma_path.exists()
            checks['collection'] = rag.collection_name
        except Exception:  # noqa: BLE001
            checks['chroma'] = False
        ready = checks['database']
        return Response({'ready': ready, 'checks': checks}, status=200 if ready else 503)
