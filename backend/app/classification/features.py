"""Deterministic multi-dimensional feature extraction for query complexity analysis."""

import re
from dataclasses import dataclass

_SIMPLE_CUES = (
    "translate",
    "sentiment",
    "classify",
    "what is",
    "who is",
    "when is",
    "where is",
    "capital of",
    "define",
    "synonym",
    "antonym",
    "yes or no",
    "true or false",
)

_MODERATE_REASONING_CUES = (
    "summarize",
    "summary",
    "compare",
    "contrast",
    "explain",
    "difference",
    "extract",
    "analyze",
    "evaluate",
    "categorize",
    "draft",
    "outline",
)

_COMPLEX_REASONING_CUES = (
    "design",
    "architect",
    "fault-tolerant",
    "fault tolerant",
    "distributed",
    "multi-region",
    "multi-step",
    "step-by-step",
    "prove",
    "derive",
    "tradeoff",
    "trade-off",
    "root cause",
    "scalability",
    "consensus",
    "idempotency",
    "thread-safe",
    "concurrency",
    "research",
    "migration plan",
)

_CONTEXT_HINTS = (
    "document",
    "context",
    "transcript",
    "codebase",
    "attached",
    "contract",
    "policy",
    "logs",
    "dataset",
    "specification",
    "long context",
    "repository",
)

_CONSTRAINT_HINTS = (
    "must",
    "should",
    "ensure",
    "strict",
    "guarantee",
    "constraints",
    "constraint",
    "requirements",
    "compliant",
    "audit trail",
    "without",
)

_STRUCTURED_OUTPUT_CUES = (
    "json",
    "schema",
    "yaml",
    "xml",
    "csv",
    "table",
    "bullet",
    "markdown",
    "key-value",
    "structured",
)

_CODE_ARCH_OUTPUT_CUES = (
    "architecture",
    "python",
    "typescript",
    "javascript",
    "sql",
    "algorithm",
    "code",
    "implementation",
    "pipeline",
    "unit test",
    "microservice",
    "api endpoint",
)


def _matched_cues(text: str, cues: tuple[str, ...]) -> list[str]:
    return [cue for cue in cues if cue in text]


@dataclass(frozen=True)
class ExtractedFeatures:
    """Structured snapshot of query features for persistence and replay."""

    char_count: int
    word_count: int
    sentence_count: int
    estimated_tokens: int
    simple_cues: list[str]
    moderate_reasoning_cues: list[str]
    complex_reasoning_cues: list[str]
    context_cues: list[str]
    constraint_cues: list[str]
    structured_output_cues: list[str]
    code_arch_cues: list[str]
    numbered_steps_count: int
    clause_count: int
    is_arithmetic_lookup: bool
    output_complexity_label: str

    def to_dict(self) -> dict:
        """Return JSON-serializable feature snapshot."""
        return {
            "char_count": self.char_count,
            "word_count": self.word_count,
            "sentence_count": self.sentence_count,
            "estimated_tokens": self.estimated_tokens,
            "simple_cues": self.simple_cues,
            "moderate_reasoning_cues": self.moderate_reasoning_cues,
            "complex_reasoning_cues": self.complex_reasoning_cues,
            "context_cues": self.context_cues,
            "constraint_cues": self.constraint_cues,
            "structured_output_cues": self.structured_output_cues,
            "code_arch_cues": self.code_arch_cues,
            "numbered_steps_count": self.numbered_steps_count,
            "clause_count": self.clause_count,
            "is_arithmetic_lookup": self.is_arithmetic_lookup,
            "output_complexity_label": self.output_complexity_label,
        }


class FeatureExtractor:
    """Extracts length, reasoning, context/constraint, and output-format features."""

    def extract(self, query: str) -> ExtractedFeatures:
        """Analyze raw user query and produce an immutable ExtractedFeatures snapshot."""
        cleaned = query.strip()
        lowered = cleaned.lower()
        words = re.findall(r"\b\w+(?:[-']\w+)*\b", cleaned)
        word_count = len(words)
        char_count = len(cleaned)
        sentences = [s for s in re.split(r"[.!?]+", cleaned) if s.strip()]
        sentence_count = max(1, len(sentences))
        estimated_tokens = max(8, int(round(word_count * 1.4)))

        simple_cues = _matched_cues(lowered, _SIMPLE_CUES)
        moderate_cues = _matched_cues(lowered, _MODERATE_REASONING_CUES)
        complex_cues = _matched_cues(lowered, _COMPLEX_REASONING_CUES)
        context_cues = _matched_cues(lowered, _CONTEXT_HINTS)
        constraint_cues = _matched_cues(lowered, _CONSTRAINT_HINTS)
        structured_cues = _matched_cues(lowered, _STRUCTURED_OUTPUT_CUES)
        code_arch_cues = _matched_cues(lowered, _CODE_ARCH_OUTPUT_CUES)

        numbered_steps = len(re.findall(r"(?:^|\s)\d+[\.\)]\s+", cleaned))
        clause_count = 1 + lowered.count(",") + lowered.count(";") + lowered.count(" and ")
        is_arithmetic = bool(re.search(r"\b\d+\s*[+\-*/]\s*\d+\b", lowered)) and word_count <= 8

        if code_arch_cues:
            output_label = "code_or_architecture"
        elif structured_cues:
            output_label = "structured"
        else:
            output_label = "plain_text"

        return ExtractedFeatures(
            char_count=char_count,
            word_count=word_count,
            sentence_count=sentence_count,
            estimated_tokens=estimated_tokens,
            simple_cues=simple_cues,
            moderate_reasoning_cues=moderate_cues,
            complex_reasoning_cues=complex_cues,
            context_cues=context_cues,
            constraint_cues=constraint_cues,
            structured_output_cues=structured_cues,
            code_arch_cues=code_arch_cues,
            numbered_steps_count=numbered_steps,
            clause_count=clause_count,
            is_arithmetic_lookup=is_arithmetic,
            output_complexity_label=output_label,
        )
