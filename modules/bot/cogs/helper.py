import discord
from discord.ext import commands

from core.log import get_logger
from modules.bot.bot import BotFork

logger = get_logger("bot.helpercog")


class HelperCog(commands.Cog):
    """Game sign-up reactions and the /clear command.

    message_listen_for holds the {message_id, emoji} pairs to listen for. GameCog adds the game sign-up
    posts, and adds them again from active_game after a restart.
    """

    def __init__(self, bot: BotFork):
        self.bot = bot
        self.message_listen_for = []
        logger.info("HelperCog initialized")

    def add_listener(self, message: discord.Message, emoji: str):
        """Listen for this emoji on the message: a reaction adds the member to the game of the message's server."""
        entry = {"message_id": message.id, "emoji": emoji}
        if entry not in self.message_listen_for:
            self.message_listen_for.append(entry)
        logger.debug(f"Added message {message.id} to reaction listener with emoji {emoji}")

    def remove_listener(self, message: discord.Message, emoji: str) -> bool:
        """Stop listening for this emoji on the message. False when it was not listened for."""
        entry = {"message_id": message.id, "emoji": emoji}
        if entry not in self.message_listen_for:
            return False
        self.message_listen_for.remove(entry)
        logger.debug(f"Removed message {message.id} from reaction listener with emoji {emoji}")
        return True

    def _listened(self, payload: discord.RawReactionActionEvent) -> bool:
        """Whether the reaction is a listened emoji on a listened message, from someone other than the bot."""
        if payload.guild_id is None or (self.bot.user is not None and payload.user_id == self.bot.user.id):
            return False
        entry = {"message_id": payload.message_id, "emoji": str(payload.emoji)}
        return entry in self.message_listen_for

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        """Add the member who reacted to the game of the server. Raw events also come for messages not in the cache."""
        if not self._listened(payload) or payload.member is None:
            return
        logger.info(f"Sign-up reaction by {payload.user_id} on message {payload.message_id} guild={payload.guild_id}")
        self.bot.execute("GameCog", "add_member", payload.guild_id, payload.member)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        """Remove the member who took back the reaction from the game of the server."""
        if not self._listened(payload) or payload.guild_id is None:
            return
        guild = self.bot.get_guild(payload.guild_id)
        member = guild.get_member(payload.user_id) if guild is not None else None
        if member is None:
            logger.info(f"Sign-up reaction removed by {payload.user_id}, who is not in guild {payload.guild_id}")
            return
        logger.info(f"Sign-up reaction removed by {payload.user_id} on message {payload.message_id}")
        self.bot.execute("GameCog", "remove_member", payload.guild_id, member)

    @discord.slash_command(
        name="clear",
        description="Clears the game environment from the Discord server.",
        guild_ids=[1011586463219060807],
    )
    @discord.default_permissions(manage_guild=True, manage_channels=True, manage_roles=True)
    async def clear(self, interaction, dummy: str | None = None):
        """
        Clears the game environment from the Discord server where the command runs.
        """
        guild = interaction.guild
        permissions = interaction.user.guild_permissions if guild is not None else None
        if permissions is None or not (
            permissions.manage_guild and permissions.manage_channels and permissions.manage_roles
        ):
            await interaction.response.send_message(
                "You need the Manage Server, Manage Channels and Manage Roles permissions.", ephemeral=True
            )
            return
        await interaction.response.defer()
        for category in guild.categories:
            if category.name == "Jeopardy":
                for channel in category.channels:
                    await channel.delete()
                await category.delete()

        for role in guild.roles:
            if role.name.startswith("Team"):
                await role.delete()

        logger.info(f"Game environment cleared by {interaction.user.name}")
        await interaction.followup.send("Cleared the game environment.")
