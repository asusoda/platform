# Feeds

Feeds post new listings to Discord: internships and new grad roles from GitHub job lists, and hackathons. Each feed reads one source on a schedule and posts to one [Alerts](../alerts.md) destination. Off by default.

```mermaid
flowchart LR
  jobs["feeds.jobs: presets"] --> feeds
  hack["feeds.hackathons: presets"] --> feeds
  feeds["feeds: github_jobs and hackathons feeds, feeds.run_due"] --> dest["Alert destination"] --> discord["Discord channel"]
```

## Kinds of feed

Each kind belongs to a sub-module of Feeds with its own switch: `github_jobs` to `feeds.jobs` and `hackathons` to `feeds.hackathons`. If the module or the kind's sub-module is off for the org, the feeds of that kind do not show and do not run.

| Kind | Code | Source | Item key |
| --- | --- | --- | --- |
| `github_jobs` | `github_jobs.py` | The job table in a GitHub repo's README (Company, Role, Location, Application/Link, Date Posted), as in the internship and new grad lists | A hash of company, role, first location, and link with no tracking parameters |
| `hackathons` | `hackathons.py` | Hack Club, Euro-Hackathons and Hackalist | The event name, in lowercase |

Two [shared](./knowledge.md#shared-sub-modules) sub-modules give ready feeds: `internships` and `new-grad` ([feeds.jobs](../../modules/feeds/submodules/jobs/README.md)), `hackathons` ([feeds.hackathons](../../modules/feeds/submodules/hackathons/README.md)). **Add** on Explore opens a filled form. Each feed counts against `feeds.feeds` (default 20, [Limits](../limits.md)).

Before 2026-10, the two kinds were the modules `job_webhook` and `hackathon_webhook`. Migration `a3c5e7f9b1d3` turned `feeds` on for each org that had either one on. Before 2026-11, the presets came from the `careers` shared content. Migration `c5e7a9b1d3f4` turned `feeds.jobs` and `feeds.hackathons` on for each org that subscribed to `careers` or had a feed of that kind.

```mermaid
flowchart LR
  R["run"] --> F{"first run?"}
  F -->|yes| M["mark all seen, post none"]
  F -->|no| P["post up to 25 new items<br/>via Alerts, 0.5 s apart"]
```

- An item is recorded before posting, so parallel runs never double post.
- A failed post stays new and retries next run.

## Dashboard

The Job alerts page (`job-alerts`) shows the `github_jobs` feeds. The Hackathons page (`hackathons`) shows the `hackathons` feeds. Both are pages of the Feeds module. The old path `alerts` opens the Job alerts page. On each page:

- **New feed** > **Start from** fills the form from a preset of that kind, from the sub-module when it is on.
- `?new=<sub-module>/<feed>`, such as `?new=jobs/internships`, opens the new feed form with that feed.
- Each feed has pause, run now, delete, and its history.

## Routes

All routes are under `/api/feeds/<org>`, for officers of the org. When the Feeds module is off, a route for a feed returns 404.

| Route | Does |
| --- | --- |
| `GET /feeds` | Each feed with its schedule, last run, last error and number of posts |
| `GET /feeds/<key>` | One feed |
| `PUT /feeds/<key>` | Creates (201) or updates (200) a feed. Body below. 409 when a new feed takes the org over its `feeds.feeds` limit |
| `DELETE /feeds/<key>` | Deletes the feed, its posted items and its older webhook secret, if any |
| `GET /feeds/<key>/history` | The last 50 runs (time, duration, items found, new and posted, error) and the last 50 items the feed posted or recorded |
| `POST /feeds/<key>/run` | Starts a run now and returns 202. With `{"post_existing": true}`, a first run posts the current items. 409 while a run of the feed is queued |
| `GET /presets` | The feeds that the feeds sub-modules the org has on offer, when Feeds is on, with `module`, `submodule` (`jobs` or `hackathons`), `submodule_key`, the `kind` and `config` to send to `PUT /feeds/<key>`, and `added` when the org has a feed with that key |

```json
{
  "kind": "github_jobs",
  "destination_id": 5,
  "every_hours": 3,
  "enabled": true,
  "config": {"repo": "vanshb03/Summer2026-Internships", "label": "Internship"}
}
```

- The key has lowercase letters, digits and dashes, 40 characters or fewer.
- A new feed needs `destination_id`: the id of a Discord destination on the Alerts page. A feed made before migration `c6e8a0b2d4f6` can keep `webhook_url`, kept as the org secret `alert_webhook_<key>`; a `destination_id` replaces and deletes that secret. `webhook_set` says whether the feed has a URL to post to.
- A destination that a feed posts to cannot be deleted. A destination that is off gets no posts, and the run fails with the reason.
- You cannot change `kind` after you create the feed.
- `every_hours` is 1 to 168, default 3.

`github_jobs` config:

| Field | Default | Does |
| --- | --- | --- |
| `repo` | required | `owner/name` on GitHub |
| `branch` | `main` | The branch to read |
| `path` | `README.md` | The Markdown file with the table |
| `label` | `Job` | The word in the post title, such as Internship |
| `skip_closed` | `true` | Leaves out roles marked closed |
| `max_age_days` | `2` | Leaves out rows with an older Date Posted. 0 turns off this check |

`hackathons` config:

| Field | Default | Does |
| --- | --- | --- |
| `sources` | all three | One or more of `hackclub`, `euro_hackathons`, `hackalist` |
| `min_days_ahead` | `0` | Leaves out events that start sooner |
| `max_days_ahead` | `90` | Leaves out events that start later |

A hackathon feed fails only if all its sources fail. MLH and Devpost refuse automated requests, so they are not sources.

## Tools

`feeds.list`, `feeds.presets`, `feeds.history`, `feeds.save`, `feeds.run` and `feeds.delete` (confirm) need the scope `feeds:manage`. They need the Feeds module on.

## Schedule

`feeds.run_due` runs every 15 minutes and starts each enabled feed whose `every_hours` has passed. Failures keep `last_error`. `feed_runs` keeps the last 50 runs per feed.

## Move from a webhook script

1. If the module is off for the org, turn it on: `flask --app main org modules <prefix> --on feeds`.
2. Make a Discord webhook for each channel, or use the webhooks you have.
3. `PUT` one feed for each source. The first run records the current listings, so nothing is posted two times.
4. Stop the schedule of the old script.
