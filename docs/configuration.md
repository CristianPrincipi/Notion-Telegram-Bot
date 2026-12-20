# Configuration

David reads everything it needs from environment variables. Deployed, they live
in the environment file the container starts with (`--env-file`, or `env_file:`
in Compose); on a local run, in a `.env` file. Both start from
[`.env.example`](../.env.example).

## What happens at startup

`config.validate()` runs before anything else. If a **required** variable is
missing or blank, David exits immediately and lists *every* problem in one
message, so a misconfigured deploy takes one fix rather than one redeploy per
variable. A missing **optional** variable only logs a warning: the bot starts and
loses the feature named below.

A variable that exists but is blank (`BUDGET_CEILING=` in an environment file, or a
platform variable created without a value) counts as **unset**, exactly as if the
line were not there.

## Required

| Variable | What it is |
| --- | --- |
| `TELEGRAM_TOKEN` | Your bot's token, from [@BotFather](https://t.me/botfather). |
| `OWNER_ID` | Your numeric Telegram user ID. Only this account can use the bot; everyone else is ignored. Send `/start` to [@userinfobot](https://t.me/userinfobot) to find it. |
| `CHAT_ID` | The chat that receives scheduled messages and error reports. For a private chat with the bot, this is the same number as `OWNER_ID`. |
| `NOTION_KEY` | Your Notion internal integration secret. |
| `EXPENSES_ID` | The Expenses database ID. |
| `LETTI_ID` | The Books database ID (*letti* is Italian for "read" — the name stayed). |
| `LITERATURE_ID` | The ID of the `Literature` **page** inside the Areas database. Every book is related to it. |
| `LEARN_ID` | The Learn database ID — where `Learn video`, `article`, `podcast` and `pdf` save. |
| `ANTHROPIC_API_KEY` | Your Anthropic API key, used by `Learn` and `Implement`, and to read a plain sentence as a command. |

## Optional

| Variable | Default | What it is |
| --- | --- | --- |
| `GOOGLE_CREDENTIALS_JSON` | — | The service-account JSON key for Google Calendar, pasted whole. Without it, `Remind`, `Agenda`, `Cancel` and the briefings' calendar half fail. |
| `GOOGLE_CALENDAR_ID` | — | The calendar David reads and writes: your calendar's ID (for your main Google calendar, your Gmail address). **Needed whenever you set `GOOGLE_CREDENTIALS_JSON`** — without it the calendar commands refuse, and so does `primary`, which for a service account is its *own* calendar, one nobody can see. |
| `SUPADATA_KEY` | — | [Supadata](https://supadata.ai) API key for YouTube transcripts. Without it, `Learn video` fails; everything else works. |
| `BRAIN_ID` | — | The Brain area database ID, for `Implement … - Brain` and `Get … - Brain`. |
| `FINANCE_ID` | — | The Finance area database ID, for `Implement … - Finance` and `Get … - Finance`. |
| `DIET_ID` | — | The Diet area database ID, for `Implement … - Diet` and `Get … - Diet`. |
| `{AREA}_ID` | — | Any other area: the area's name in capitals plus `_ID` (`Sleep` → `SLEEP_ID`). See [Adding an area](customization.md#adding-an-area). |
| `BUDGET_CEILING` | `300` | Your monthly budget in euros. Drives `B`, the morning pace line and the overspend warning. |
| `BRIEFINGS_ENABLED` | `on` | `off` stops the 07:30 and 20:00 briefings, and only those: the budget warning, the newspaper, the weekend messages and the rest of the [scheduled messages](features.md#scheduled-messages) still arrive. Any other value than on/off (or true/false, yes/no, 1/0) logs a warning and keeps them on. |
| `MONTHS_DB_ID` | discovered | The database the month pages live in. Unset, David finds it by following the Expenses `Account` relation, which is what you want. |
| `MONTH_ID` | — | **Outage fallback only.** If Notion cannot be reached the first time David looks up this month's page, it uses this page ID rather than nothing. David finds the real page itself; you never need to update this. |
| `ANTHROPIC_MAX_TOKENS` | `16000` | The longest answer one Claude call may return, counting the thinking Claude does before it answers. Raise it if a long source comes back as a truncated page — that error message names this variable. |
| `ANTHROPIC_DAILY_BUDGET_USD` | `5` | Estimated Anthropic spend allowed per day. Once reached, `Learn` and `Implement` are refused, and a sentence is no longer read as a command (typed commands still work), until midnight, Europe/Rome. |
| `ANTHROPIC_SPEND_FILE` | `.anthropic_spend.json` | Where the day's running spend is kept. The Docker image sets it to `/data/anthropic_spend.json`: mount a volume on `/data` to keep the count across restarts and deploys. Without one, a redeploy resets the day's count — a bounded over-spend, not a broken bot. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. An unrecognised value logs a warning and falls back to `INFO`. The HTTP libraries' own request lines stay off even at `DEBUG`: they would print the bot token. |
| `GROQ_API_KEY` | — | A Groq API key, used to transcribe [voice notes](features.md#voice-notes). The free tier is enough. Unset, a voice note is answered that transcription is not configured, and nothing else changes. See [Setup § Groq](setup.md#voice-notes-groq). |
| `KINDLE_TOKEN` | — | The secret the Kindle sends with every highlight ([Kindle quotes](features.md#kindle-quotes)). Unset, the endpoint does not start and nothing listens. Any long random string: `python -c "import secrets; print(secrets.token_urlsafe(32))"`. |
| `ASSISTANT_TOKEN` | — | The secret the phone sends with every request to the [Android assistant](assistant-android.md). Unset, its routes are off. A long random string, **different from `KINDLE_TOKEN`**: each one opens only its own routes. |
| `PORT` | `8080` | Port the HTTP endpoint (Kindle quotes, the Android assistant) listens on. Publish it on the host's loopback and point the tunnel at it ([Setup § Kindle](setup.md#kindle-quotes-optional)). Some platforms set it for you. |

## Where each feature gets its IDs

| Feature | Variables |
| --- | --- |
| Expenses, `B`, budget messages | `EXPENSES_ID` (+ `MONTHS_DB_ID`, `MONTH_ID`, `BUDGET_CEILING`) |
| Books and quotes | `LETTI_ID`, `LITERATURE_ID` |
| `Learn` | `LEARN_ID` (`Learn book` saves to `LETTI_ID`), `ANTHROPIC_API_KEY`, `SUPADATA_KEY` for videos |
| `Implement`, `Get` | `{AREA}_ID` for the area you name, `LEARN_ID` for the source page, `ANTHROPIC_API_KEY` |
| `Remind`, `Agenda`, `Cancel`, briefings | `GOOGLE_CREDENTIALS_JSON`, `GOOGLE_CALENDAR_ID` |
| Plain sentences | `ANTHROPIC_API_KEY` |
| Voice notes | `GROQ_API_KEY`, `ANTHROPIC_API_KEY` |
| Android assistant | `ASSISTANT_TOKEN`, `ANTHROPIC_API_KEY`, a public address |

Finding each Notion ID is covered in [Setup § Notion](setup.md#3-notion).

## Set by the build, not by you

`v` reports which build is running from four variables the `Dockerfile` stamps
into the image, from the `--build-arg`s the deploy passes
([Setup § 6](setup.md#6-deploy-with-docker)):

`GIT_COMMIT_SHA`, `GIT_BRANCH`, `GIT_COMMIT_MESSAGE`, `DEPLOY_ID`.

Do not set them in the environment file, and do not add them to `.env`. They are deliberately
absent from the tables above, which list what *you* configure: a value you typed
would make `v` describe a build that is not the one running. Where one is missing
— a local run, or an image built without the `--build-arg` — `v` says `unknown` and
names the variable instead of guessing.
