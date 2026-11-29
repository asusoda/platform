from discord.ext import commands

from core.log import get_logger

logger = get_logger("modules.bot.discord_modules.bot")


class BotFork(commands.Bot):
    """The Discord bot."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs, guild_ids=[])

    async def on_ready(self):
        logger.info("bot logged in user=%s id=%s", self.user, self.user.id if self.user else None)
