"""
Confidence scoring.

confidence = base_score(source_type) + agreement_bonus - fallback_penalty,
clamped to [0, 1]. overall_confidence is the mean of populated field
confidences. Kept in its own module so the scoring policy can be tuned
independently of the merge mechanics.
"""

from src.models import BASE_CONFIDENCE

AGREEMENT_BONUS = 0.15
FALLBACK_MATCH_PENALTY = 0.20


def field_confidence(winning_source_type: str, agreement: bool = False, used_fallback_match: bool = False) -> float:
    score = BASE_CONFIDENCE.get(winning_source_type, 0.5)
    if agreement:
        score += AGREEMENT_BONUS
    if used_fallback_match:
        score -= FALLBACK_MATCH_PENALTY
    return max(0.0, min(1.0, round(score, 3)))


def overall_confidence(field_confidences: list) -> float | None:
    values = [c for c in field_confidences if c is not None]
    if not values:
        return None
    return round(sum(values) / len(values), 3)
