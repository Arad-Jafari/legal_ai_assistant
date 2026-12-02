"""Explicit, side-effect-free configuration loading for TaxYar RAG (GapGPT)."""
from dataclasses import dataclass, field
import os
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
QUERY_INSTRUCTION = ('Given a question about Iranian civil, commercial, constitutional, taxation, '
                     'business, or social security law, retrieve the most relevant legal provisions, '
                     'articles, clauses, and regulatory passages that can answer the question.')

GAPGPT_BASE_URL = 'https://api.gapgpt.ir/v1'
GAPGPT_BASE_URL_ALT = 'https://api.gapapi.com/v1'
ALLOWED_BASE_URLS = frozenset({GAPGPT_BASE_URL, GAPGPT_BASE_URL_ALT})
LLM_MODEL_ID = 'qwen3.6-35b-a3b'
SUPPORTED_LLM_MODELS = frozenset({LLM_MODEL_ID, 'gapgpt-deepseek-v4.1-flash'})
EMBEDDING_MODEL_ID = 'gemini-embedding-001'
EMBEDDING_DIMENSIONS = 3072
V3_COLLECTION = 'iranian_legal_gemini_embedding_001_v3'


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)
    base_url: str = GAPGPT_BASE_URL
    llm_model: str = LLM_MODEL_ID
    embedding_model: str = EMBEDDING_MODEL_ID
    dimensions: int = EMBEDDING_DIMENSIONS
    batch_size: int = 8
    timeout: float = 60.0
    query_instruction: str = QUERY_INSTRUCTION
    app_name: str = 'TaxYar'
    environment: str = 'development'
    debug: bool = True
    provider: str = 'gapgpt'
    max_retries: int = 3
    test_max_texts: int = 20
    chroma_path: Path = ROOT / 'storage/chroma/v3'
    collection_name: str = V3_COLLECTION
    data_path: Path = ROOT / 'data/processed/legal_rag_all.jsonl'
    full_data_path: Path = ROOT / 'data/processed/legal_rag_all.jsonl'
    log_level: str = 'INFO'
    distance_metric: str = 'cosine'
    ingest_batch_size: int = 8
    ingest_expected_records: int = 3856
    ingest_schema_version: int = 1
    ingest_log_path: Path = ROOT / 'storage/ingestion'
    ingest_report_path: Path = ROOT / 'storage/ingestion/report.json'
    retrieval_candidate_k: int = 20
    retrieval_top_k: int = 5
    retrieval_max_top_k: int = 20
    retrieval_min_similarity: float | None = None
    retrieval_query_max_chars: int = 4000
    retrieval_exact_lookup_enabled: bool = True
    retrieval_context_max_chars: int = 16000
    retrieval_max_passages: int = 5
    retrieval_eval_max_queries: int = 40
    eval_path: Path = ROOT / 'data/evaluation/retrieval_queries.jsonl'
    eval_report_path: Path = ROOT / 'storage/evaluation'
    llm_temperature: float = 0.2
    llm_top_p: float = 1.0
    # Thinking models (qwen3.6-35b-a3b) spend completion budget on reasoning first.
    llm_max_output_tokens: int = 4096
    llm_max_input_chars: int = 24000
    llm_timeout: float = 120.0
    llm_max_retries: int = 2
    llm_system_prompt_path: Path = ROOT / 'prompts/system_prompt.txt'
    llm_require_citations: bool = True
    llm_smoke_max_requests: int = 6
    llm_smoke_max_total_output_tokens: int = 9000
    generation_report_path: Path = ROOT / 'storage/generation'
    app_version: str = '0.1.0'
    pipeline_default_mode: str = 'auto'
    pipeline_default_live: bool = False
    pipeline_include_diagnostics: bool = False
    pipeline_smoke_max_cases: int = 8
    pipeline_smoke_max_embedding_requests: int = 8
    pipeline_smoke_max_llm_requests: int = 8
    pipeline_interactive_max_requests: int = 20
    pipeline_report_path: Path = ROOT / 'storage/pipeline'
    rag_eval_path: Path = ROOT / 'data/evaluation/rag_evaluation_v1.jsonl'
    rag_eval_report_path: Path = ROOT / 'storage/evaluation/rag'
    rag_eval_experiment_path: Path = ROOT / 'storage/evaluation/experiments'
    rag_eval_human_review_path: Path = ROOT / 'storage/evaluation/human_review'
    rag_eval_max_cases: int = 60
    rag_eval_max_embedding_requests: int = 60
    rag_eval_max_generation_requests: int = 60
    rag_eval_max_judge_requests: int = 0
    rag_eval_max_total_output_tokens: int = 90000
    rag_eval_pilot_max_cases: int = 6
    rag_experiment_max_embedding_requests: int = 40
    rag_experiment_max_generation_requests: int = 24
    cost_embedding_input_per_1m: float = 0.15
    cost_llm_input_per_1m: float = 0.10
    cost_llm_output_per_1m: float = 0.90
    cost_currency: str = 'USD'
    knowledge_version: str = 'v3'
    embedding_query_instruction_enabled: bool = False

    def __post_init__(self):
        if self.base_url.rstrip('/') not in {url.rstrip('/') for url in ALLOWED_BASE_URLS}:
            raise ValueError('This build supports GapGPT HTTPS endpoints only')
        if not self.llm_model.strip() or not self.embedding_model.strip():
            raise ValueError('Model identifiers must not be empty')
        if self.dimensions != EMBEDDING_DIMENSIONS or self.batch_size < 1 or not 0 < self.timeout <= 300:
            raise ValueError('Invalid dimensions, batch size, or timeout')
        if self.query_instruction != QUERY_INSTRUCTION:
            raise ValueError('Use the selected retrieval instruction')
        if (self.provider != 'gapgpt' or self.llm_model not in SUPPORTED_LLM_MODELS
                or self.embedding_model != EMBEDDING_MODEL_ID):
            raise ValueError('Unsupported provider or GapGPT model identifiers')
        if not 0 <= self.max_retries <= 5 or not 1 <= self.test_max_texts <= 20:
            raise ValueError('Retries must be 0..5 and smoke test limit 1..20')
        if type(self.debug) is not bool:
            raise ValueError('DEBUG must be a boolean')
        if any(not value.strip() for value in (self.app_name, self.environment, self.collection_name)):
            raise ValueError('Application, environment, and collection strings are required')
        if self.log_level not in {'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'}:
            raise ValueError('Invalid logging level')
        if self.distance_metric != 'cosine':
            raise ValueError('Cosine distance is required')
        if any(type(n) is not int or n < 1 for n in
               (self.ingest_batch_size, self.ingest_expected_records, self.ingest_schema_version)):
            raise ValueError('Ingestion counts and schema version must be positive integers')
        if any(type(n) is not int or n < 1 for n in (
                self.retrieval_candidate_k, self.retrieval_top_k, self.retrieval_max_top_k,
                self.retrieval_query_max_chars, self.retrieval_context_max_chars,
                self.retrieval_max_passages, self.retrieval_eval_max_queries)):
            raise ValueError('Retrieval limits must be positive integers')
        if self.retrieval_top_k > self.retrieval_max_top_k:
            raise ValueError('RETRIEVAL_TOP_K cannot exceed RETRIEVAL_MAX_TOP_K')
        if self.retrieval_candidate_k < self.retrieval_top_k:
            raise ValueError('RETRIEVAL_CANDIDATE_K must be at least RETRIEVAL_TOP_K')
        if self.retrieval_candidate_k > 100:
            raise ValueError('RETRIEVAL_CANDIDATE_K exceeds the supported maximum of 100')
        if self.retrieval_max_passages > self.retrieval_max_top_k:
            raise ValueError('RETRIEVAL_MAX_PASSAGES cannot exceed RETRIEVAL_MAX_TOP_K')
        if self.retrieval_eval_max_queries > 40:
            raise ValueError('RETRIEVAL_EVAL_MAX_QUERIES cannot exceed 40')
        if type(self.retrieval_exact_lookup_enabled) is not bool:
            raise ValueError('RETRIEVAL_EXACT_LOOKUP_ENABLED must be a boolean')
        if self.retrieval_min_similarity is not None:
            if not isinstance(self.retrieval_min_similarity, (int, float)) or isinstance(self.retrieval_min_similarity, bool):
                raise ValueError('RETRIEVAL_MIN_SIMILARITY must be a float in [-1, 1] or empty')
            score = float(self.retrieval_min_similarity)
            if not -1.0 <= score <= 1.0:
                raise ValueError('RETRIEVAL_MIN_SIMILARITY must be a float in [-1, 1] or empty')
            object.__setattr__(self, 'retrieval_min_similarity', score)
        if not isinstance(self.llm_temperature, (int, float)) or isinstance(self.llm_temperature, bool):
            raise ValueError('LLM_TEMPERATURE must be a number')
        temperature = float(self.llm_temperature)
        if not 0.0 <= temperature <= 2.0:
            raise ValueError('LLM_TEMPERATURE must be within [0, 2]')
        object.__setattr__(self, 'llm_temperature', temperature)
        if not isinstance(self.llm_top_p, (int, float)) or isinstance(self.llm_top_p, bool):
            raise ValueError('LLM_TOP_P must be a number')
        top_p = float(self.llm_top_p)
        if not 0.0 < top_p <= 1.0:
            raise ValueError('LLM_TOP_P must be within (0, 1]')
        object.__setattr__(self, 'llm_top_p', top_p)
        if type(self.llm_max_output_tokens) is not int or not 1 <= self.llm_max_output_tokens <= 8192:
            raise ValueError('LLM_MAX_OUTPUT_TOKENS must be an integer in 1..8192')
        if type(self.llm_max_input_chars) is not int or not 1000 <= self.llm_max_input_chars <= 200000:
            raise ValueError('LLM_MAX_INPUT_CHARS must be an integer in 1000..200000')
        if not isinstance(self.llm_timeout, (int, float)) or not 0 < float(self.llm_timeout) <= 600:
            raise ValueError('LLM_TIMEOUT_SECONDS must be within (0, 600]')
        object.__setattr__(self, 'llm_timeout', float(self.llm_timeout))
        if type(self.llm_max_retries) is not int or not 0 <= self.llm_max_retries <= 5:
            raise ValueError('LLM_MAX_RETRIES must be an integer in 0..5')
        if type(self.llm_require_citations) is not bool:
            raise ValueError('LLM_REQUIRE_CITATIONS must be a boolean')
        if type(self.llm_smoke_max_requests) is not int or not 1 <= self.llm_smoke_max_requests <= 20:
            raise ValueError('LLM_SMOKE_MAX_REQUESTS must be an integer in 1..20')
        if type(self.llm_smoke_max_total_output_tokens) is not int or not 100 <= self.llm_smoke_max_total_output_tokens <= 100000:
            raise ValueError('LLM_SMOKE_MAX_TOTAL_OUTPUT_TOKENS must be an integer in 100..100000')
        if not self.app_version.strip():
            raise ValueError('APP_VERSION must be nonempty')
        if self.pipeline_default_mode not in {'auto', 'semantic', 'exact'}:
            raise ValueError('PIPELINE_DEFAULT_MODE must be auto, semantic, or exact')
        if type(self.pipeline_default_live) is not bool or type(self.pipeline_include_diagnostics) is not bool:
            raise ValueError('Pipeline boolean settings must be true or false')
        for name, value, low, high in (
            ('PIPELINE_SMOKE_MAX_CASES', self.pipeline_smoke_max_cases, 1, 20),
            ('PIPELINE_SMOKE_MAX_EMBEDDING_REQUESTS', self.pipeline_smoke_max_embedding_requests, 1, 20),
            ('PIPELINE_SMOKE_MAX_LLM_REQUESTS', self.pipeline_smoke_max_llm_requests, 1, 20),
            ('PIPELINE_INTERACTIVE_MAX_REQUESTS', self.pipeline_interactive_max_requests, 1, 100),
            ('RAG_EVAL_MAX_CASES', self.rag_eval_max_cases, 1, 200),
            ('RAG_EVAL_MAX_EMBEDDING_REQUESTS', self.rag_eval_max_embedding_requests, 0, 200),
            ('RAG_EVAL_MAX_GENERATION_REQUESTS', self.rag_eval_max_generation_requests, 0, 200),
            ('RAG_EVAL_MAX_JUDGE_REQUESTS', self.rag_eval_max_judge_requests, 0, 200),
            ('RAG_EVAL_MAX_TOTAL_OUTPUT_TOKENS', self.rag_eval_max_total_output_tokens, 0, 1_000_000),
            ('RAG_EVAL_PILOT_MAX_CASES', self.rag_eval_pilot_max_cases, 1, 60),
            ('RAG_EXPERIMENT_MAX_EMBEDDING_REQUESTS', self.rag_experiment_max_embedding_requests, 1, 200),
            ('RAG_EXPERIMENT_MAX_GENERATION_REQUESTS', self.rag_experiment_max_generation_requests, 0, 200),
        ):
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f'{name} must be an integer in {low}..{high}')
        for name in ('cost_embedding_input_per_1m', 'cost_llm_input_per_1m', 'cost_llm_output_per_1m'):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0 or value != value:
                raise ValueError(f'{name} must be a nonnegative finite number')
            object.__setattr__(self, name, float(value))
        if not self.cost_currency.strip():
            raise ValueError('COST_CURRENCY must be nonempty')
        if self.knowledge_version != 'v3':
            raise ValueError('Active knowledge version must be v3 for this build')
        if type(self.embedding_query_instruction_enabled) is not bool:
            raise ValueError('EMBEDDING_QUERY_INSTRUCTION_ENABLED must be a boolean')
        for name in ('chroma_path', 'data_path', 'full_data_path', 'ingest_log_path', 'ingest_report_path',
                     'eval_path', 'eval_report_path', 'llm_system_prompt_path', 'generation_report_path',
                     'pipeline_report_path', 'rag_eval_path', 'rag_eval_report_path',
                     'rag_eval_experiment_path', 'rag_eval_human_review_path'):
            path = Path(getattr(self, name))
            object.__setattr__(self, name, (ROOT / path).resolve())
        if self.ingest_report_path.suffix.lower() != '.json' or self.ingest_report_path in (self.data_path, self.full_data_path):
            raise ValueError('Ingestion report must be a separate JSON file')
        if self.llm_system_prompt_path.suffix.lower() != '.txt':
            raise ValueError('LLM_SYSTEM_PROMPT_PATH must be a .txt file')
        object.__setattr__(self, 'base_url', self.base_url.rstrip('/'))


