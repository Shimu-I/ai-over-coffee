"""Clearly fictional stories for testing the PDF and email without real news."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .compose import Selection, Story, theme_of, why_it_matters


def sample_selection(now: datetime | None = None) -> Selection:
    now = now or datetime.now(timezone.utc)

    def story(i: int, title: str, source: str, kind: str, hours: int, summary: str, hits: list[str], also=None) -> Story:
        return Story(
            title=title, source=source, url=f"https://example.com/sample/{i}",
            published=now - timedelta(hours=hours), summary=summary, why=why_it_matters(kind, hits),
            kind=kind, score=9.0 - i * 0.4, article_ids=[], also_covered_by=also or [],
            theme=theme_of(kind, hits),
        )

    heads = [
        story(1, "Sample story: Northwind Labs releases Meridian, an open-weights reasoning model", "Sample Lab Blog",
              "company", 5,
              "This is made-up test content. Northwind Labs is a fictional lab that publishes a fictional model called Meridian. "
              "The point of this paragraph is to show how a front-page summary looks when it runs to two or three sentences. "
              "Nothing here is real news.", ["open release"], ["Sample Press", "Sample Daily"]),
        story(2, "Sample story: Contoso Chips unveils an inference accelerator with a larger memory cache", "Sample Press",
              "industry", 8,
              "Another fictional item, written only to fill the layout. It mentions inference and chips so the compute "
              "template for 'why it matters' is exercised. Real editions use each publisher's own words.", ["compute"]),
        story(3, "Sample story: Regulators publish draft safety guidance for frontier model testing", "Sample Daily",
              "industry", 11,
              "Fictional regulators publish fictional draft guidance. This line exists to test wrapping across a narrow column "
              "with a slightly longer summary than the others.", ["policy/safety"]),
        story(4, "Sample story: Fabrikam AI raises funding to build agent tooling for developers", "Sample Press",
              "industry", 14, "A made-up funding round, used to test the business template and a medium-length summary.",
              ["business"]),
        story(5, "Sample story: A new benchmark for long-context retrieval is released", "Sample Lab Blog",
              "company", 20, "A fictional benchmark announcement, kept short.", ["model/capability"]),
    ]
    research = [
        story(6, "Sample paper: Scaling test-time compute for small reasoning models", "Sample arXiv", "research", 9,
              "Fictional abstract. We study how extra computation at answer time changes accuracy for small models, "
              "and find the gains depend on the task. This is test data only.", ["research"]),
        story(7, "Sample paper: Mixture-of-experts routing with load balancing", "Sample arXiv", "research", 12,
              "Fictional abstract about routing tokens to experts so that each expert receives a similar load.", ["research"]),
        story(8, "Sample paper: Evaluating retrieval-augmented generation on private documents", "Sample arXiv", "research", 15,
              "Fictional abstract about measuring whether retrieved passages actually support an answer.", ["research"]),
    ]
    also = [
        story(9, "Sample item: Open-source toolkit adds 4-bit quantization support", "Sample Lab Blog", "company", 26, "Fictional text, here only to show how a shorter story sits on the page.", ["open release"]),
        story(10, "Sample item: Cloud provider expands GPU capacity in two regions", "Sample Press", "industry", 30, "Fictional text, here only to show how a shorter story sits on the page.", ["compute"]),
        story(11, "Sample item: Survey finds developers use coding assistants daily", "Sample Daily", "industry", 33, "Fictional text, here only to show how a shorter story sits on the page.", []),
        story(12, "Sample item: Dataset of licensed images released for research", "Sample Lab Blog", "company", 40, "Fictional text, here only to show how a shorter story sits on the page.", ["research"]),
    ]
    return Selection(heads, research, also, 48, [("Sample arXiv", 26), ("Sample Press", 11), ("Sample Lab Blog", 7),
                                                ("Sample Daily", 4)])
