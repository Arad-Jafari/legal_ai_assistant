"""Load the repository-root RAG `config.py` without colliding with Django's `config` package."""
from __future__ import annotations

import importlib.util
from functools import lru_cache
from pathlib import Path
from ai.latency import timed


@lru_cache(maxsize=1)
def load_root_config_module():
    path = Path(__file__).resolve().parents[3] / 'config.py'
    spec = importlib.util.spec_from_file_location('batax_root_rag_config', path)
    if spec is None or spec.loader is None:
        raise RuntimeError('Unable to load root RAG config.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@timed('settings_loading')
def load_rag_settings():
    module = load_root_config_module()
    return module.load_settings()
