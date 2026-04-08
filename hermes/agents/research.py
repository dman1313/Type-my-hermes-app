"""Stage 4 — Research agent.

Optionally enriches the story with 1–3 relevant external findings.
Only runs when ContentAnalysis.requires_research is True.
Uses Tavily for search, then Claude to synthesise a concise context pack.
"""

import logging
from typing import Optional

from hermes.agents.base import BaseAgent
from hermes.core.config import settings
from hermes.models.pipeline import ContentAnalysis, ResearchFinding, ResearchPack

logger = logging.getLogger(__name__)

_SYNTHESISE_TOOL = {
    "name": "synthesise_research",
    "description": "Summarise external research findings into a concise context pack for a newsletter editor.",
    "input_schema": {
        "type": "object",
        "properties": {
            "context_summary": {
                "type": "string",
                "description": (
                    "A concise 2-4 sentence paragraph of relevant background context "
                    "that will help the editor enrich the newsletter. "
                    "Do NOT include promotional language. Stay factual and relevant."
                ),
            },
            "key_points": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Up to 3 specific facts or statistics that are most relevant.",
            },
        },
        "required": ["context_summary", "key_points"],
    },
}

_SYSTEM = """You are a research assistant for a school newsletter platform.
Your job is to synthesise a handful of web search results into a brief,
accurate context pack that will help the editorial agent add one or two
meaningful background sentences to a school newsletter article.

Rules:
- Be factual. Only include information clearly supported by the search results.
- Be concise. Max 4 sentences in the summary.
- Never dominate the story. The school event is primary; research is supporting.
- If the search results are not relevant, say so honestly and return minimal context.
- Never include URLs in the context_summary.
"""


class ResearchAgent(BaseAgent):
    """Performs lightweight web research to enrich the story context."""

    async def run(self, analysis: ContentAnalysis) -> ResearchPack:
        if not analysis.requires_research or not analysis.research_queries:
            logger.info("Research not needed — skipping")
            return ResearchPack(was_needed=False)

        if not settings.tavily_api_key:
            logger.warning("TAVILY_API_KEY not set — skipping research")
            return ResearchPack(
                was_needed=True,
                context_summary="[Research skipped — TAVILY_API_KEY not configured]",
            )

        findings = await self._search(analysis.research_queries)
        if not findings:
            return ResearchPack(
                was_needed=True,
                queries_run=analysis.research_queries,
                context_summary="No relevant research results found.",
            )

        pack = await self._synthesise(analysis, findings)
        logger.info(
            "Research complete: %d findings, summary length=%d",
            len(findings),
            len(pack.context_summary),
        )
        return pack

    async def _search(self, queries: list[str]) -> list[ResearchFinding]:
        from tavily import AsyncTavilyClient

        client = AsyncTavilyClient(api_key=settings.tavily_api_key)
        findings: list[ResearchFinding] = []

        for query in queries[:3]:
            try:
                logger.info("Tavily search: %r", query)
                response = await client.search(
                    query=query,
                    max_results=3,
                    search_depth="basic",
                    include_answer=False,
                )
                for result in response.get("results", []):
                    findings.append(
                        ResearchFinding(
                            query=query,
                            title=result.get("title", ""),
                            url=result.get("url", ""),
                            snippet=result.get("content", "")[:500],
                            relevance_score=result.get("score", 0.5),
                        )
                    )
            except Exception as exc:
                logger.warning("Tavily search failed for %r: %s", query, exc)

        # Keep top-scoring findings
        findings.sort(key=lambda f: f.relevance_score, reverse=True)
        return findings[:5]

    async def _synthesise(
        self, analysis: ContentAnalysis, findings: list[ResearchFinding]
    ) -> ResearchPack:
        snippets = "\n\n".join(
            f"Source: {f.title}\n{f.snippet}" for f in findings
        )
        user_prompt = f"""The newsletter story is about: {analysis.summary}

Themes: {', '.join(analysis.themes)}

Here are the web search results:
{snippets}

Please synthesise a brief context pack for the newsletter editor."""

        message = await self._call(
            system=_SYSTEM,
            user=user_prompt,
            tools=[_SYNTHESISE_TOOL],
            tool_choice={"type": "tool", "name": "synthesise_research"},
        )

        data = self._extract_tool_result(message)
        return ResearchPack(
            was_needed=True,
            queries_run=analysis.research_queries,
            findings=findings,
            context_summary=data.get("context_summary", ""),
            sources=[f.url for f in findings],
        )
