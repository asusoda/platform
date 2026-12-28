"""Write the request mix of one load scenario as JSON, with a fresh officer token (valid 30 minutes).

    uv run python benchmarks/load/mix.py <scenario> <base url> --orgs 5 > mix.json

Run it from the API's working folder: the token is signed with ./data/jwt_private.pem, as the API checks it.
"""

import argparse
import json
import os

from modules.auth.tokens import token_manager

OFFICER = os.environ.get("BENCH_OFFICER_ID", "990000000000000001")


MEMBERS_PER_ORG = 50  # members of each org that the point awards go to
READ_SHARE, WRITE_SHARE = 90, 10  # percent of the requests of mixed_90_10


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["public_leaderboard", "officer_users", "assign_points", "mixed_90_10"])
    parser.add_argument("base")
    parser.add_argument("--orgs", type=int, default=5)
    parser.add_argument("--members", type=int, default=1000)
    args = parser.parse_args()
    print(json.dumps(build_mix(args.scenario, args.base, args.orgs, args.members)))


def build_mix(scenario: str, base: str, orgs: int, members: int) -> list[dict]:
    if scenario == "public_leaderboard":
        return [{"method": "GET", "url": f"{base}/api/public/org{org}/leaderboard"} for org in range(orgs)]
    token = token_manager.generate_token(username="bench", discord_id=OFFICER)
    headers = {"Authorization": f"Bearer {token}"}
    if scenario == "officer_users":
        return member_list_reads(base, orgs, headers)
    if scenario == "assign_points":
        return point_awards(base, orgs, members, headers)
    # officer member-list reads and point awards, across all orgs
    reads = member_list_reads(base, orgs, headers)
    awards = point_awards(base, orgs, members, headers)
    return with_weight(reads, READ_SHARE) + with_weight(awards, WRITE_SHARE)


def member_list_reads(base: str, orgs: int, headers: dict) -> list[dict]:
    return [{"method": "GET", "url": f"{base}/api/points/org{org}/users", "headers": headers} for org in range(orgs)]


def point_awards(base: str, orgs: int, members: int, headers: dict) -> list[dict]:
    requests = []
    for org in range(orgs):
        for member in range(0, members, max(1, members // MEMBERS_PER_ORG)):
            requests.append(
                {
                    "method": "POST",
                    "url": f"{base}/api/points/org{org}/assign_points",
                    "headers": headers,
                    "json": {"user_identifier": f"m{member}@org{org}.test", "points": 1, "event": "bench"},
                }
            )
    return requests


def with_weight(requests: list[dict], share: float) -> list[dict]:
    """The requests with a weight each, so that together they are share percent of the load."""
    return [{**request, "weight": share / len(requests)} for request in requests]


if __name__ == "__main__":
    main()
