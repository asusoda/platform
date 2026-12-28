"""LeetCode's public GraphQL API. Every call raises RuntimeError when LeetCode refuses or answers something else."""

import secrets

import aiohttp

LEETCODE_GRAPHQL = "https://leetcode.com/graphql"
HEADERS = {
    "Content-Type": "application/json",
    "Referer": "https://leetcode.com",
}
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10)

QUESTION_FIELDS = """
          frontendQuestionId: questionFrontendId
          title
          titleSlug
          difficulty
          acRate
          paidOnly: isPaidOnly
          topicTags {
            name
            slug
          }
"""
DAILY_QUERY = (
    """
    query questionOfToday {
      activeDailyCodingChallengeQuestion {
        date
        link
        question {"""
    + QUESTION_FIELDS
    + """        }
      }
    }
    """
)
LIST_QUERY = (
    """
    query problemsetQuestionList($categorySlug: String, $limit: Int, $skip: Int, $filters: QuestionListFilterInput) {
      problemsetQuestionList: questionList(
        categorySlug: $categorySlug
        limit: $limit
        skip: $skip
        filters: $filters
      ) {
        total: totalNum
        questions: data {"""
    + QUESTION_FIELDS
    + """        }
      }
    }
    """
)
SUBMISSIONS_QUERY = """
    query recentAcSubmissions($username: String!, $limit: Int!) {
      recentAcSubmissionList(username: $username, limit: $limit) {
        id
        title
        titleSlug
        timestamp
      }
    }
    """


async def fetch_daily_question() -> dict:
    """Today's question."""
    data = await _run_query(DAILY_QUERY)
    try:
        return data["data"]["activeDailyCodingChallengeQuestion"]["question"]
    except (KeyError, TypeError) as error:
        raise RuntimeError(f"Unexpected LeetCode API response: {data}") from error


# theres no "give me a random one". so ask how many there are, roll a number, and ask for the one at that place.
async def fetch_random_question(difficulty: str | None = None) -> dict:
    """A random question, of one difficulty when it is given."""
    filters = {"difficulty": difficulty.upper()} if difficulty else {}
    total = (await _fetch_question_page(filters, skip=0))["total"]
    if total <= 0:
        raise RuntimeError("No LeetCode questions found for the selected filters.")
    page = await _fetch_question_page(filters, skip=secrets.randbelow(total))
    try:
        return page["questions"][0]
    except (KeyError, TypeError, IndexError) as error:
        raise RuntimeError(f"Unexpected LeetCode API response: {page}") from error


async def _fetch_question_page(filters: dict, skip: int) -> dict:
    """One question at the place skip in the filtered list, and the total number of questions in it."""
    variables = {"categorySlug": "all-code-essentials", "limit": 1, "skip": skip, "filters": filters}
    data = await _run_query(LIST_QUERY, variables)
    try:
        page = data["data"]["problemsetQuestionList"]
        page["total"]
    except (KeyError, TypeError) as error:
        raise RuntimeError(f"Unexpected LeetCode API response: {data}") from error
    return page


async def fetch_recent_ac_submissions(username: str, limit: int = 20) -> list[dict]:
    """A user's recent accepted submissions, each with titleSlug and timestamp. RuntimeError for an unknown username."""
    data = await _run_query(SUBMISSIONS_QUERY, {"username": username, "limit": limit})
    result = data.get("data", {}).get("recentAcSubmissionList")
    if result is None:
        raise RuntimeError(f"LeetCode username '{username}' not found.")
    return result


# graphql answers 200 also when the query failed, the problem is written inside the body. so check both.
async def _run_query(query: str, variables: dict | None = None) -> dict:
    body = {"query": query} if variables is None else {"query": query, "variables": variables}
    async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
        async with session.post(LEETCODE_GRAPHQL, json=body, headers=HEADERS) as response:
            if response.status != 200:
                raise RuntimeError(f"LeetCode API error: {response.status}")
            data = await response.json()
    if "errors" in data:
        raise RuntimeError(f"LeetCode GraphQL errors: {data['errors']}")
    return data
