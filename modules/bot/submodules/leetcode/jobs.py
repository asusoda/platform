"""The LeetCode daily post and solve checks."""

from core.db import db_connect
from core.jobs import job


@job("leetcode.post_daily", cron="*/5 * * * *", audit=False, module="bot.leetcode")
def post_daily() -> None:
    """Post today's question once LEETCODE_DAILY_TIME has passed."""
    from modules.bot.submodules.leetcode import daily

    db = db_connect.SessionLocal()
    try:
        daily.post_daily(db)
    finally:
        db.close()


@job("leetcode.verify", cron="*/10 * * * *", audit=False, module="bot.leetcode")
def verify() -> None:
    """Record today's solves of linked members and announce them under the post."""
    from modules.bot.submodules.leetcode import daily

    db = db_connect.SessionLocal()
    try:
        daily.verify(db)
    finally:
        db.close()
