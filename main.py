# this is the door of the api. everything that comes in over http passes here, and the order below is the order it
# happens:
#
# 1. build the flask app, cors, secret key, max body size
# 2. hooks that run around EVERY request (log it, audit it, drop stale cache)
# 3. load the modules, each one brings its own routes
# 4. tools and jobs get registered too
#
# so no feature lives here. if you look for "how do points work", its in modules/points.

import asyncio
import os
import secrets
import subprocess  # nosec B404 - subprocess needed for git commit hash retrieval
import threading
from datetime import UTC, datetime

import discord
from flask import Flask, abort, jsonify, request
from flask_cors import CORS

from core import cache
from core.config import config
from core.http.audit_hook import register_audit
from core.http.cached import register_cache_invalidation
from core.http.request_log import register_request_logging
from core.http.responses import register_error_responses
from core.integrations.discord import DiscordDirectory
from core.log import get_logger, init_sentry
from modules.auth.tokens import token_manager
from modules.bot.bot import BotFork
from modules.bot.factory import create_bot
from modules.cli import register_cli
from modules.dashboard import errors as error_alerts
from modules.manifest import load_jobs, load_tools
from modules.registry import register_modules

logger = get_logger(__name__)

init_sentry(config.SENTRY, "api")
error_alerts.setup("api")


class App(Flask):
    """The Flask app with the Discord clients that routes read from current_app."""

    discord_directory: DiscordDirectory
    # Set only while the bot runs in this process (RUN_BOT_IN_API)
    auth_bot: BotFork


app = App("SoDA internal API", static_folder=None)
# cors = the browser asking us "is this site allowed to call you?". only a list, never "*", because we also send
# cookies (supports_credentials) and browsers refuse the two together anyway.
CORS(
    app,
    resources={
        r"/*": {
            "origins": [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "https://thesoda.io",
                "https://admin.thesoda.io",
                # Extra origins for other deployments, comma-separated
                *[origin.strip() for origin in os.environ.get("CORS_EXTRA_ORIGINS", "").split(",") if origin.strip()],
                *([os.environ["DASHBOARD_URL"].rstrip("/")] if os.environ.get("DASHBOARD_URL") else []),
            ],
            "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization", "X-Organization-ID", "X-Organization-Prefix"],
            "supports_credentials": True,
        }
    },
)

# Signs session cookies. Without FLASK_SECRET_KEY or SECRET_KEY, a random key is used and sessions end at restart.
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.environ.get("SECRET_KEY")
if not app.secret_key:
    logger.warning("FLASK_SECRET_KEY is not set; using a random session key until restart")
    app.secret_key = secrets.token_hex(32)

# A bigger body gets 413 before Flask reads it
app.config["MAX_CONTENT_LENGTH"] = config.MAX_REQUEST_MB * 1_000_000

# Officer, member and guild lookups go to Discord's REST API, so the API does not need the bot
app.discord_directory = DiscordDirectory(config.BOT_TOKEN)


def get_git_commit_hash():
    """The commit hash: GIT_COMMIT_HASH from the Docker build, else git rev-parse HEAD."""
    commit_hash = os.environ.get("GIT_COMMIT_HASH")
    if commit_hash:
        return commit_hash

    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],  # nosec B603, B607 - hardcoded git command with no user input
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        return result.stdout.strip()
    except Exception:
        return "unknown"


COMMIT_HASH = get_git_commit_hash()

STARTUP_TIME = datetime.now(UTC)


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "healthy",
            "service": "soda-internal-api",
            "commit": COMMIT_HASH,
            "started_at": STARTUP_TIME.isoformat(),
        }
    ), 200


# flask runs after_request hooks backwards, last registered runs first. keep that in mind if you ever need one of
# these to see what another one did.
register_request_logging(app, token_manager)

register_error_responses(app)

register_audit(app, token_manager)

register_cache_invalidation(app)


@app.before_request
def start_cache_listener():
    """Start the thread that drops cached reads when another process writes."""
    cache.start_listener()


# 404 and not 403. 403 says "its here but not for you", 404 says nothing.
@app.before_request
def refuse_disabled_routes():
    """A path that starts with a DISABLED_ROUTES prefix gets the 404 of an unknown route."""
    if config.DISABLED_ROUTES and request.path.startswith(config.DISABLED_ROUTES):
        abort(404)


register_modules(app)
load_tools()

# The API only queues jobs; the worker process (worker_main.py) runs them.
load_jobs()

# `flask --app main org|jobs|config ...`
register_cli(app)


def run_auth_bot_in_thread():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    auth_bot_instance = create_bot(loop)
    app.auth_bot = auth_bot_instance
    try:
        logger.info("Starting auth bot thread...")
        auth_bot_token = config.BOT_TOKEN
        if not auth_bot_token:
            logger.error("BOT_TOKEN not found. Auth bot will not start.")
            return
        loop.run_until_complete(auth_bot_instance.start(auth_bot_token))
    except discord.errors.LoginFailure:
        logger.error("Login failed for auth bot. Check BOT_TOKEN.")
    except Exception as error:
        logger.error("Error in auth bot thread: %s", error, exc_info=True)
    finally:
        if loop.is_running() and not auth_bot_instance.is_closed():
            logger.info("Closing auth bot...")
            loop.run_until_complete(auth_bot_instance.close())
        loop.close()
        logger.info("Auth bot thread finished and loop closed.")


def initialize_app():
    is_prod = os.environ.get("IS_PROD", "").lower() == "true"
    use_reloader = not is_prod

    # With the reloader, Werkzeug runs this file in a parent and a child process. Only the child
    # (WERKZEUG_RUN_MAIN) starts the bot, so each scheduled post goes out once.
    # In production RUN_BOT_IN_API is false and bot_main.py runs the bot.
    # on my laptop its nice that one command starts the api and the bot together. in production they are two
    # processes, because with more than one api worker we would get more than one bot, and every scheduled post
    # would go out twice.
    run_bot = os.environ.get("RUN_BOT_IN_API", "true").lower() == "true"
    if not run_bot:
        logger.info("RUN_BOT_IN_API is false; the bot runs in its own process")
    elif not use_reloader or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        auth_thread = threading.Thread(target=run_auth_bot_in_thread, name="AuthBotThread")
        auth_thread.daemon = True
        auth_thread.start()
        logger.info("Auth bot thread initiated")
    else:
        logger.info("Reloader parent process; auth bot will start in the reloaded child process")

    # 0.0.0.0 so the port is reachable from outside the container
    app.run(host="0.0.0.0", port=8000, debug=not is_prod, use_reloader=use_reloader)  # nosec B104


if __name__ == "__main__":
    initialize_app()
