"""GameSession: the Jeopardy game of one org in its Discord server, with its channels, roles and messages.

Each change writes the org's active_game row. GameSession.restore builds the session again from that row.
"""

# the bot can restart any time, also in the middle of a game. so everything that matters goes to the db after every
# step, and after a restart we build the same game again: channels, teams, scores, even the buttons.

import random
from dataclasses import dataclass, field
from typing import Any

import discord
from sqlalchemy.exc import SQLAlchemyError

from core.db import db_connect
from core.log import get_logger
from modules.bot.submodules.games import service
from modules.bot.submodules.games.jeopardy.game import JeopardyGame
from modules.bot.submodules.games.ui import QuestionPost

logger = get_logger(__name__)

SIGNUP_EMOJI = "✅"


def server_name(guild: discord.Guild) -> str:
    """The name of the organization on this Discord server, or the server's own name."""
    from modules.organizations.service import name_for_guild

    try:
        with db_connect.SessionLocal() as db:
            return name_for_guild(db, guild.id) or guild.name
    except SQLAlchemyError:
        return guild.name


def _id(item: Any) -> str | None:
    return str(item.id) if item is not None else None


def _ids(items: list) -> list[str | None]:
    return [_id(item) for item in items]


@dataclass
class GameSession:
    """The game of one org. org_id and guild say whose game it is; the rest is the game and its Discord objects."""

    org_id: int
    guild: discord.Guild
    game: JeopardyGame
    date: str | None = None
    time: str | None = None
    category: discord.CategoryChannel | None = None
    stage: discord.StageChannel | None = None
    roles: list[discord.Role] = field(default_factory=list)
    voice_channels: list[discord.VoiceChannel] = field(default_factory=list)
    announcement_channel: discord.TextChannel | None = None
    scoreboard_channel: discord.TextChannel | None = None
    signup: discord.Message | None = None
    scoreboard: discord.Message | None = None
    gameboard: discord.Message | None = None
    # Question uuid -> {"message": the question post, "roles_answered": the team roles that buzzed in}
    question_post: dict[str, dict] = field(default_factory=dict)

    def is_setup(self) -> bool:
        return self.game.is_announced

    # a discord object cant go into a db, but its id can. later we ask discord for the object with that id.
    def helper_data(self) -> dict:
        """The Discord ids of the session, as stored in active_game.helper_data."""
        return {
            "date": self.date,
            "time": self.time,
            "category": _id(self.category),
            "stage": _id(self.stage),
            "roles": _ids(self.roles),
            "voice_channels": _ids(self.voice_channels),
            "announcement_channel": _id(self.announcement_channel),
            "scoreboard_channel": _id(self.scoreboard_channel),
            "signup_message": _id(self.signup),
            "scoreboard_message": _id(self.scoreboard),
            "gameboard_message": _id(self.gameboard),
            "question_posts": {
                uuid: {"message": _id(post["message"]), "roles_answered": _ids(post["roles_answered"])}
                for uuid, post in self.question_post.items()
            },
            "players": _ids(self.game.players),
            "teams": {team.name: _ids(team.members) for team in self.game.teams},
        }

    def save(self) -> None:
        """Write the active_game row of the org."""
        with db_connect.SessionLocal() as db:
            service.save_state(db, self.org_id, self.guild.id, self.game.to_json(), self.helper_data())
        logger.debug("game state saved org_id=%s guild_id=%s game=%s", self.org_id, self.guild.id, self.game.name)

    def forget(self) -> None:
        """Delete the active_game row of the org."""
        with db_connect.SessionLocal() as db:
            service.clear_state(db, self.org_id)

    # theres a save() after each thing we create, on purpose. if discord fails in the middle, we still know what we
    # already made, and clear() can take it away again.
    async def setup(self) -> discord.Message:
        """Make the category, stage, team roles and voice channels and the announcement. Returns the sign-up post."""
        guild = self.guild
        self.category = await guild.create_category("Jeopardy")
        self.save()
        await self.category.edit(position=0)
        self.stage = await guild.create_stage_channel(name="Game Stage", topic=self.game.name, category=self.category)
        self.save()
        for team in self.game.teams:
            role = await guild.create_role(name=team.get_name())
            self.roles.append(role)
            overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
                guild.default_role: discord.PermissionOverwrite(view_channel=True, connect=False, speak=False),
                role: discord.PermissionOverwrite(view_channel=True, connect=True, speak=True),
            }
            channel = await guild.create_voice_channel(team.get_name(), overwrites=overwrites, category=self.category)
            self.voice_channels.append(channel)
            self.save()

        self.announcement_channel = await guild.create_text_channel("announcements", category=self.category)
        self.game.is_announced = True
        embed = discord.Embed(
            title="🌟 JEOPARDY GAME NIGHT ANNOUNCEMENT 🌟",
            description="Get ready for an exciting evening of trivia and fun!",
            color=discord.Color.random(),
        )
        embed.add_field(name="Date", value=self.date or "TBD", inline=False)
        embed.add_field(name="Time", value=self.time or "TBD", inline=False)
        embed.add_field(name="Location", value=f"The {server_name(guild)} Discord Server", inline=False)
        embed.add_field(name="How to Enroll?", value=f"React with {SIGNUP_EMOJI}.", inline=False)
        embed.set_footer(text=f"React with {SIGNUP_EMOJI} to enroll!")
        self.signup = await self.announcement_channel.send(embed=embed)
        self.save()
        await self.signup.add_reaction(SIGNUP_EMOJI)
        return self.signup

    async def clear(self) -> None:
        """Delete the game's roles and channels from the Discord server. A deleted object is skipped."""
        channels = [*self.voice_channels, self.announcement_channel, self.scoreboard_channel, self.stage, self.category]
        for item in [*self.roles, *channels]:
            if item is None:
                continue
            try:
                await item.delete()
            except discord.NotFound:
                logger.info("game object already deleted org_id=%s id=%s", self.org_id, item.id)

    def add_member(self, member: discord.Member | discord.User) -> None:
        self.game.add_member(member)
        self.save()

    def remove_member(self, member: discord.Member | discord.User) -> bool:
        removed = self.game.remove_member(member)
        if removed:
            self.save()
        return removed

    async def start(self) -> bool:
        """Start the game. False when setup did not run or the game runs."""
        if not self.game.is_announced or self.game.is_started:
            return False
        self.game.start()
        self.scoreboard_channel = await self.guild.create_text_channel("scoreboard", category=self.category)
        self.game.attach_roles(self.roles)
        self.balance_teams()
        self.save()
        await self.assign_roles()
        await self.update_scoreboard()
        await self.update_gameboard()
        return True

    # shuffle, then deal like cards: 1, 2, 3, 1, 2, 3... so the teams are random and the sizes are at most one
    # apart.
    def balance_teams(self) -> None:
        """Put each player in one team. Team sizes differ by one at most."""
        members = list(self.game.get_members())
        random.shuffle(members)
        team_count = len(self.game.teams)
        if team_count == 0:
            raise ValueError("No teams are set up in the game.")
        for team in self.game.teams:
            team.members.clear()
        for index, member in enumerate(members):
            self.game.teams[index % team_count].members.append(member)

    async def assign_roles(self) -> None:
        for team in self.game.teams:
            if team.role is None:
                continue
            for member in team.members:
                # Only a server member can get a role
                if isinstance(member, discord.Member):
                    await member.add_roles(team.role)

    def _question_embed(self, uuid: str, description: str, answer: bool = False) -> discord.Embed | None:
        question = self.game.get_question_by_uuid(uuid)
        if question is None:
            return None
        title = "🌟ANSWER🌟" if answer else "🌟QUESTION🌟"
        embed = discord.Embed(title=title, description=description, color=discord.Color.random())
        embed.add_field(name="Category", value=question.category, inline=True)
        embed.add_field(name="Value", value=question.value, inline=True)
        embed.add_field(name="Question", value=question.question, inline=False)
        if answer:
            embed.add_field(name="Answer", value=question.answer, inline=False)
        return embed

    def _view(self, uuid: str) -> QuestionPost | None:
        question = self.game.get_question_by_uuid(uuid)
        if question is None or self.stage is None:
            return None
        post = self.question_post.get(uuid)
        avoid = post["roles_answered"] if post else []
        return QuestionPost(question=question, voice=self.stage, session=self, question_uuid=uuid, avoid=avoid)

    async def show_question(self, uuid: str) -> bool:
        """Post the question, or post it again when it was posted. False when there is no such question."""
        if self.announcement_channel is None:
            return False
        post = self.question_post.get(uuid)
        embed = self._question_embed(uuid, "Here is the question again! \n" if post else "Here is the question! \n")
        view = self._view(uuid)
        if embed is None or view is None:
            return False
        if post is not None and post["message"] is not None:
            await post["message"].edit(embed=embed, view=view)
            return True
        message = await self.announcement_channel.send(embed=embed, view=view)
        self.question_post[uuid] = {"message": message, "roles_answered": post["roles_answered"] if post else []}
        self.save()
        await self.update_gameboard()
        return True

    async def show_answer(self, uuid: str) -> bool:
        """Mark the question answered and post its answer. False when there is no such question."""
        if self.announcement_channel is None:
            return False
        answered, _question = self.game.answer_question(uuid)
        embed = self._question_embed(uuid, "Here is the answer! \n", answer=True)
        if not answered or embed is None:
            return False
        self.save()
        await self.announcement_channel.send(embed=embed)
        return True

    async def award_points(self, team_name: str, points: int) -> bool:
        """False when no team has that name."""
        if not self.game.award_points(team_name, points):
            return False
        self.save()
        await self.update_scoreboard()
        return True

    async def update_scoreboard(self) -> None:
        if self.scoreboard_channel is None or not self.game.is_started:
            return
        embed = discord.Embed(
            title="🌟SCOREBOARD🌟", description="Here is the scoreboard! \n", color=discord.Color.blurple()
        )
        for team in self.game.teams:
            embed.add_field(name=team.name, value=str(team.score), inline=True)
        if self.scoreboard is None:
            self.scoreboard = await self.scoreboard_channel.send(embed=embed)
            self.save()
        else:
            await self.scoreboard.edit(embed=embed)

    async def update_gameboard(self) -> None:
        if self.announcement_channel is None or not self.game.is_started:
            return
        embed = discord.Embed(
            title=f"Jeopardy Game: {self.game.name}", description=self.game.description, color=0x1E90FF
        )
        for category, values in self.game.get_board().items():
            embed.add_field(name=category, value=str(values), inline=False)
        if self.gameboard is None:
            self.gameboard = await self.announcement_channel.send(embed=embed)
            self.save()
        else:
            await self.gameboard.edit(embed=embed)

    async def end(self) -> bool:
        """Post the winners. False when setup did not run."""
        if self.announcement_channel is None:
            return False
        embed = discord.Embed(title="🌟GAME OVER🌟", description="Thanks for playing! \n", color=discord.Color.green())
        winners = self.game.get_winners()
        embed.add_field(
            name="Winner" if len(winners) == 1 else "Winners", value=", ".join(winners) or "No players", inline=False
        )
        await self.announcement_channel.send(embed=embed)
        return True

    def get_member_role(self, member) -> discord.Role | None:
        """The team role of the member, or None."""
        for role in self.roles:
            if role in member.roles:
                return role
        return None

    @classmethod
    async def restore(cls, guild: discord.Guild, org_id: int, game_data: dict, helper: dict) -> "GameSession":
        """The session that an active_game row holds. A channel, role, message or member that is gone is dropped."""
        session = cls(org_id=org_id, guild=guild, game=JeopardyGame.from_json(game_data))
        saved = SavedObjects(guild, helper)
        session.date = helper.get("date")
        session.time = helper.get("time")
        session.category = saved.channel("category")
        session.stage = saved.channel("stage")
        session.announcement_channel = saved.channel("announcement_channel")
        session.scoreboard_channel = saved.channel("scoreboard_channel")
        session.roles = saved.find_all(guild.get_role, "roles")
        session.voice_channels = saved.find_all(guild.get_channel, "voice_channels")
        session._restore_players(saved)
        session.signup = await saved.message(session.announcement_channel, "signup_message")
        session.scoreboard = await saved.message(session.scoreboard_channel, "scoreboard_message")
        session.gameboard = await saved.message(session.announcement_channel, "gameboard_message")
        for uuid, post in (helper.get("question_posts") or {}).items():
            session.question_post[uuid] = {
                "message": await saved.message(session.announcement_channel, "question_post", post.get("message")),
                "roles_answered": saved.answered_roles(post.get("roles_answered") or []),
            }
        if saved.missing:
            logger.warning(
                "game restore dropped missing Discord objects org_id=%s guild_id=%s %s",
                org_id,
                guild.id,
                " ".join(saved.missing),
            )
        return session

    def _restore_players(self, saved: "SavedObjects") -> None:
        """Put the players that are still in the server back in the game and in their teams."""
        players = {str(member.id): member for member in saved.find_all(self.guild.get_member, "players")}
        self.game.players = list(players.values())
        saved_teams = saved.helper.get("teams") or {}
        for team in self.game.teams:
            member_ids = saved_teams.get(team.name, [])
            team.members = [players[member_id] for member_id in member_ids if member_id in players]
        if self.game.is_started:
            self.game.attach_roles(self.roles)

    # the button is still visible in discord, but after a restart nobody is behind it anymore. so give it a new one.
    async def reattach_views(self) -> None:
        """Put a new buzz-in view on each question post that is not answered, so its button works again."""
        for uuid, post in self.question_post.items():
            question = self.game.get_question_by_uuid(uuid)
            view = self._view(uuid)
            if post["message"] is None or question is None or question.answered or view is None:
                continue
            try:
                await post["message"].edit(view=view)
            except discord.HTTPException:
                logger.warning("question view not restored org_id=%s question=%s", self.org_id, uuid, exc_info=True)


