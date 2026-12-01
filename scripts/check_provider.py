"""Verify provider authentication/catalogs only when explicitly requested."""
import argparse
import json
from ai.api_client import APIClient, ProviderError
from config import load_settings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    args = parser.parse_args(argv)
    try:
        settings = load_settings()
        print('Configuration valid; key present:', bool(settings.api_key))
        print('Models:', settings.llm_model, settings.embedding_model)
        if not args.live:
            print('PLAN: GET /key, /models, /embeddings/models. Use --live to execute. No network used.')
            return 0
        api = APIClient(settings)
        try:
            result = api.verify_provider()
            print('Authentication: PASS; exact model catalog availability: PASS')
            print(json.dumps(result, ensure_ascii=True))
            print('Embedding inference: PENDING; LLM inference: NOT TESTED')
        finally:
            api.close()
        return 0
    except (ValueError, ProviderError):
        print('FAIL: provider/configuration verification failed; authentication and availability not confirmed')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
