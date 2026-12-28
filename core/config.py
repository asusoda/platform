import json
import os

from dotenv import load_dotenv

from core.log import SentrySettings, get_logger

logger = get_logger(__name__)


def _rate(name: str, default: float) -> float:
    """A sample rate from the environment, from 0 to 1. A bad value gives the default."""
    try:
        value = float(os.environ.get(name, default))
    except ValueError:
        logger.warning("%s is not a number; using %s", name, default)
        return default
    return min(max(value, 0.0), 1.0)


# every setting comes from the environment and is read once, here. so when i wonder "where does this value come
# from", there is only one file to look at.
class Config:
    """Every setting of the application, read once from .env and the environment."""

    def __init__(self) -> None:
        load_dotenv()
        self._read_urls_and_keys()
        self._read_calendar()
        self._read_sentry()
        self._read_access()
        self._read_godfather()
        self._read_leetcode()

    def _read_urls_and_keys(self) -> None:
        # Discord OAuth app and client URLs
        self.CLIENT_ID = os.environ.get("CLIENT_ID", "test-client-id")
        self.CLIENT_SECRET = os.environ.get("CLIENT_SECRET", "test-client-secret")
        self.REDIRECT_URI = os.environ.get("REDIRECT_URI", "http://localhost:5000/callback")
        self.CLIENT_URL = os.environ.get("CLIENT_URL", "http://localhost:3000")
        # Officer dashboard (dashboard/). Login sends officers back here when they start from it
        self.DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "").rstrip("/")

        # Public URL of the MCP server's /mcp, for OAuth (modules/mcp/oauth.py). Empty gives
        # <ACCOUNTS_BASE_URL>/mcp. Set it when the MCP server has its own host
        self.MCP_PUBLIC_URL = os.environ.get("MCP_PUBLIC_URL", "").strip().rstrip("/")

        # Required: a postgresql:// URL. core/db/session.py refuses any other value
        self.DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

        self.BOT_TOKEN = os.environ.get("BOT_TOKEN")

        # Clerk, for member sign-in on the website
        self.CLERK_SECRET_KEY = os.environ.get("CLERK_SECRET_KEY", "test-clerk-secret")
        self.CLERK_AUTHORIZED_PARTIES = os.environ.get(
            "CLERK_AUTHORIZED_PARTIES", "http://localhost:3000,http://localhost:5173"
        )

    def _read_calendar(self) -> None:
        self.GOOGLE_SERVICE_ACCOUNT = _google_service_account()
        self.NOTION_API_KEY = os.environ.get("NOTION_API_KEY", "")
        self.TIMEZONE = os.environ.get("TIMEZONE", "America/Phoenix")

    def _read_sentry(self) -> None:
        self.SENTRY_DSN = os.environ.get("SENTRY_DSN")
        self.SENTRY = SentrySettings(
            dsn=self.SENTRY_DSN,
            environment=os.environ.get("SENTRY_ENVIRONMENT", "production"),
            release=os.environ.get("GIT_COMMIT_HASH") or None,
            traces_sample_rate=_rate("SENTRY_TRACES_SAMPLE_RATE", 0.1),
            profiles_sample_rate=_rate("SENTRY_PROFILES_SAMPLE_RATE", 0.0),
            logs_level=os.environ.get("SENTRY_LOGS_LEVEL", "WARNING"),
        )

    def _read_access(self) -> None:
        # Superadmin config: the Discord user ids in SYS_ADMIN, comma-separated
        self.SUPERADMIN_USER_ID = os.environ.get("SYS_ADMIN")

        # Path prefixes that answer 404 like an unknown route, comma-separated. Empty turns none off
        self.DISABLED_ROUTES = tuple(_split(os.environ.get("DISABLED_ROUTES")))

        # Access checks (modules/auth/access.py): false logs refusals, true enforces them
        # first only log who WOULD be refused, look at the log, then turn it on. flipping new access rules
        # straight to "refuse" is how you lock everyone out on a sunday.
        self.ACCESS_ENFORCE = os.environ.get("ACCESS_ENFORCE", "false").lower() == "true"

        # The largest request body in MB. Godfather file transfers are up to 100 MB. A bigger body gets 413.
        self.MAX_REQUEST_MB = int(os.environ.get("MAX_REQUEST_MB", "110"))

    def _read_godfather(self) -> None:
        # Godfather (modules/godfather): the CLI name members see in messages, and the default pod image.
        # The COMPUTE_ names are the names before the rename.
        self.GODFATHER_CLI_NAME = (
            os.environ.get("GODFATHER_CLI_NAME") or os.environ.get("COMPUTE_CLI_NAME") or "godfather"
        )
        self.GODFATHER_POD_IMAGE = (
            os.environ.get("GODFATHER_POD_IMAGE")
            or os.environ.get("COMPUTE_POD_IMAGE")
            or "ghcr.io/theaisocietyasu/godfather-base:latest"
        )
        # The lowest godfather-base version Platform creates pods from and connects to. Empty turns the check off.
        self.GODFATHER_MIN_IMAGE_VERSION = os.environ.get("GODFATHER_MIN_IMAGE_VERSION", "2.2.0").strip()

    def _read_leetcode(self) -> None:
        self.LEETCODE_CHANNEL_ID = os.environ.get("LEETCODE_CHANNEL_ID")
        self.LEETCODE_ROLE_PING = os.environ.get("LEETCODE_ROLE_PING")
        self.LEETCODE_DAILY_TIME = os.environ.get("LEETCODE_DAILY_TIME", "09:00")


def _google_service_account() -> dict | None:
    """The Google key in google-secret.json, or None, which turns the Google Calendar features off."""
    try:
        with open("google-secret.json") as file:
            account = json.load(file)
    except FileNotFoundError:
        logger.warning("google-secret.json not found. Google Calendar features will be disabled.")
        return None
    except Exception as error:
        logger.warning("Error loading Google credentials: %s. Google Calendar features will be disabled.", error)
        return None
    logger.info("Google service account credentials loaded successfully")
    return account


def _split(value: str | None) -> list[str]:
    """The parts of a comma-separated setting, without the empty ones."""
    return [part.strip() for part in (value or "").split(",") if part.strip()]


config = Config()


def superadmin_ids() -> frozenset[str]:
    """The Discord user ids in SYS_ADMIN. It takes one id or a comma-separated list."""
    return frozenset(_split(config.SUPERADMIN_USER_ID))
