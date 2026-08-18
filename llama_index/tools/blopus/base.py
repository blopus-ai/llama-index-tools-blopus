"""Blopus tool spec for LlamaIndex."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Sequence

from llama_index.core.tools.tool_spec.base import BaseToolSpec

_MISSING_KEY = (
    "No Blopus API key. Pass api_key=... or set the BLOPUS_API_KEY environment variable. "
    "Create a key at https://blopus.ai/app"
)


class BlopusToolSpec(BaseToolSpec):
    """Web search and page fetch, backed by the Blopus index.

    Args:
        api_key: Blopus API key. Falls back to ``BLOPUS_API_KEY``.
        count: Default number of search results. Served in blocks of 10, so this rounds up.
        freshness: Default date filter (``pd``, ``pw``, ``pm``, ``p3m``, ``p1y``, ``all``).
        news_only: Restrict searches to newsroom sources.
        include_content: Return cleaned page text inline with search results.

    Example:
        >>> from llama_index.tools.blopus import BlopusToolSpec
        >>> tools = BlopusToolSpec(api_key="blp_live_...").to_tool_list()
    """

    spec_functions = ["blopus_search", "blopus_fetch"]

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        count: int = 10,
        freshness: str = "all",
        news_only: bool = False,
        include_content: bool = False,
        min_words: Optional[int] = None,
        include_images: bool = False,
        topics: Optional[List[str]] = None,
        exclude_topics: Optional[List[str]] = None,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> None:
        key = api_key or os.environ.get("BLOPUS_API_KEY")
        if not key:
            raise ValueError(_MISSING_KEY)

        from blopus import Blopus

        kwargs: Dict[str, Any] = {}
        if base_url:
            kwargs["base_url"] = base_url
        if timeout is not None:
            kwargs["timeout"] = timeout

        self._client = Blopus(api_key=key, **kwargs)
        self._count = count
        self._freshness = freshness
        self._news_only = news_only
        self._include_content = include_content
        self._min_words = min_words
        self._include_images = include_images
        self._topics = topics
        self._exclude_topics = exclude_topics

    def blopus_search(
        self,
        query: str,
        count: Optional[int] = None,
        freshness: Optional[str] = None,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
        language: Optional[str] = None,
        news_only: Optional[bool] = None,
        include_content: Optional[bool] = None,
        min_words: Optional[int] = None,
        include_images: Optional[bool] = None,
        topics: Optional[List[str]] = None,
        exclude_topics: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Search the live web and return ranked results with snippets.

        ONE TOPIC PER SEARCH. If you need economy, sports and Iran, that is three searches,
        not one. Never join topics with commas, 'and' or '&'. Keep each query short and
        keyword-like, roughly 2-8 words.

        Snippets are for triage. Call blopus_fetch on the URLs worth reading, or set
        include_content=True to get the page text inline in a single call.

        Use freshness for anything time sensitive ('pd' past day, 'pw' past week, 'pm' past
        month, 'p3m', 'p1y', 'all'), otherwise a highly relevant but old page can outrank
        today's news.

        Args:
            query: A single-topic query, roughly 2-8 keyword-like words.
            count: How many results. Billed in blocks of 10, so this rounds up. Max 50.
            freshness: 'pd', 'pw', 'pm', 'p3m', 'p1y' or 'all'.
            include_domains: Only return results from these domains.
            exclude_domains: Never return results from these domains.
            language: Two or three letter code. Strict filter, and not every page is
                labelled, so leave unset unless a specific language was requested.
            news_only: Restrict to newsroom sources. Faster, not slower.
            include_content: Return cleaned page text inline.
            topics: Only return results from publications covering these topics, e.g.
                ["cybersecurity"]. A topic describes what a PUBLICATION covers, not what
                an individual article is about, so ["ai"] means "pages from AI-focused
                sites" - broader than "pages about AI". Matched exactly; unknown topics
                match nothing, so do not guess values.
            exclude_topics: Drop results from publications covering these topics.
            include_images: Add a hero image URL to each result. Set it only when the
                user actually asked to see a picture: it costs roughly 295 extra tokens
                per 10 results. Image support is in BETA and coverage is partial, so a
                missing image is normal, not an error.
            min_words: Only return pages with at least this many words. Set 120 when
                the user wants something to READ - analysis, background, a comparison,
                'explain', 'how does'. Roughly 10-17% of the index is tag listings and
                stubs that rank on keywords without answering anything. Leave unset for
                breaking news, where a two-line wire story is a legitimate answer.
        """
        kwargs = {
            "count": self._count if count is None else count,
            "freshness": self._freshness if freshness is None else freshness,
            "news_only": self._news_only if news_only is None else news_only,
            "include_content": (
                self._include_content if include_content is None else include_content
            ),
        }
        _mw = self._min_words if min_words is None else min_words
        if _mw:
            kwargs["min_words"] = _mw
        _im = self._include_images if include_images is None else include_images
        if _im:
            kwargs["include_images"] = True
        _tp = self._topics if topics is None else topics
        if _tp:
            kwargs["topics"] = list(_tp)
        _xtp = self._exclude_topics if exclude_topics is None else exclude_topics
        if _xtp:
            kwargs["exclude_topics"] = list(_xtp)
        # Only send what was actually asked for: the API forbids unknown/None extras.
        if include_domains:
            kwargs["include_domains"] = include_domains
        if exclude_domains:
            kwargs["exclude_domains"] = exclude_domains
        if language:
            kwargs["language"] = language

        resp = self._client.search(query, **kwargs)

        out: Dict[str, Any] = {
            "query": resp.query,
            "results": [
                {
                    "title": r.title,
                    "url": r.url,
                    "snippet": r.snippet,
                    "domain": r.domain,
                    "score": r.score,
                    "published_at": r.published_at,
                    "language": r.language,
                    # Always present: lets an agent spot a stub before fetching it.
                    "word_count": getattr(r, "word_count", None),
                    **({"content": r.content} if getattr(r, "content", None) else {}),
                    **({"image": r.image} if getattr(r, "image", None) else {}),
                }
                for r in resp.results
            ],
        }
        # Tell the agent when the answer was shortened for a reason that is not "no more
        # results exist", otherwise it will conclude the web has nothing more to offer.
        if getattr(resp, "quota_clamped", False):
            out["quota_clamped"] = True
            out["requested_count"] = getattr(resp, "requested_count", None)
        if getattr(resp, "freshness_relaxed", False):
            out["freshness_relaxed"] = True
        if getattr(resp, "note", None):
            out["note"] = resp.note
        return out

    def blopus_fetch(self, urls: Sequence[str]) -> Dict[str, Any]:
        """Retrieve the full cleaned text of one or more web pages by URL.

        Use this after a search to read the pages worth reading, rather than relying on
        snippets. Pass up to 50 URLs at once; a batch is far cheaper than one call per URL.

        Args:
            urls: The URLs to retrieve.
        """
        if isinstance(urls, str):
            urls = [urls]
        resp = self._client.fetch(list(urls))

        results = getattr(resp, "results", None)
        if results is None:
            results, failed = [resp], []
        else:
            failed = list(getattr(resp, "failed_results", []) or [])

        return {
            "results": [
                {
                    "url": r.url,
                    "title": r.title,
                    "content": r.content,
                    "domain": r.domain,
                    "published_at": r.published_at,
                    "language": r.language,
                }
                for r in results
                if getattr(r, "found", True)
            ],
            "failed_urls": [f.url for f in failed],
        }
