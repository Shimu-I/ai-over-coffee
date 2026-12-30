"""Transparent importance score. Every part of the number can be inspected."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

# (pattern, weight, name). Each group counts once per story.
POSITIVE = [
    (r"\b(open[- ]source|open[- ]weights?|open model|open[- ]sourced)\b", 1.2, "open release"),
    (r"\b(releas(?:e|es|ed|ing)|launch(?:es|ed|ing)?|introduc(?:e|es|ed|ing)|unveil(?:s|ed|ing)?|announc(?:e|es|ed|ing))\b", 1.0, "announcement"),
    (r"\b(gpt|claude|gemini|llama|mistral|deepseek|grok|qwen|sora|veo|phi|gemma|nemotron|command r)\b", 1.0, "known model family"),
    (r"\b(openai|anthropic|nvidia|deepmind|google|meta|xai|spacexsi|microsoft|mistral ai|cohere|alibaba|hugging face)\b", 0.8, "frontier lab"),
    (r"\b(computer vision|vision[- ]language|image (?:generation|recognition|segmentation)|video (?:generation|understanding)|object detection|3d reconstruction)\b", 0.6, "vision"),
    (r"\b(model|llm|reasoning|agents?|multimodal|benchmark|state[- ]of[- ]the[- ]art|sota|foundation model)\b", 0.6, "model/capability"),
    (r"\b(acquir(?:e|es|ed|ition)|partnership|funding|raises?|invest(?:s|ed|ment)?|billion)\b", 0.8, "business"),
    (r"\b(regulation|regulator|policy|safety|alignment|ai act|executive order|lawsuit|copyright|ban(?:s|ned)?|(?:cyber)?security|breach|hack(?:ers?|ed)|stolen|theft)\b", 0.9, "policy/safety"),
    (r"\b(chips?|gpus?|tpus?|data ?cent(?:er|re)s?|inference|training cluster|supercomputer|compute)\b", 0.6, "compute"),
    (r"\b(paper|research|study|dataset|architecture|scaling)\b", 0.4, "research"),
]

# Strong negatives make a story ineligible for the front page.
STRONG_NEGATIVE = [
    (r"\b(webinar|sponsored|giveaway|discount|coupon|promo(?:tion)?|register now|join us|subscribe|newsletter|podcast|livestream|hiring|job opening)\b", "promotional"),
    (r"\b(you won'?t believe|shocking|mind[- ]blowing|this changes everything|\d+ (?:ways|tips|tricks|things|reasons))\b", "clickbait"),
    (r"\b(top \d+|best [\w\s-]{0,30}(?:of|for) \d{4}|buying guide|deals?)\b", "listicle/shopping"),
]
SOFT_NEGATIVE = [
    (r"\b(rumou?rs?|reportedly|allegedly|leak(?:ed|s)?|could|might|may)\b", -0.4, "speculative wording"),
    (r"\b(year in review|round-?up|recap|(?:latest|biggest|top|favou?rite)\b.{0,30}\b(?:we announced|announcements|moments|stories)"
     r"|this (?:week|month) in)\b", -2.5, "round-up"),
    (r"\b(case study|customer story|customer spotlight)\b", -1.0, "marketing"),
]

KEYWORD_CAP = 3.0
RECENCY_HALF_LIFE_HOURS = 18.0


@dataclass
class Score:
    total: float
    parts: dict[str, float]
    positive_hits: list[str] = field(default_factory=list)
    negative_hits: list[str] = field(default_factory=list)
    strong_negative: bool = False
    age_hours: float = 0.0


def score_story(
    *,
    title: str,
    summary: str,
    reliability: int,
    published: datetime | None,
    n_sources: int,
    now: datetime | None = None,
) -> Score:
    now = now or datetime.now(timezone.utc)
    text = f"{title}. {summary[:240]}".lower()
    title_l = title.lower()

    age_h = 0.0
    if published:
        age_h = max(0.0, (now - published).total_seconds() / 3600)
    recency = 2.5 * math.pow(0.5, age_h / RECENCY_HALF_LIFE_HOURS)
    rel = 3.0 * max(1, min(5, reliability)) / 5.0
    coverage = 1.0 * min(max(n_sources, 1) - 1, 3)

    kw = 0.0
    hits: list[str] = []
    for pat, weight, name in POSITIVE:
        if re.search(pat, text):
            kw += weight
            hits.append(name)
    kw = min(kw, KEYWORD_CAP)

    neg = 0.0
    neg_hits: list[str] = []
    strong = False
    for pat, name in STRONG_NEGATIVE:
        if re.search(pat, title_l) or re.search(pat, text[:160]):
            strong = True
            neg_hits.append(name)
    for pat, weight, name in SOFT_NEGATIVE:
        if re.search(pat, title_l):
            neg += weight
            neg_hits.append(name)

    parts = {"source": rel, "recency": recency, "coverage": coverage, "keywords": kw, "penalties": neg}
    return Score(
        total=round(sum(parts.values()), 3),
        parts={k: round(v, 3) for k, v in parts.items()},
        positive_hits=hits,
        negative_hits=neg_hits,
        strong_negative=strong,
        age_hours=round(age_h, 1),
    )


def eligible_for_headlines(score: Score, min_score: float) -> bool:
    return score.total >= min_score and bool(score.positive_hits) and not score.strong_negative
