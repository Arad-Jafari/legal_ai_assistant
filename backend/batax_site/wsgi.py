"""
WSGI config for config project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parents[1]
project_root = backend_dir.parent
sys.path = [p for p in sys.path if p not in {str(backend_dir), str(project_root)}]
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(backend_dir))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'batax_site.settings')

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
