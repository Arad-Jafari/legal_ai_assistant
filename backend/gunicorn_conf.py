"""Worker-only warmup; importing this configuration opens no database clients."""


def post_worker_init(worker):
    # Gunicorn invokes this after fork and application initialization. Do not move
    # assistant construction into configuration import or a master-process hook.
    try:
        from apps.assistant.rag_service import warm_assistant

        warm_assistant()
    except Exception as error:
        # Preserve current lazy retry behavior; never log raw exception contents.
        worker.log.warning(
            'TaxYar warmup failed (%s); lazy initialization retained',
            type(error).__name__,
        )
