# Operations

This page tells you how to deploy Platform, back up its database, roll it back, move a SQLite server to Postgres, run org apps on the server, and turn off routes. To run Platform on one RunPod pod, see [Getting started](./getting-started.md).

## Compose services

`docker-compose.yml` defines these services. Each one restarts unless stopped and keeps 3 log files of 10 MB.

| Service | Command | Profile |
| --- | --- | --- |
| `api` | `alembic upgrade head`, then gunicorn with 1 worker and 8 threads on `127.0.0.1:8000` | default |
| `bot` | `python3 bot_main.py`. Run exactly one, or each scheduled post goes out more than once | default |
| `dashboard` | The dashboard build (`Dockerfile.dashboard`) on port 5001, for admin.thesoda.io | default |
| `postgres` | Postgres 16 with pgvector, on `127.0.0.1:5432`. The data is in the named volume `postgres-data` | default |
| `worker` | `python3 worker_main.py`: runs the jobs. See [Jobs](./architecture.md#jobs) | default |
| `mcp` | `python3 mcp_main.py` on `127.0.0.1:8001`, reached at `<API URL>/mcp` | `mcp` |
| `site` | The landing and docs site (`Dockerfile.site`, Next.js) on `127.0.0.1:3010`, for platform.thesoda.io | `site` |
| `searxng` | SearXNG, the deployment default for web search, on `soda-network` only | `search` |
| `browser` | The shared browser, a Playwright server on `browser-network` only | `browser` |

The `api` and `mcp` ports bind only `127.0.0.1`, so a client reaches them only through the reverse proxy and its TLS. Nginx Proxy Manager forwards the API host to `127.0.0.1:8000` and its `/mcp` location to `127.0.0.1:8001`.

The API mounts `./data` (JWT keys, database dumps and the host agent's file), `./.env` and `./google-secret.json`. `docker-compose.yml` sets `DATABASE_URL` of `api`, `bot`, `worker` and `mcp` to `postgresql://platform:<POSTGRES_PASSWORD>@postgres:5432/platform`. The `DATABASE_URL` in `.env` is for the commands on the host, such as `alembic`, and names `127.0.0.1:5432`.

No service has `depends_on: postgres`. podman-compose 1.0.6 recreates the dependencies of each service that it recreates, so a deploy would restart the database. `make deploy` starts `postgres` before the other services instead.

Caution: make sure that `google-secret.json` is on the host, also if it is empty. If it is not there, the API container does not start.

The API uses one gunicorn worker because the one-time sign-in codes are in process memory. Increase `--workers` only after those codes move to the database.

## Container limits

Each container has a memory and a CPU cap, so one process cannot take the whole server. The values come from `.env`, with these defaults:

| Service | Memory | CPUs | Settings |
| --- | --- | --- | --- |
| `api` | 1536m | 1.5 | `API_MEM_LIMIT`, `API_CPUS` |
| `bot` | 768m | 1 | `BOT_MEM_LIMIT`, `BOT_CPUS` |
| `worker` | 1536m | 1 | `WORKER_MEM_LIMIT`, `WORKER_CPUS` |
| `mcp` | 768m | 1 | `MCP_MEM_LIMIT`, `MCP_CPUS` |
| `dashboard` | 256m | 0.5 | `DASHBOARD_MEM_LIMIT`, `DASHBOARD_CPUS` |
| `site` | 384m | 0.5 | `SITE_MEM_LIMIT`, `SITE_CPUS` |
| `postgres` | 1g | 1 | `POSTGRES_MEM_LIMIT`, `POSTGRES_CPUS` |
| `searxng` | 512m | 0.5 | `SEARXNG_MEM_LIMIT`, `SEARXNG_CPUS` |
| `browser` | 1g | 1 | `BROWSER_MEM_LIMIT`, `BROWSER_CPUS` |

A container that goes over its memory cap is stopped and starts again (`restart: always`). After a reboot, `podman-restart.service` starts only the containers with the `always` policy. A new value applies when the container is made again, for example at the next deploy. The Server page of the superadmin space shows the memory use and cap of the API container, and with the [host agent](#host-agent) of every container. These caps are for each service, not each org: [Limits](./limits.md) caps what each org uses.

## Host agent

The host agent lists each container and host process on the server for the Services page of the superadmin space (`/admin/services`). It runs on the host as root, because only root sees every container. It only reads: `podman ps`, `podman stats`, the proxy hosts of Nginx Proxy Manager (opened read-only), the listening ports, and the cgroups of host processes. Every 30 seconds it writes `data/host.json`, which the API reads as `/app/data/host.json`. It writes a new temporary file with a random name and renames it to `data/host.json`. Thus it never writes through a symlink that a container puts in `data/`. When `data/host.json` is a directory, it logs that and skips the write. On start it deletes `data/.host-*.json` files older than 10 minutes, which a killed run leaves. The API has no access to the podman socket.

1. Copy the unit: `cp deploy/host-agent/platform-host-agent.service /etc/systemd/system/`.
2. Add one `--port` to `ExecStart` for each host process that no proxy host forwards to.
3. Start it: `systemctl daemon-reload && systemctl enable --now platform-host-agent`.

A container started by `docker-compose.yml` is Platform's. A container with the label `platform.org=<prefix>` is that org's. The superadmin sets the owner of each other service on the Services page (`PUT /api/superadmin/server/services/<name>`). If the file is older than 2 minutes, the page shows "Agent stopped".

## This server runner

The runner lets orgs deploy apps to this server (provider `server` on the Hosting page). It runs on the host as root, because podman runs the server's containers as root. The API reaches it over the Unix socket `data/runner.sock`, which only uid 1000 (Platform's containers) can open. The socket is made with mode 0660 by its umask, and its group is set with `lchown`, so a symlink that a container puts at that path is never followed. The runner checks each request against `/etc/platform-runner.json` and refuses the rest, so the API cannot start a container that the policy does not allow.

| Policy key | Means |
| --- | --- |
| `socket`, `socket_gid` | The socket path and the group that may use it (1000, the containers' user) |
| `data_root` | The folder that holds each app's named volumes: `<data_root>/<org>/<app>/<name>` |
| `bind_ips` | The addresses a published port binds to. Keep them private: `127.0.0.1` and the podman gateway `10.88.0.1`, where Nginx Proxy Manager reaches it |
| `registries` | The image prefixes allowed, such as `ghcr.io/` |
| `memory_mb_total`, `memory_mb_max`, `cpus_max` | The memory of all app containers together, and the caps of one container |
| `port_range` | The host ports any org may publish |
| `orgs.<prefix>.host_paths`, `orgs.<prefix>.host_ports` | Host paths and host ports that only this org may use, for services it ran on the server before |
| `orgs.<prefix>.no_new_privileges_off` | Apps of the org that run without `no-new-privileges`: Postgres and Redis images drop to their own user with `gosu`, which that option stops on this server. Only list databases |
| `bridge_image` | The image of `platform-bridge`, a small container that the runner keeps on podman's default network so that the bridge address `10.88.0.1` stays in place |
| `orgs.<prefix>.public_ports` | Host ports of the org that bind every address, not only `bind_ips`, for a service that clients reach by the server's IP. Keep it short |
| `shared.host_paths`, `shared.host_ports` | Host paths and host ports that only shared apps may use |
| `host_control.containers`, `host_control.units` | The other containers and systemd units that the superadmin may start, stop, restart and read the logs of on the Services page. Container names may use `*`, such as `twenty_*`; units are exact names. App containers are controlled through their apps |
| `commands` | Named commands for the `server.run` tool: `{"health": {"argv": ["make", "health"], "cwd": "/var/www/soda-internal-api", "timeout": 120, "description": "..."}}`. A call sends only the name; the command line comes from the policy. Timeout at most 600 seconds; the last 20,000 characters of output come back |
| `shell` | The `server.shell` tool. Off by default. `{"enabled": true, "user": "platform-agent", "cwd": "/srv/agent", "timeout": 120}` runs any command line with bash as that user, never root (the runner refuses uid or gid 0). Make a user with no sudo, not in the podman or wheel groups, and with no read access to the Platform folder or `.env`. Timeout at most 600 seconds; a timeout kills the whole process group |

1. Copy `deploy/runner/platform-runner.example.json` to `/etc/platform-runner.json` and edit it. Make it `root:root`, mode 600.
2. Copy `deploy/runner/platform-runner.service` to `/etc/systemd/system/`.
3. Start it: `systemctl daemon-reload && systemctl enable --now platform-runner`.

The unit has `KillMode=process`, so a restart of the runner, for example after a policy change, does not stop the app containers.

Agents reach the runner through the `server.*` tools (`modules/superadmin/tools.py`): `server.status`, `server.services`, `server.logs` and `server.commands` with `server:read`; `server.control`, `server.run` and `server.shell` with `server:manage` and `confirm=true`. A tool runs only for a token that a superadmin made. `server.run` takes a command name from `commands`, never a command line. `server.shell` takes a command line, but only when the policy's `shell` is on, and runs it as the shell user. The audit log keeps each shell command line, and the runner's journal logs it with the token that sent it.

The Hosting page then lists This server as a provider. An app container is named `app-<org>--<app>` and has the labels `platform.managed=1`, `platform.org` and `platform.app`, so the [host agent](#host-agent) gives it to its org. The runner starts, stops, removes and reads the logs of a container only when its `platform.org` and `platform.app` labels match the org and app of the request. A host port that a container of another org publishes, running or stopped, is refused.

An org prefix or app name with two dashes in a row (`--`) cannot have apps on this server. Platform refuses such a prefix or app name for a new org or app.

### Container names of an earlier runner

An earlier runner named a container `app-<org>-<app>` and a network `platform-<org>` or `platform-<org>-<group>`. Two orgs could get the same name, such as org `acm` with app `w-site` and org `acm-w` with app `site`. The current runner moves each app at its next deploy:

1. It finds the app's container by the new name first, then by the old name. It uses a container only if its labels name the org and app of the request.
2. It removes the old container before it starts the new one, so the host ports and volumes are free.
3. It starts `app-<org>--<app>` on `app-<org>` or `app-<org>--<group>`. Platform keeps the new name as the app's pod id.
4. While other parts of the group are still on the old network, the new container joins that network too. When every part is on the new network, the runner removes the old network. It does not change an old network that has a container of another org or group.

If the new name is in use by a container of another org, the deploy fails with 409. Look at the container's labels with `podman inspect`, and remove the container that has no app. Shared apps keep the name `shared-<app>` and move to the network `shared-apps`.

To update the runner, deploy Platform first, then restart the runner: `systemctl restart platform-runner`. The app containers keep running.

The `shared` key of the policy has `host_paths` and `host_ports` too: the ones that shared apps (no org) may use, such as the vault's folder and port. No org may use them.

### Move a service that already runs on the server

1. Add the service's host paths and host port to the org in `/etc/platform-runner.json`, and restart the runner.
2. Register the app with `provider: server` and a manifest with the same image, env, `publish` and `volumes` as the old container.
3. Stop the old container (for a systemd unit, `systemctl disable --now <unit>`), then deploy the same tag at once. The domain does not change, because the new container takes the same host port. The service is down for a few seconds.
4. To go back, delete the app and start the old container or unit again.

Caution: a database needs two more steps, or it does not start or its data can be damaged.

- Add the app to the org's `no_new_privileges_off` in the policy. Postgres and Redis images drop to their own user with `gosu`, and `no-new-privileges` stops that, so the container hangs.
- Save the old container's settings (`podman inspect` to a root-only file), stop it, make a cold copy of its data folder, then remove it. Renaming it is not enough: its restart policy would start it again after a reboot, on the same data folder as the new container. This podman cannot change a container's restart policy.

## Firewall

`deploy/ansible/firewall.yml` sets up ufw on the SoDA server. The `firewall` job of `cd.yml` runs it after each deploy that passes. From the internet, the server then accepts only these connections:

| Port | From |
| --- | --- |
| The SSH port (`VPS_SSH_PORT`) and each `Port` in the sshd config | Every address |
| 80 and 443 | Cloudflare only (`deploy/ansible/group_vars/all/cloudflare.yml`) |

ufw drops all other incoming connections, also to 81 (the Nginx Proxy Manager admin page). Connections from the host do not change. Connections from containers do not change, with one exception: ufw drops a connection from a container to a host process that is not in a container. Nginx Proxy Manager runs on the host network, so it still reaches `127.0.0.1:8000`, `127.0.0.1:8001` and `10.88.0.1:5001`. Containers on a podman network still get DNS from aardvark-dns. A container also still reaches a published port on `10.88.0.1`, because podman sends that connection to the app container.

Podman sends traffic for a published host port to the container (DNAT) before ufw's input rules see it. ufw alone does not close 5001, which `docker-compose.yml` publishes on every address. The playbook writes `/etc/ufw/before.init`, which ufw runs when it starts and stops. It drops new connections to the ports in `firewall_published_ports_blocked` (default `5001/tcp`) that come in on a public interface. An org's `public_ports` in the runner policy stay open, because the playbook does not add them.

The playbook does these steps:

1. Compare the Cloudflare ranges with https://www.cloudflare.com/ips-v4 and https://www.cloudflare.com/ips-v6. If they are different, stop before a change.
2. Add the rules, with the comments `platform-ssh`, `platform-cloudflare` and `platform-podman-dns`. Remove the rules with these comments that are not in the lists. Do not remove other rules. The job output lists them.
3. If ufw is off, start a systemd timer (`platform-firewall-revert`) that runs `ufw --force disable` after 600 seconds. Then start ufw.
4. Open a new SSH connection, and get each URL in `firewall_health_urls` through Cloudflare. If this passes, stop the timer. If it fails, turn ufw off again. If the server cannot be reached, the timer turns ufw off.
5. From the GitHub runner, make sure that each port in `firewall_closed_ports` does not accept a connection. If one does, the job fails and ufw stays on.

Caution: a proxy host in Nginx Proxy Manager that Cloudflare does not proxy (a DNS-only record) stops working. Turn on the Cloudflare proxy for each such host before the first run.

When Cloudflare changes its ranges, the `firewall` job fails at step 1 and shows the changes. Do these steps:

1. Update `deploy/ansible/group_vars/all/cloudflare.yml`.
2. Update the real IP config of Nginx Proxy Manager (`set_real_ip_from`), or app logs and the per-IP limits of the MCP server get Cloudflare's addresses.
3. Push to `main`. The next deploy removes the old ranges and adds the new ones.

To open the Nginx Proxy Manager admin page, use an SSH tunnel: `ssh -L 8181:127.0.0.1:81 <user>@<server>`, then open http://localhost:8181.

To run the playbook from your machine, with no change first (`--check`):

```bash
cd deploy/ansible
VPS_HOST=<server> VPS_USERNAME=root VPS_SSH_PORT=22 uv run --only-group deploy ansible-playbook firewall.yml --check --diff
```

`inventory.yml` reads `VPS_HOST`, `VPS_USERNAME`, `VPS_SSH_PORT` and `VPS_SSH_PASSWORD` from the environment, and has the URLs and ports of the SoDA server. `group_vars/all/firewall.yml` has the defaults. The user must be root or have sudo with no password.

## Images and CI

| Workflow | Does |
| --- | --- |
| `check.yml` | On each push and PR: `make ci` and bandit; migrations and tests on Postgres 16; the dashboard and site builds; the images (`images.yml`); workflow lint. A push to `main` in `asusoda/platform` then runs `cd.yml` |
| `images.yml` | `check.yml` calls it. Builds the API, dashboard and site images. On `main` it pushes them to GHCR as `ghcr.io/<owner>/<repo>-api`, `-dashboard` and `-site`, tagged with the commit sha and `main`. The build cache is the `buildcache` tag of each image |
| `cd.yml` | Deploys the example SoDA server for the commit that passed Check. `check.yml` calls it only in `asusoda/platform`. Each run is a deployment to the `production` environment on the repository's Deployments page. After the deploy, its `firewall` job runs the [firewall playbook](#firewall) |

The Dockerfiles, the compose file and CI pull base images (Python, Node, pgvector) from `mirror.gcr.io`, Google's copy of Docker Hub. It has no pull limit for anonymous users, so CI does not stop with `429 Too Many Requests`. Platform's own images go to GHCR.

`Dockerfile.api` uses `uv sync --locked --no-dev`. If `uv.lock` does not agree with `pyproject.toml`, the build fails. Commit the two files together. The images hold no server settings. The `dashboard` container reads `VITE_API_URL` and `VITE_SITE_URL` from its env when it starts, so a change to them needs only a new container. See [Frontends](frontends.md).

## Deploy

`cd.yml` connects to the server over SSH and runs these commands in the repo folder:

```bash
DEPLOY_FROM="$(git rev-parse HEAD)"          # the commit that runs now
git fetch origin "$DEPLOY_SHA"               # the commit that passed Check
git checkout --detach --force "$DEPLOY_SHA"
make backup                                  # pg_dump the database to data/backups/, keep the last 14
make deploy DEPLOY_FROM="$DEPLOY_FROM" DEPLOY_SHA="$DEPLOY_SHA"
make health
```

`cd.yml` deploys the commit that passed Check. The server stays on that commit when `main` has moved ahead. `cd.yml` updates the checkout before `make backup`, so the server uses the `Makefile` of that commit. The server stores the commit in `.deploy/deployed-sha` after `make deploy` finishes. That directory is not mounted into the API container.

`cd.yml` reads that file only when the text is a 40-character sha. It does not read `data/deployed-sha`. When `make deploy` or `make health` fails, `cd.yml` writes the previous commit back and runs `make rollback`.

This diagram shows the deploy.

```mermaid
flowchart TD
  push["Push to main"] --> check["Check jobs pass"]
  check --> cd["cd.yml connects to the server over SSH"]
  cd --> checkout["git checkout the commit that passed Check"]
  checkout --> backup["make backup"]
  backup --> deploy["make deploy: pull changed images, alembic upgrade head, up -d"]
  deploy -->|fails| rollback["make rollback"]
  deploy -->|passes| health["make health"]
  health -->|fails| rollback
  health -->|passes| firewall["firewall job: deploy/ansible/firewall.yml"]
  firewall --> done["Deploy done"]
```

`make deploy` does these steps:

1. Check out `DEPLOY_SHA` when it is set. Get `origin/$(BRANCH)` when `DEPLOY_SHA` is empty. `BRANCH` defaults to `main`. Compare the new commit with the SHA in `.deploy/deployed-sha`. If the file is absent, the text is not a 40-character sha, or that commit is not in this checkout, use `DEPLOY_FROM`. If `DEPLOY_FROM` is empty, use the `HEAD` from before the fetch.
2. Select the changed images. A change in `dashboard/` or `Dockerfile.dashboard` selects `dashboard`. A change in `site/`, `docs/` or `Dockerfile.site` selects `site`. A change in a compose file or the `Makefile` selects all three. A change in `.github/`, `deploy/ansible/` or another `.md` file selects nothing. All other changes select `api`.
3. Tag the current images as `:previous`.
4. Pull each changed image from GHCR as `$(IMAGE_REPO)-<service>:<commit>` and tag it with the local `:latest` name, for example `soda-internal-api:latest`. `IMAGE_REPO` defaults to `ghcr.io/asusoda/platform`. If a pull fails, build that image on the server. With `IMAGE_SOURCE=build`, build all of them on the server. The old containers keep running during this step.
5. Start `postgres` with `up -d --no-deps` when it does not run, and wait up to 90 seconds for `pg_isready`. Run `make backup`. If the backup fails, the deploy stops and the old containers keep running.
6. Run `uv run alembic upgrade head` on the host. If it fails, the deploy stops and the old containers keep running.
7. If the `soda-web` container of the removed `web` service exists, remove it. Remove the `soda-web` images if they exist. If this deploy changed `api` or `dashboard`, recreate `api`, `bot`, `dashboard` and `worker` together with `up -d --force-recreate`, and `mcp` too when its container exists. podman-compose 1.0.6 recreates a container only when the compose config hash changes, and a pulled image does not change the hash. Docker Compose gets `--remove-orphans`, so a container of a removed service does not keep a port. podman-compose 1.0.6 does not get that flag, because its `--remove-orphans` removes every project container this command did not name, including `soda-site`. Then wait up to 60 seconds for each container to be healthy. When the app answers on its host port, the deploy runs `podman healthcheck run`, so the container does not wait for the next health check. Check that each container runs the new image. They are recreated together because `dashboard`, `bot`, `mcp` and `worker` require the `api` container. podman-compose 1.0.6 recreates a service's dependencies with it. It cannot replace `api` while other containers require it.
8. If this deploy changed `site`, and `soda-site:latest` or the `soda-site` container exists, recreate `site` alone with `up -d --no-deps --force-recreate`. If this deploy did not change `site` and `soda-site:latest` exists, start `soda-site` with `up -d --no-deps`. `site` does not require `api`, so the other containers keep running.
9. If an image did not change and its container exists, that container must run the `:latest` tag. Copy the current SHA to `.deploy/rollback-sha` when it differs from the new commit. Write the new commit to `.deploy/deployed-sha`. Each write replaces the file in one step.

Caution: set `VITE_API_URL` in `.env` before you deploy. If it is empty, the `dashboard` container stops and the deploy fails.

Caution: the deploy fails if `worker` is not healthy. It stops at once with an error when `WORKER_CONCURRENCY` or `WORKER_HEAVY_CONCURRENCY` is not a whole number of 1 or more.

### Image pulls

`cd.yml` runs after the `images` job in `check.yml` pushes the images of the commit. The server pulls them over HTTPS. If the GHCR packages are private, log in once on the server with a token that has only `read:packages`:

```bash
echo "$TOKEN" | podman login ghcr.io -u <GitHub user> --password-stdin
```

If the packages are public, the server needs no login. If a pull fails, `make deploy` builds that image on the server, and the deploy takes some minutes longer.

## Upgrade an existing deployment

Do the first deploy after a large upgrade by hand. For an upgrade from `asusoda/platform` at `579a6a84` or older, do these steps on the server:

Caution: these steps are for a SQLite server. Do them with the last commit that runs on SQLite, the commit before the switch to Postgres, in place of `origin/main`. Then do [Move a SQLite server to Postgres](#move-a-sqlite-server-to-postgres).

1. Pause CD, or do the deploy before the next push to `main`.
2. Run `make backup`. If the old `Makefile` has no `backup` target, copy `data/user.db` to `data/user.db.pre-upgrade`. Keep `data/jwt_*.pem`.
3. Run `uv run alembic current`. The result must be `a1b2c3d4e5f6`, the last SoDA migration.
4. Add `VITE_API_URL` to `.env`, for example `https://api.thesoda.io`.
5. If the database has no `alembic_version` table (`create_all` made it), run `uv run alembic stamp a1b2c3d4e5f6`. If you do not, `alembic upgrade head` stops with "table already exists".
6. Keep the current commit for a rollback: `OLD=$(git rev-parse HEAD)`.
7. Run `git fetch origin main`, then `git reset --hard origin/main`.
8. If `.deploy/deployed-sha` is present, delete it. `make deploy` deletes `data/deployed-sha` and does not read it. `make deploy` uses `.deploy/deployed-sha` and ignores `DEPLOY_FROM`.
9. Run `make deploy DEPLOY_FROM="$OLD"`. If `DEPLOY_FROM` is not set and the file is absent, `make deploy` finds no changed files and builds nothing.
10. Run `flask --app main config check` in the API container. It must show `migrations at head` and no `FAIL`.

LeetCode: the API now posts the daily question as a job and keeps the "posted today" record in the `leetcode_daily` table. If you deploy after `LEETCODE_DAILY_TIME` on a day that already had a post, the channel gets a second post. Deploy before that time to prevent it.

## Roll back

`make rollback` restores an image only when this deploy tagged it. If `.deploy/rollback-api` is present, it tags `soda-internal-api:previous` as `latest` and recreates `api`, `bot`, `dashboard` and `worker`, and `mcp` when its container exists. It does not touch `postgres`: the old image runs on the same database. If `.deploy/rollback-site` is present, it tags `soda-site:previous` as `latest` and recreates `soda-site`. If `.deploy/rollback-sha` is present, `make rollback` writes that SHA back to `.deploy/deployed-sha`. The next deploy then builds the changes from that commit. `make deploy` removes the rollback files at the start of the next deploy.

Caution: the rollback does not change the dashboard image or the database. If the failed deploy ran a migration, run `uv run alembic downgrade -1`, or restore the dump that `make backup` wrote. See [Back up the database](#back-up-the-database).

Caution: `make rollback` alone does not work across the upgrade from `a1b2c3d4e5f6`. Migration `b7d9f1a3c5e8` renames `users.asu_id` to `student_id`, and the old image has no `alembic/` folder. To go back:

1. Run `uv run alembic downgrade a1b2c3d4e5f6`, or copy the backup back to `data/user.db`.
2. Check out the old commit: `git checkout "$OLD"`.
3. Run `make build`, then `make up`.

## Back up the database

`make backup` runs `pg_dump -Fc` in `soda-postgres` and writes `data/backups/platform-<date>-<time>.dump` with mode 0600. It keeps the last 14 dumps. It is safe while the services run. `cd.yml` and `make deploy` run it before each migration.

To restore a dump, stop the writers, restore, then start them again:

```bash
podman stop soda-internal-api soda-bot soda-worker soda-mcp
podman exec -i soda-postgres pg_restore -U platform -d platform --clean --if-exists < data/backups/platform-<date>-<time>.dump
podman start soda-internal-api soda-bot soda-worker soda-mcp
```

The dumps are on the same disk as the database. Copy them to another computer as well.

## Move a SQLite server to Postgres

Platform runs only on Postgres 16 with pgvector. A server that ran on SQLite moves once, by hand. `deploy/copy_sqlite_to_postgres.py` copies `data/user.db` into an empty Postgres database at the same Alembic revision and then compares them. It stops before it writes anything when:

- the revisions differ (exit 2);
- a SQLite row points at a row that does not exist (exit 3). SQLite did not enforce foreign keys and Postgres does. The script lists each row and a `DELETE` for it;
- a target table has rows, or a SQLite column has no target column (exit 2).

The copy runs in one transaction. Verification compares the row count of each table and the points total of each org. It exits 1 on a difference. The script does not change `data/user.db`. `--verify-only` compares again without copying.

Do these steps on the server. Do them before CD deploys the switch to Postgres, or pause CD: the first deploy of the switch needs `POSTGRES_PASSWORD` and the copied data.

1. Make sure that the server runs the last commit that runs on SQLite and that `uv run alembic current` shows the head of that commit.
2. Run `make backup` with that commit. It copies `data/user.db` to `data/backups/`. Keep `data/jwt_*.pem`.
3. Add `POSTGRES_PASSWORD` (letters and digits only, because it goes into a URL) to `.env`. Set `DATABASE_URL=postgresql://platform:<POSTGRES_PASSWORD>@127.0.0.1:5432/platform` in `.env`.
4. Check out the commit to deploy. Start the database: `podman-compose -f docker-compose.yml up -d --no-deps postgres`. Wait until `podman exec soda-postgres pg_isready -U platform -d platform` succeeds.
5. Stop the writers: `podman stop soda-internal-api soda-bot soda-mcp`, and `soda-worker` if it exists.
6. Make the schema: `uv run alembic upgrade head`. It must stop at the same revision as `data/user.db`.
7. Copy the data: `uv run python deploy/copy_sqlite_to_postgres.py sqlite:///./data/user.db "$DATABASE_URL"`. It must print `Verified`. On exit 2 with tables or columns that "would be lost", check that no code uses them. Then name each one with `--leave <table>` or `--leave <table>.<column>`. They stay in `data/user.db` only. On exit 3, run the `DELETE` statements it prints on `data/user.db`, then go back to step 6 with an empty database: `podman exec soda-postgres psql -U platform -d platform -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public; CREATE EXTENSION vector'`.
8. Deploy: `make deploy DEPLOY_SHA=<commit>`. Then run `podman exec soda-internal-api flask --app main config check`. It must show the vector extension, the queue tables and the worker concurrency, and no `FAIL`. Run `make health`.
9. Keep `data/user.db` for one week. Remove a `data/postgres` folder that an older Postgres test left.

To go back to SQLite, check out the last commit that runs on SQLite and remove `DATABASE_URL` from `.env`. The writes made on Postgres are lost.

## Host the docs site

The `site` service serves `site/` with `next start`, because the site uses redirects and sends a page as Markdown when the client asks for it. It listens only on `127.0.0.1:3010`, so a reverse proxy must forward the domain to it.

1. Build and start it once: `docker compose --profile site up -d --no-deps site`. podman-compose 1.0.6 ignores profiles: use `podman-compose -f docker-compose.yml up -d --no-deps site`.
2. Point the domain at the server, and forward it in the reverse proxy to `http://127.0.0.1:3010`.

After this, `make deploy` pulls a new site image when `site/` or `docs/` changes. A deploy that does not change the site starts `soda-site` again when `soda-site:latest` exists. `make health` checks the site.

## Run web search

The `searxng` service is the deployment's SearXNG. Every org without its own SearXNG on the Integrations tab uses it, for the `web` live query and the `search` agent tool. It has no port on the host; the API reaches it on `soda-network`.

1. `make deploy` adds a random `SEARXNG_SECRET` to `.env` when it is missing. Without it, SearXNG refuses to start.
2. Add `SEARXNG_URL=http://searxng:8080` to `.env`.
3. Start it: `docker compose --profile search up -d searxng`, then recreate the API, worker and MCP containers so they read the new `.env`.

The settings are in `deploy/searxng/settings.yml`. They turn on the JSON format, which Platform reads, and turn off the rate limiter, since only Platform calls it.

## Run the shared browser

The `browser` service is a Playwright server with Chromium. Platform uses it for pages that need JavaScript and for the ASU sign-in. Every org shares it:

- Each page opens a new browser context, with its own cookies and storage, and closes it after the page. The ASU session of an org goes only into the context of that org's request.
- The browser never connects by itself. `core/browser.py` answers every request of a page from the API process, through `core/net.py`, so a page loads public addresses only, also when DNS answers change. WebSockets are closed, and Chromium starts with a proxy that goes nowhere.
- The browser is only on `browser-network`, which is internal and which `api`, `worker` and `mcp` join. It cannot reach the internet, Postgres or the other services.
- The Playwright server listens on a secret path, `BROWSER_SECRET`, so a page cannot start its own browser on it. `make deploy` adds the secret to `.env` when it is missing, and adds it to the path of a `BROWSER_URL` that has no path.
- `BROWSER_MAX_PAGES` (default 2) caps the browsers that one process opens at one time. `BROWSER_MAX_CLIENTS` (default 2) caps the browsers the server runs; more connections wait. The container is capped at 1 GB and one CPU.
- An org renders pages only within `knowledge.renders_per_day`, which is 0 by default. Raise it for an org on the Limits page of the superadmin space. Shared sub-module pages count against no org.

1. Add `BROWSER_URL=ws://browser:3000/<BROWSER_SECRET>` to `.env`, with the value of `BROWSER_SECRET` from `.env`. `flask --app main config check` fails on a URL with no secret path.
2. Build and start it: `docker compose --profile browser up -d --build browser`, then recreate the API, worker and MCP containers so they read the new `.env` and join `browser-network`.

`deploy/browser/Dockerfile` installs the Playwright server at build time, so the container starts without the npm registry. Its `PLAYWRIGHT_VERSION` must match the `playwright` package in `uv.lock`; change both together.

## Command-line tools

Run these in the API container (`make shell`) or on your machine with the same `.env`:

```bash
flask --app main config check                    # settings, database and migrations; exits non-zero on a fault
flask --app main org list
flask --app main org create --name "Robotics Club" --prefix robotics --guild-id <id> --officer-role-id <id> --on points,points.store
flask --app main org modules robotics --on calendar
flask --app main jobs list
flask --app main jobs run calendar.sync_all
flask --app main jobs run points.import_event_csv -a org_prefix=robotics -a event_name=X -a event_points=5 -a file_content=...
```

`jobs run` runs the job in the shell process, not through the queue. The audit log records it.

## Turn off routes

`DISABLED_ROUTES` is a comma-separated list of path prefixes. If a request path starts with one of them, the API returns the same 404 as an unknown route. The route stays in the code and in `tests/contract/routes.txt`. If `DISABLED_ROUTES` is empty or not set, all routes are on.

Caution: end a folder prefix with `/`. If you do not, `/api/bot` also turns off `/api/botstatus`.

1. Set `DISABLED_ROUTES` in the server's `.env`.
2. Restart the API: `docker compose restart api`. The API reads `.env` when it starts.
3. Make sure that a turned-off path returns 404: `curl -i https://<api host>/api/bot/`.

The example AIS server sets this prefix, because the routes are broken:

| Prefix | Fault |
| --- | --- |
| `/api/bot/` | The game routes read `current_app.auth_bot`, which gunicorn never sets. Some also call `db_connect` methods that do not exist |

```bash
DISABLED_ROUTES=/api/bot/
```

## Health, logs and errors

- `GET /health` returns `status`, `commit` and `started_at`. `commit` comes from the `GIT_COMMIT_HASH` build argument, so it shows the image, not the files on disk.
- `make logs` shows the last 50 lines. `make logs-follow` follows them.
- With `LOG_FORMAT=json` (set in compose), each line is a JSON object with `ts`, `level`, `logger`, `msg` and the request fields (`route`, `status`, `org`, `reason`). `LOG_FORMAT=text` gives colored lines.
- If `SENTRY_DSN` is set, the API, bot, job worker and MCP server send errors to Sentry, with a `service` tag (`api`, `bot`, `worker`, `mcp`) and the commit as the release. They also send log lines at `SENTRY_LOGS_LEVEL` (default `WARNING`) and above, and traces for `SENTRY_TRACES_SAMPLE_RATE` of requests (default `0.1`). `SENTRY_PROFILES_SAMPLE_RATE` (default `0`) turns on profiles. `SENTRY_ENVIRONMENT` (default `production`) names the environment.
- Platform keeps its own error log, with no outside service. Each process (`api`, `bot`, `worker`, `mcp`) records every log line at ERROR or above in the `error_groups` table, with the stack trace, the org and the route. Each group also keeps the context of its last event: the request method and path (no query string), the job name, the logger and line, the host, process, thread, release (`GIT_COMMIT_HASH`) and Python version. The dashboard sends browser errors and API calls that got no answer or a status of 500 or more. Repeats of one error add to one group.
- Officers see their org's errors on Activity, Errors, and resolve or delete them there, one at a time or as a selection. A resolved error opens again when it happens again. A deleted error that happens again starts a new group. The superadmin page shows the errors of every org and the errors with no org, such as a failed job.
- Discord alerts: an officer adds a destination with the Errors event on the Alerts page. See [Alerts](./alerts.md). `ERROR_WEBHOOK_URL` in `.env` gets every new error of every org and of the server. Each new or returning error posts one message: at most 30 an hour for each org (limit `alerts.messages`), and at most 30 an hour to `ERROR_WEBHOOK_URL`. Each org message is logged in `deliveries`.
- Sentry is optional. Set `SENTRY_DSN` only if you want Sentry in addition to the error log.

Caution: do not delete `data/jwt_private.pem` or `data/jwt_public.pem`. If you delete them, every officer must sign in again.