# somebody could have deleted a channel while we were away. dont give up because of that, keep what is still there and
# write down what is missing.
class SavedObjects:
    """Finds the Discord objects of a saved game by the ids in helper. missing has each one that is gone."""

    def __init__(self, guild: discord.Guild, helper: dict):
        self.guild = guild
        self.helper = helper
        self.missing: list[str] = []

    def channel(self, key: str):
        channel_id = self.helper.get(key)
        if not channel_id:
            return None
        return self._find(self.guild.get_channel, key, channel_id)

    def find_all(self, getter, key: str) -> list:
        """The object of each id in helper[key], found with getter. One that is gone is left out."""
        found = [self._find(getter, key, item_id) for item_id in self.helper.get(key) or []]
        return [item for item in found if item is not None]

    def answered_roles(self, role_ids: list) -> list:
        """The team roles that buzzed in. None in the list is a player who buzzed in with no team role."""
        roles = []
        for role_id in role_ids:
            role = self._find(self.guild.get_role, "roles_answered", role_id) if role_id is not None else None
            if role is not None or role_id is None:
                roles.append(role)
        return roles

    async def message(self, channel, key: str, message_id: str | None = None):
        """The message with message_id, else with the id in helper[key], read from the channel."""
        message_id = message_id or self.helper.get(key)
        if not message_id:
            return None
        if channel is not None:
            try:
                return await channel.fetch_message(int(message_id))
            except discord.HTTPException:
                pass
        self.missing.append(f"{key}={message_id}")
        return None

    def _find(self, getter, key: str, item_id: str | None):
        item = getter(int(item_id)) if item_id else None
        if item is None:
            self.missing.append(f"{key}={item_id}")
        return item
