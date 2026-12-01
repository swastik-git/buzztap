# telegram_bot

The BuzzTap News bot (long polling, no public port). Only `TELEGRAM_ALLOWED_CHAT_ID` is answered.

| File | Holds |
|---|---|
| `bot.py` | python-telegram-bot wiring, start and stop |
| `commands.py` | `/top /status /stats /feeds /reload /pause /resume /quiet /help` |
| `callbacks.py` | ✍️, draft buttons, 👍 👎 votes, 🙈 Skip all |
| `draft_flow.py`, `preview.py` | Background drafting, edits and the preview |
| `publish_flow.py` | Approve and "I posted on X" |
| `visitors.py` | Ops bot notice for each new person who messages the bot |
| `ports.py` | Interfaces |

Run only one copy of the app per bot: two copies polling one token make Telegram return
"Conflict".
