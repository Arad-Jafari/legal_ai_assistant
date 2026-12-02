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
        checks = {'database': False, 'knowledge_base': False, 'rag_live_enabled': settings.RAG_LIVE_ENABLED}
        try:
            connection.ensure_connection()
            checks['database'] = True
        except Exception:  # noqa: BLE001
            checks['database'] = False
        try:
            from apps.assistant.root_config import load_rag_settings
            from rag.knowledge_base import lightweight_readiness
            rag = load_rag_settings()
            knowledge = lightweight_readiness(
                rag.chroma_path,
                rag.data_path,
                collection=rag.collection_name,
                records=rag.ingest_expected_records,
                embedding_model=rag.embedding_model,
                dimensions=rag.dimensions,
            )
            checks['knowledge_base'] = bool(knowledge['ready'])
            checks['knowledge_records'] = knowledge['records']
            checks['embedding_model'] = knowledge['embedding_model']
        except Exception:  # noqa: BLE001
            checks['knowledge_base'] = False
        ready = checks['database'] and checks.get('knowledge_base') is True
        return Response({'ready': ready, 'checks': checks}, status=200 if ready else 503)
