# bot

The Discord gateway bot. `bot_main.py` runs it as its own process. `main.py` runs it in a thread when `RUN_BOT_IN_API` is true.

## Files

| File | Holds |
| --- | --- |
| `factory.py` | `create_bot(loop)`: the bot with `HelperCog`, `GameCog` (from games) and `LeetCodeCog` (from leetcode) |
| `bot.py` | `BotFork`, the py-cord `Bot`. Cogs find each other with `bot.get_cog(name)` and call methods directly |
| `tools.py` | The `discord.*` tools: read the org's server over REST with the bot token |
| `cogs/helper.py` | `HelperCog`: game sign-up by reaction, which calls `GameCog.add_member`; `/clear` |

The `members` intent is privileged. Turn it on for the app in the Discord Developer Portal, or member lookups return nothing.

## Surface

- Routes: none. The game routes at `/api/bot` are in the `bot.games` sub-module, `submodules/games/`.
- Jobs: none. The LeetCode post runs as a job in the `bot.leetcode` sub-module, `submodules/leetcode/`.
- Tools: `discord.server`, `discord.channels`, `discord.messages`, `discord.search`, `discord.pins`, `discord.members` (scope `discord:read`). Each one reads only the org's own server, and only what the bot's Discord permissions let it see. `discord.search` reads recent history, up to 2000 messages, because Discord has no message search for bots. None of them write.
- Tables: none.
