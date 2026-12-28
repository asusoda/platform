"""Write the request mix of one load scenario as JSON, with a fresh officer token (valid 30 minutes).

    uv run python benchmarks/load/mix.py <scenario> <base url> --orgs 5 > mix.json

Run it from the API's working folder: the token is signed with ./data/jwt_private.pem, as the API checks it.
"""

import argparse
import json
import os

from modules.auth.tokens import token_manager

OFFICER = os.environ.get("BENCH_OFFICER_ID", "990000000000000001")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("scenario", choices=["public_leaderboard", "officer_users", "assign_points", "mixed_90_10"])
    p.add_argument("base")
    p.add_argument("--orgs", type=int, default=5)
    p.add_argument("--members", type=int, default=1000)
    a = p.parse_args()
    auth = {"Authorization": f"Bearer {token_manager.generate_token(username='bench', discord_id=OFFICER)}"}
    orgs = range(a.orgs)
    public = [{"method": "GET", "url": f"{a.base}/api/public/org{org_id}/leaderboard"} for org_id in orgs]
    users = [{"method": "GET", "url": f"{a.base}/api/points/org{org_id}/users", "headers": auth} for org_id in orgs]
    assign = [
        {
            "method": "POST",
            "url": f"{a.base}/api/points/org{org_id}/assign_points",
            "headers": auth,
            "json": {"user_identifier": f"m{j}@org{org_id}.test", "points": 1, "event": "bench"},
        }
        for org_id in orgs
        for j in range(0, a.members, max(1, a.members // 50))
    ]
    if a.scenario == "public_leaderboard":
        mix = public
    elif a.scenario == "officer_users":
        mix = users
    elif a.scenario == "assign_points":
        mix = assign
    else:  # 90% officer member-list reads, 10% point awards, across all orgs
        mix = [{**user, "weight": 90 / len(users)} for user in users] + [
            {**r, "weight": 10 / len(assign)} for r in assign
        ]
    print(json.dumps(mix))


if __name__ == "__main__":
    main()
