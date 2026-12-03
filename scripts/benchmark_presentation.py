"""Execute real retrieval routing offline; never authorize embedding or generation."""
import json
from time import perf_counter
from config import ROOT, Settings
from rag.embedder import Embedder
from rag.retriever import LegalRetriever
from rag.retrieval_types import RetrievalRequest, RetrievalAuthorizationError
from rag.legal_reference import ExactReferenceIndex
from rag.dataset_loader import load_dataset
from rag.context_builder import ContextBuilder


def benchmark(spec: dict) -> list[dict]:
    # No credentials loaded, database opened, provider mocked, or vectors invented.
    # These topic queries reach the real paid-retrieval authorization boundary.
    settings = Settings(api_key='')
    embedder = Embedder(settings)
    dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
    index = ExactReferenceIndex.from_store_records({
        row['id']: dict(document=row['text'], metadata=row['metadata'])
        for row in dataset.records
    })
    retriever = LegalRetriever(settings, None, embedder, reference_index=index)
    results = []
    for case in [*spec['questions'], *spec.get('scenarios', [])]:
        started = perf_counter()
        try:
            response = retriever.retrieve(RetrievalRequest(query=case['question'], mode='auto', allow_embeddings=False))
            result = dict(case, classification='PARTIAL', execution='RETRIEVAL_ONLY',
                          retrieved_sources=[dict(record_id=p.record_id, article=p.source_reference.article_number,
                                                  law=p.source_reference.law_name,
                                                  instrument=p.source_reference.instrument_label,
                                                  similarity=p.similarity) for p in response.passages])
            context = ContextBuilder(settings).build(response)
            result['included_source_ids'] = [b.source_id for b in context.blocks if b.included]
            result['omitted_source_ids'] = [b.source_id for b in context.blocks if not b.included]
        except RetrievalAuthorizationError:
            result = dict(case, classification='PARTIAL', execution='BLOCKED_PAID_EMBEDDING', retrieved_sources=None)
        except Exception as error:
            result = dict(case, classification='FAIL', execution='RETRIEVAL_ERROR',
                          error_type=type(error).__name__, retrieved_sources=None)
        result.update(offline_routing_seconds=perf_counter() - started,
                      dataset_sha256=dataset.checksum,
                      evidence_subject_support='NOT_VERIFIED', citation_validity='NOT_EXECUTED',
                      answer_completeness='NOT_EXECUTED', legal_scope='NOT_VERIFIED',
                      live_response_latency=None, provider_token_usage=None)
        results.append(result)
    if embedder.usage:
        raise RuntimeError('Offline benchmark must not invoke embeddings')
    return results


def table_cell(value: str) -> str:
    """Preserve multiline owner scenarios inside a Markdown table cell."""
    return value.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('|', '&#124;').replace('\n', '<br>')


def main():
    spec = json.loads((ROOT / 'evaluation/presentation_questions.json').read_text(encoding='utf-8'))
    results = benchmark(spec)
    report = [
        '# TaxYar presentation question results', '',
        'Assessment: **NOT READY TO CERTIFY SIX SAFE QUESTIONS**.', '',
        'The owner follow-up supplies 30 questions and eight scenarios; all 38 are included, superseding the original 20+5 request. No substitutes were invented.', '',
        'Execution: actual LegalRetriever.retrieve, automatic mode, allow_embeddings=False, empty API key. '
        'No database client was opened. The real ExactReferenceIndex is built from the unchanged 3856-record JSONL corpus. '
        'It is dataset-backed exact-reference retrieval, not a verification of production Chroma contents. '
        'Subject queries stop before the provider/Chroma stages. This is a real routing/preflight check, '
        'not a completed end-to-end retrieval or generation benchmark.', '',
        'PARTIAL means partially executed evaluation, **not** a PARTIAL_EVIDENCE legal answer. '
        'Blocked retrieval has unknown source IDs, not an empty retrieved result. '
        'No question is certified to work. Prior unrelated model reports are not reused as current results.', '',
        '| ID | Owner question | Expected subject | Result | Actual offline routing seconds |',
        '|---|---|---|---|---:|',
    ]
    for row in results:
        report.append(f"| {row['id']} | {table_cell(row['question'])} | {row['subject']} | {row['classification']} — {row['execution']} | {row['offline_routing_seconds']:.6f} |")
    report += ['', '## Per-question evidence and answer checks', '',
               'For every blocked case above: retrieved IDs/article numbers/similarity = unknown; '
               'subject support and legal scope = NOT VERIFIED; generated citation validity and answer '
               'completeness = NOT EXECUTED; live latency and token usage = unavailable. '
               'No live calls were made. Offline routing time is not response latency.', '',
               f"Dataset SHA-256: `{results[0]['dataset_sha256']}`. "
               'The JSON companion records every case and its individual verification fields.', '',
               'SC08 is a demonstration specification, not a concrete missing-law question: '
               'the owner must identify a particular law and amendment before an absence-of-evidence '
               'test can be certified. Executing its supplied text does not prove refusal safety.', '',
               '## Six safest demonstration questions', '',
               '**None qualified on executed evidence.** Ranking six questions would require assumptions. '
               'No PASS is assigned. Obtain an authorized live evaluation or '
               'matching exported execution records before choosing a demonstration shortlist.', '',
               'For 38 cases, a nominal end-to-end run can require up to 38 embedding and 38 generation requests, '
               'with more HTTP attempts possible from existing retries/fallback. No spending authorization '
               'is inferred. A maximum charge requires confirmed prices, input-token limits and retry accounting; '
               'no maximum cost is fabricated here.', '',
               'No legal ground truth has been manufactured. All legal conclusions require source-level '
               'review, including conditions, company type, amendments, chunk completeness and OCR quality.', '',
               'Reproduce offline: `.\\.venv\\Scripts\\python.exe -B -m scripts.benchmark_presentation`.', '']
    (ROOT / 'docs/TAXYAR_DEMO_QUESTION_RESULTS.md').write_text('\n'.join(report), encoding='utf-8')
    (ROOT / 'docs/TAXYAR_DEMO_QUESTION_RESULTS.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Executed {len(results)} routing checks; no paid calls; no certified demo questions.')


if __name__ == '__main__':
    main()
