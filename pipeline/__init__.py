"""Translation QA gates and HITL localization store."""

from .qa_gates import QACheckResult, QAEvaluation, evaluate_candidate_qa, evaluate_plural_coverage
from .store import LocalizationStore

__all__ = [
    "LocalizationStore",
    "QACheckResult",
    "QAEvaluation",
    "evaluate_candidate_qa",
    "evaluate_plural_coverage",
]
