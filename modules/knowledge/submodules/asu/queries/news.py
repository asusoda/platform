"""ASU News stories: the newest on the front page, or a search by keyword."""

from __future__ import annotations

from modules.knowledge.content.params import text, url
from modules.knowledge.content.types import QueryParam, QuerySource
from modules.knowledge.submodules.asu.params import topic

# Words that ask for recent stories rather than name a topic.
# "latest asu news" has no topic in it. if we search the site for "latest", we get stories with the word latest in
# them. so no real word left -> just open the front page.
_NOT_A_TOPIC = {"latest", "recent", "new", "newest", "today", "news", "asu", "stories", "top"}


def to_url(params: dict[str, str]) -> str:
    """The news search results for a topic, or the front page without one."""
    keywords = text(params, "keywords")
    if not set(keywords.lower().split()) - _NOT_A_TOPIC:
        return "https://news.asu.edu/"
    return url("https://news.asu.edu/search", [("search", keywords)])


def news_topic(query: str) -> str:
    """The topic words of query, without words that only ask for recent stories."""
    return " ".join(word for word in topic(query).split() if word.lower() not in _NOT_A_TOPIC)


QUERY = QuerySource(
    key="news",
    description="The newest ASU News stories, or a search of ASU News by topic. Example: keywords robotics.",
    params=(QueryParam("keywords", "Topic to search for. Leave out for the newest stories.", example="robotics"),),
    to_url=to_url,
    category="news",
    query_param="keywords",
    narrow=news_topic,
)
