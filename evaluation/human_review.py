"""Human review export schema and helpers."""
from __future__ import annotations

import csv
import json
from pathlib import Path

REVIEW_FIELDS = [
    'case_id', 'reviewer', 'review_date', 'claim_support', 'answer_correctness',
    'answer_completeness', 'citation_support', 'legal_terminology', 'persian_readability',
    'severity', 'review_notes', 'review_status',
]

RUBRIC = {
    '0': 'incorrect or unsupported',
    '1': 'substantial issues',
    '2': 'partially correct',
    '3': 'mostly correct with minor issues',
    '4': 'fully supported relative to supplied evidence',
}


def export_review_rows(case_results: list[dict], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in case_results:
        rows.append(dict(
            case_id=item.get('case_id'),
            question=(item.get('response_summary') or {}).get('question'),
            status=item.get('status'),
            answer=(item.get('response_summary') or {}).get('answer'),
            cited_source_ids=(item.get('response_summary') or {}).get('cited_source_ids'),
            available_source_ids=(item.get('response_summary') or {}).get('available_source_ids'),
            warnings=(item.get('response_summary') or {}).get('warnings'),
            claim_scaffold=item.get('claim_scaffold') or [],
            review_status='pending_human_review',
            rubric=RUBRIC,
        ))
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


def write_review_csv_template(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_FIELDS)
        writer.writeheader()
    return path