def load_settings(env_file: Path | None = None) -> Settings:
    """Process environment overrides the local file; never mutate os.environ."""
    values = {**dotenv_values(env_file or ROOT / '.env', interpolate=False), **os.environ}
    defaults = Settings(api_key='')

    def boolean(value: str, name: str = 'DEBUG') -> bool:
        if value.lower() not in {'true', 'false'}:
            raise ValueError(f'{name} must be true or false')
        return value.lower() == 'true'

    def number(name, default, cast=int):
        try:
            return cast(values.get(name, default))
        except (ValueError, TypeError):
            raise ValueError(f'{name} must be a valid number') from None

    raw_threshold = values.get('RETRIEVAL_MIN_SIMILARITY', '')
    if raw_threshold is None or str(raw_threshold).strip() == '':
        min_similarity = None
    else:
        try:
            min_similarity = float(raw_threshold)
        except (ValueError, TypeError):
            raise ValueError('RETRIEVAL_MIN_SIMILARITY must be a valid number or empty') from None

    # Prefer GapGPT-specific credentials. OPENAI_* remains as a compatibility alias only
    # when AI_PROVIDER is gapgpt — never as an OpenRouter production path.
    api_key = (values.get('GAPGPT_API_KEY') or values.get('OPENAI_API_KEY') or '').strip()
    base_url = values.get('GAPGPT_BASE_URL') or values.get('OPENAI_BASE_URL') or defaults.base_url

    return Settings(
        api_key=api_key,
        base_url=base_url,
        llm_model=values.get('LLM_MODEL', defaults.llm_model),
        embedding_model=values.get('EMBEDDING_MODEL', defaults.embedding_model),
        dimensions=number('EMBEDDING_DIMENSIONS', str(EMBEDDING_DIMENSIONS)),
        batch_size=number('EMBEDDING_BATCH_SIZE', '8'),
        timeout=number('API_TIMEOUT_SECONDS', '60', float),
        query_instruction=values.get('QUERY_INSTRUCTION', defaults.query_instruction),
        app_name=values.get('APP_NAME', defaults.app_name),
        environment=values.get('APP_ENV', defaults.environment),
        debug=boolean(values.get('DEBUG', 'true')),
        provider=values.get('AI_PROVIDER', 'gapgpt'),
        max_retries=number('API_MAX_RETRIES', '3'),
        test_max_texts=number('EMBEDDING_TEST_MAX_TEXTS', '20'),
        chroma_path=Path(values.get('CHROMA_PATH', 'storage/chroma/v3')),
        collection_name=values.get('COLLECTION_NAME', defaults.collection_name),
        data_path=Path(values.get('DATA_PATH', 'data/processed/legal_rag_all.jsonl')),
        full_data_path=Path(values.get('FULL_DATA_PATH', 'data/processed/legal_rag_all.jsonl')),
        log_level=values.get('LOG_LEVEL', 'INFO'),
        distance_metric=values.get('CHROMA_DISTANCE_METRIC', 'cosine'),
        ingest_batch_size=number('INGEST_BATCH_SIZE', '8'),
        ingest_expected_records=number('INGEST_EXPECTED_RECORDS', '3856'),
        ingest_schema_version=number('INGEST_SCHEMA_VERSION', '1'),
        ingest_log_path=Path(values.get('INGEST_LOG_PATH', 'storage/ingestion')),
        ingest_report_path=Path(values.get('INGEST_REPORT_PATH', 'storage/ingestion/report.json')),
        retrieval_candidate_k=number('RETRIEVAL_CANDIDATE_K', '20'),
        retrieval_top_k=number('RETRIEVAL_TOP_K', '5'),
        retrieval_max_top_k=number('RETRIEVAL_MAX_TOP_K', '20'),
        retrieval_min_similarity=min_similarity,
        retrieval_query_max_chars=number('RETRIEVAL_QUERY_MAX_CHARS', '4000'),
        retrieval_exact_lookup_enabled=boolean(
            values.get('RETRIEVAL_EXACT_LOOKUP_ENABLED', 'true'), 'RETRIEVAL_EXACT_LOOKUP_ENABLED'),
        retrieval_context_max_chars=number('RETRIEVAL_CONTEXT_MAX_CHARS', '16000'),
        retrieval_max_passages=number('RETRIEVAL_MAX_PASSAGES', '5'),
        retrieval_eval_max_queries=number('RETRIEVAL_EVAL_MAX_QUERIES', '40'),
        eval_path=Path(values.get('EVAL_PATH', 'data/evaluation/retrieval_queries.jsonl')),
        eval_report_path=Path(values.get('EVAL_REPORT_PATH', 'storage/evaluation')),
        llm_temperature=number('LLM_TEMPERATURE', '0.2', float),
        llm_top_p=number('LLM_TOP_P', '1.0', float),
        llm_max_output_tokens=number('LLM_MAX_OUTPUT_TOKENS', '4096'),
        llm_max_input_chars=number('LLM_MAX_INPUT_CHARS', '24000'),
        llm_timeout=number('LLM_TIMEOUT_SECONDS', '120', float),
        llm_max_retries=number('LLM_MAX_RETRIES', '2'),
        llm_system_prompt_path=Path(values.get('LLM_SYSTEM_PROMPT_PATH', 'prompts/system_prompt.txt')),
        llm_require_citations=boolean(values.get('LLM_REQUIRE_CITATIONS', 'true'), 'LLM_REQUIRE_CITATIONS'),
        llm_smoke_max_requests=number('LLM_SMOKE_MAX_REQUESTS', '6'),
        llm_smoke_max_total_output_tokens=number('LLM_SMOKE_MAX_TOTAL_OUTPUT_TOKENS', '9000'),
        generation_report_path=Path(values.get('GENERATION_REPORT_PATH', 'storage/generation')),
        app_version=values.get('APP_VERSION', defaults.app_version),
        pipeline_default_mode=values.get('PIPELINE_DEFAULT_MODE', defaults.pipeline_default_mode),
        pipeline_default_live=boolean(
            values.get('PIPELINE_DEFAULT_LIVE', 'false'), 'PIPELINE_DEFAULT_LIVE'),
        pipeline_include_diagnostics=boolean(
            values.get('PIPELINE_INCLUDE_DIAGNOSTICS', 'false'), 'PIPELINE_INCLUDE_DIAGNOSTICS'),
        pipeline_smoke_max_cases=number('PIPELINE_SMOKE_MAX_CASES', '8'),
        pipeline_smoke_max_embedding_requests=number('PIPELINE_SMOKE_MAX_EMBEDDING_REQUESTS', '8'),
        pipeline_smoke_max_llm_requests=number('PIPELINE_SMOKE_MAX_LLM_REQUESTS', '8'),
        pipeline_interactive_max_requests=number('PIPELINE_INTERACTIVE_MAX_REQUESTS', '20'),
        pipeline_report_path=Path(values.get('PIPELINE_REPORT_PATH', 'storage/pipeline')),
        rag_eval_path=Path(values.get('RAG_EVAL_PATH', 'data/evaluation/rag_evaluation_v1.jsonl')),
        rag_eval_report_path=Path(values.get('RAG_EVAL_REPORT_PATH', 'storage/evaluation/rag')),
        rag_eval_experiment_path=Path(values.get('RAG_EVAL_EXPERIMENT_PATH', 'storage/evaluation/experiments')),
        rag_eval_human_review_path=Path(values.get('RAG_EVAL_HUMAN_REVIEW_PATH', 'storage/evaluation/human_review')),
        rag_eval_max_cases=number('RAG_EVAL_MAX_CASES', '60'),
        rag_eval_max_embedding_requests=number('RAG_EVAL_MAX_EMBEDDING_REQUESTS', '60'),
        rag_eval_max_generation_requests=number('RAG_EVAL_MAX_GENERATION_REQUESTS', '60'),
        rag_eval_max_judge_requests=number('RAG_EVAL_MAX_JUDGE_REQUESTS', '0'),
        rag_eval_max_total_output_tokens=number('RAG_EVAL_MAX_TOTAL_OUTPUT_TOKENS', '90000'),
        rag_eval_pilot_max_cases=number('RAG_EVAL_PILOT_MAX_CASES', '6'),
        rag_experiment_max_embedding_requests=number('RAG_EXPERIMENT_MAX_EMBEDDING_REQUESTS', '40'),
        rag_experiment_max_generation_requests=number('RAG_EXPERIMENT_MAX_GENERATION_REQUESTS', '24'),
        cost_embedding_input_per_1m=number('COST_EMBEDDING_INPUT_PER_1M', '0.15', float),
        cost_llm_input_per_1m=number('COST_LLM_INPUT_PER_1M', '0.10', float),
        cost_llm_output_per_1m=number('COST_LLM_OUTPUT_PER_1M', '0.90', float),
        cost_currency=values.get('COST_CURRENCY', defaults.cost_currency),
        knowledge_version=values.get('KNOWLEDGE_VERSION', 'v3'),
        embedding_query_instruction_enabled=boolean(
            values.get('EMBEDDING_QUERY_INSTRUCTION_ENABLED', 'false'),
            'EMBEDDING_QUERY_INSTRUCTION_ENABLED'),
    )
