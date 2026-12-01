from __future__ import annotations

from django.conf import settings
from rest_framework_simplejwt.authentication import JWTAuthentication


class CookieJWTAuthentication(JWTAuthentication):
    """Prefer Authorization header; fall back to access cookie if present (optional)."""

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)
        raw = request.COOKIES.get(getattr(settings, 'ACCESS_COOKIE_NAME', 'batax_access'))
        if not raw:
            return None
        validated = self.get_validated_token(raw)
        return self.get_user(validated), validated
