"""
Centralized configuration for David.

Everything that used to be a magic number or an inline dict scattered across
the codebase now lives here. Change a category name, the budget ceiling, or a
shortcut once — and it applies everywhere.
"""

import logging
import os
from typing import NamedTuple

logger = logging.getLogger(__name__)


def env_or(name: str, default: str = "") -> str:
    """The variable, stripped — or `default` when it is unset OR blank.

    The ONE definition of "unset", shared by validate() and every reader with a
    default. `os.environ.get(name, default)` falls back only when the key is
    ABSENT, so a `.env` line `BUDGET_CEILING=` (or a host's variable created
    without a value) reached float("") and killed David at import, before
    validate() could say anything — while validate() itself had always treated
    the same blank as unset. tests/test_config_validate.py refuses a default
    passed to os.environ.get anywhere but here.
    """
    return os.environ.get(name, "").strip() or default


# ─── BUDGET ────────────────────────────────────────────────────────────────────
# Monthly budget ceiling, in euros. Override with BUDGET_CEILING.
BUDGET_CEILING = float(env_or("BUDGET_CEILING", "300"))


# ─── KINDLE QUOTES ─────────────────────────────────────────────────────────────
# The Kindle (KOReader plugin `citazioni`) posts highlights to David over HTTP.
# The endpoint only starts when KINDLE_TOKEN is set; without it David runs as a
# pure Telegram worker, exactly as before. See bot/kindle_http.py.
KINDLE_TOKEN = env_or("KINDLE_TOKEN")
# The Android assistant (bot/assistant.py) shares the server and the port, with
# its own secret: the Kindle's token cannot drive it. Unset, its routes are off.
ASSISTANT_TOKEN = env_or("ASSISTANT_TOKEN")
# The public address (a tunnel or a platform's domain) routes to $PORT; default 8080.
KINDLE_PORT = int(env_or("PORT", "8080"))
# A highlight plus its metadata is a few KB. Anything far beyond the longest quote
# one block can hold is refused by aiohttp before it reaches the handler.
KINDLE_MAX_REQUEST_BYTES = 256 * 1024
# Request ids remembered to answer a Kindle retry without writing the quote twice.
# In memory on purpose (CLAUDE.md, hard rule 1): losing it on a restart only
# re-opens the tiny window where a lost response AND a restart coincide.
KINDLE_SEEN_IDS = 500


# ─── NOTION SCHEMA ─────────────────────────────────────────────────────────────
# Every Notion column David names, and every page it looks up by title — one
# home. A column renamed in Notion is one line changed here and nothing else.
#
# Keyed per DATABASE, not per name, even where two values agree: Books and Learn
# both call their title "Name" today, but they are two databases, and renaming
# one must not rename the other. `Learn book` files into Books through the same
# code path as every other Learn type, which is why
# services/learn.create_learn_page picks these by database.
#
# Only WRITES name a title column. Reads discover it — notion_client.title_property
# for searches, services/month.py for the month pages — so the *_TITLE_PROPERTY
# lines are what a page CREATE sends, and nothing reads them back.
#
# Why here and not beside the code that uses them: several have readers in two
# layers. IMPLEMENTED_PROPERTY is written by services/ and read by proactive/,
# and services/ may not import proactive/ — so while it lived in learn_nudge.py
# the writers could not use it, and spelled it out themselves.
# tests/test_notion_schema.py refuses a quoted name anywhere else, so a new call
# site cannot quietly start a second home.

# Expenses (EXPENSES_ID)
EXPENSE_TITLE_PROPERTY    = "Name"        # title
EXPENSE_AMOUNT_PROPERTY   = "Amount"      # number
EXPENSE_DATE_PROPERTY     = "Date"        # date
EXPENSE_CATEGORY_PROPERTY = "Category"    # multi-select, values from CATEGORY_MAP
# The column that relates a row to its month page. services/month.py follows it
# to discover WHICH database the month pages live in, and services/notion_ids.py
# checks it when it validates the schema.
EXPENSE_MONTH_RELATION    = "Account"     # relation → the month pages

# Books (LETTI_ID) — also where `Learn book` pages are filed
BOOK_TITLE_PROPERTY  = "Name"             # title
BOOK_AUTHOR_PROPERTY = "Author"           # rich text
BOOK_GENRE_PROPERTY  = "Genre"            # multi-select, values from GENRE_MAP
BOOK_AREA_RELATION   = "Area"             # relation → the Areas database (LITERATURE_ID)

# Learn (LEARN_ID)
LEARN_TITLE_PROPERTY  = "Name"            # title
LEARN_AUTHOR_PROPERTY = "Author"          # rich text; articles only
# The de-duplication key. It is not created by this code: adding a column to a
# database David does not own the schema of is a bigger decision than
# de-duplicating one command. When it is missing, run_learn says so and carries
# on — see the note there.
LEARN_SOURCE_PROPERTY = "Source URL"      # URL, or rich text
# Ticked by both Implement paths, read by the Saturday nudge — which REFUSES
# when the column is missing (proactive/learn_nudge.py says why).
IMPLEMENTED_PROPERTY  = "Implemented"     # checkbox

# The one page David keeps in each area database ({AREA}_ID) and in DIET_ID:
# found by exact title, created on first use.
MANUAL_TITLE_PROPERTY = "Name"            # title
MANUAL_PAGE_TITLE     = "Manual"
DIET_TITLE_PROPERTY   = "Name"            # title
DIET_PAGE_TITLE       = "Diet"


# ─── SHORTCUT MAPS ─────────────────────────────────────────────────────────────
# Single source of truth for every command shortcut. Previously these were
# redefined inline in handle_message AND handle_document (genre map appeared twice).

GENRE_MAP = {
    "s":  "Satira",
    "h":  "History",
    "m":  "Manga",
    "p":  "Poetry",
    "a":  "Adventure",
    "ph": "Philosophy",
}

CATEGORY_MAP = {
    "s": "Shopping",
    "f": "Food",
    "g": "Gift",
    "h": "Health",
    "t": "Travel",
    "a": "Activity",
    "o": "Other",
}

# Default category when none is supplied on an expense
DEFAULT_CATEGORY = "Food"

# The areas the menu offers as buttons for `Get` and `Implement`. Each one's
# {AREA}_ID is declared in OPTIONAL_ENV (tests/test_menu.py checks it). A button,
# not a limit: any other area still works typed, as it does in a typed command —
# get_area_db_id maps any name to its {AREA}_ID.
AREA_BUTTONS = ("Brain", "Finance", "Diet")


# ─── LEARN CONTENT TYPES ───────────────────────────────────────────────────────
# What `Learn [type] [source]` accepts, the page icon each type gets, and which
# database it is filed in. One map rather than the two that lived in learn.py
# (TYPE_EMOJI, plus the dict inside _get_db_id) precisely because they were keyed
# identically and had to agree: a type in one and not the other is a command that
# either files nowhere or files with the wrong icon, and nothing would say so.
#
# The VALUE is the env var's NAME, not its value. config.py does not read feature
# IDs — each module reads its own os.environ (see learn._get_db_id, and
# implement.get_area_db_id, which derives its key the same way).

class LearnType(NamedTuple):
    emoji:  str
    db_env: str


LEARN_TYPES = {
    "video":   LearnType("🎬",  "LEARN_ID"),
    "article": LearnType("📰",  "LEARN_ID"),
    "book":    LearnType("📚",  "LETTI_ID"),
    "podcast": LearnType("🎙️", "LEARN_ID"),
    "pdf":     LearnType("📄",  "LEARN_ID"),
}

DEFAULT_LEARN_EMOJI = "📖"

# The types that have no source text at all: nothing is fetched, nothing is read,
# and Claude answers from its own recollection of the work. Every other type is
# summarised from bytes that actually arrived.
#
# A set rather than a flag on LearnType, because the distinction is not about how
# a type is FILED — it is about whether the page's content can be traced back to
# anything. Adding a type here is what makes it wear the marker below.
KNOWLEDGE_RECALL_TYPES = frozenset({"book"})

# ─── UNVERIFIED SOURCES ────────────────────────────────────────────────────────
# `Learn book Atomic Habits` sends "Please summarise the book: X" and files the
# answer next to pages built from a real transcript or a real article. Nothing on
# the page said which one it was — and for anything obscure, translated or recent
# the model will produce confident, plausible, wrong detail. That page then flows
# into a Manual through Implement as though it had been extracted from a text.
#
# So the page carries a marker. THE MARKER IS A SENTENCE IN THE PAGE BODY, not a
# property, and that is the whole design:
#
#   • it is visible in Notion without opening a properties panel;
#   • it survives notion_client.blocks_to_text, which is how Implement reads a
#     source page — so the model doing the merge is told, in the same text, that
#     what it is merging is a recollection;
#   • a property would be invisible to both, and would need a schema change
#     before David could write a page at all.
#
# MARKER is the part that is matched. NOTE is what a person reads. The matched
# part is a fragment of the sentence rather than the whole of it, so the wording
# can be improved without orphaning every page already written.
UNVERIFIED_MARKER = "UNVERIFIED — generated from model recollection"

UNVERIFIED_NOTE = (
    f"⚠️ {UNVERIFIED_MARKER}. No source text was read. "
    "Quotes, figures, names and dates here may be fabricated, and are not "
    "evidence of what the work actually says. Verify before acting on it."
)


# The H2 a Learn page's takeaways live under. ONE string, because it is written
# by services/learn.py and read by proactive/takeaway.py — and a heading reworded
# in the writer while the reader still looks for the old text does not fail, it
# just quietly stops finding anything, which is a silent weekly job rather than
# an error. Exactly the trap UNVERIFIED_MARKER above is written to avoid, and the
# reason that one is a constant too.
TAKEAWAYS_HEADING = "✅ Key Takeaways"


# ─── CANCELLING A CALENDAR EVENT ───────────────────────────────────────────────
# How far ahead `Cancel [Name]` looks, in days, starting from midnight today.
#
# THE BOUND IS A HARD RULE 4 REQUIREMENT, not a performance knob: a destructive
# command has to have a defined scope, and this is the calendar's equivalent of
# the expense lookup's month filter. Unbounded, `Cancel Gym` would reach a
# recurring Gym eighteen months out and offer to delete an instance of it you
# have no memory of booking.
#
# Thirty days is the horizon over which you actually remember what is on the
# calendar and would recognise a match in a numbered list. It also keeps the
# lookup to one Google page in normal use. Beyond it, cancelling is a job for
# Google Calendar itself, where you can see what you are removing.
#
# Widening this on a failed read is what services/cancel.py refuses to do, and
# that refusal is the part worth keeping if this number ever changes.
CANCEL_SEARCH_DAYS = 30


def is_unverified_source(text: str) -> bool:
    """True if this page text carries the unverified-source marker.

    One predicate, used by the writer (services/learn.py) and by the reader
    (services/implement.py). Two `in` checks in two modules is how a marker gets
    reworded in one of them and silently stops being detected in the other.
    """
    return UNVERIFIED_MARKER in (text or "")


def genre_help() -> str:
    """Human-readable list of genre shortcuts for help/error messages."""
    return " · ".join(GENRE_MAP.keys())


def category_help() -> str:
    return " · ".join(CATEGORY_MAP.keys())


# ─── BLOCKING-CALL TIMEOUTS ────────────────────────────────────────────────────
# Every blocking call is now run on a worker thread via asyncio.to_thread, so a
# slow one no longer freezes the bot. These are the OUTER caps (asyncio.wait_for)
# on the operations that could otherwise run forever. They are separate from, and
# larger than, the per-request timeouts handed to requests.
#
# An outer cap is NOT redundant with a requests timeout. requests' read timeout
# is per socket read and restarts on every byte, so a server trickling one byte
# at a time never trips it; wait_for bounds the whole operation regardless.
#
# ONLY READS ARE CAPPED THIS WAY. asyncio.wait_for cancels the awaiting task but
# cannot cancel the worker thread — the blocking call runs to completion in the
# background either way. Timing out a Notion WRITE would therefore tell the user
# it failed while it was still in flight. Notion calls are already bounded by
# notion_request's per-request timeout and its bounded retries, so they are
# offloaded to a thread but not wrapped in wait_for.

ANTHROPIC_READ_TIMEOUT = 300   # per request — a 2-hour transcript is slow to summarise
ANTHROPIC_TIMEOUT      = 330   # outer cap; must stay above ANTHROPIC_READ_TIMEOUT
SOURCE_FETCH_TIMEOUT   = 90    # YouTube transcript or article scrape
PDF_PARSE_TIMEOUT      = 120   # pypdf text extraction: CPU-bound and unbounded by itself
INTERPRET_TIMEOUT      = 30    # one sentence read as a command; the chat waits on it
TRANSCRIBE_TIMEOUT     = 60    # one voice note, Groq's whole round trip


# ─── ANTHROPIC ─────────────────────────────────────────────────────────────────
# One model name for the whole bot. It was hard-coded three times — in learn.py,
# implement.py and implement_diet.py — so an upgrade meant finding all three.
#
# Claude Sonnet 4.5 retires on 2026-11-30. Sonnet 5.5 is not a drop-in swap, and
# clients/anthropic_client.py's docstring says why: it rejects a forced tool call
# (so the answer comes back as structured output) and thinks by default (so
# every call names an effort level, below). The cost rates further down move
# with this name; tests/test_anthropic_client.py checks they do.
ANTHROPIC_MODEL = "claude-sonnet-5-5"

# How hard the model thinks before it answers. Thinking bills as OUTPUT — the
# expensive half — and counts toward the output cap, and Sonnet 5.5 thinks at
# "high" unless told otherwise, so leaving this unset would have made the move
# to a cheaper model more expensive. Levels: low, medium, high, xhigh, max.
#
#   ANTHROPIC_EFFORT        summaries, merges and first-run Manual builds: they
#                           write what ends up in Notion.
#   ANTHROPIC_ROUTE_EFFORT  the routing calls: they pick section NAMES from a
#                           list, which is classification, not writing.
#
# Starting points from Anthropic's guidance for this model, not a measurement of
# David's own traffic (none was run). Retune from the `Anthropic … in= out=`
# lines in David's log. Like the output caps, a call site names one of
# these, never a literal (tests/test_claude_schemas.py).
ANTHROPIC_EFFORT       = "medium"
ANTHROPIC_ROUTE_EFFORT = "low"

# THE INTERPRETER — a plain sentence ("ho speso 12 euro da Carrefour") turned into
# one of David's commands (services/interpret.py). Its own model, because it is
# the one Claude call that does not write anything: it picks a command and fills
# in its parts, and the result is shown and — for a write — confirmed before it
# runs. That is classification, and the cheapest model that does it keeps the
# feature inside "free, or a few cents a month" (CLAUDE.md). The cap is small
# because the answer is one line; thinking counts toward it.
ANTHROPIC_INTERPRET_MODEL      = "claude-haiku-5-5"
ANTHROPIC_INTERPRET_EFFORT     = "low"
ANTHROPIC_INTERPRET_MAX_TOKENS = 2048

# A message longer than this is not sent to the interpreter at all: a command is
# a line, and a pasted article is not a request — reading it would cost a real
# fraction of a cent to answer "I didn't get that".
INTERPRET_MAX_CHARS = 500

# ─── VOICE NOTES ───────────────────────────────────────────────────────────────
# Transcribed by Groq (clients/speech_client.py), on its free tier: CLAUDE.md's
# "free, or a few cents a month". `turbo` is Groq's cheaper and faster Whisper;
# Italian is named rather than detected, which Groq says improves both accuracy
# and latency. A voice note longer than VOICE_MAX_SECONDS is refused before it is
# downloaded: a command is a sentence, and a long note would spend the free
# tier's audio allowance on something that cannot be one. 30 seconds of speech is
# about the INTERPRET_MAX_CHARS the interpreter reads at most.
TRANSCRIBE_MODEL    = "whisper-large-v3-turbo"
TRANSCRIBE_LANGUAGE = "it"
VOICE_MAX_SECONDS   = 30

# OUTPUT cap: the default ceiling on one answer, and the ONE number describing
# it. Overridable from the environment because it is the lever the truncation
# error names, and that error arrives at the exact moment you cannot afford a
# code change and a redeploy to act on it.
#
# It was not always the only number: services.learn.summarize_with_claude passed
# a literal 4096, SHADOWING this at the one call site that can plausibly hit the
# cap. A ~50-minute podcast summarised against a 5-7 section schema was cut off
# mid-object, nothing was saved, and the error advised raising a constant that
# call site ignored. Same class as SUMMARY_INPUT_CHARS and MANUAL_SOURCE_CHARS —
# one budget, two numbers — except a shadowed constant does not drift into being
# wrong, it starts that way.
#
# A caller may still pass its own value, and ANTHROPIC_ROUTE_MAX_TOKENS below is
# what that is for: a DIFFERENT budget, named, not an anonymous literal.
#
# The ceiling on raising it is ANTHROPIC_READ_TIMEOUT, not the SDK. The comment
# here used to say 8192 "stays well under the ~16k above which the SDK refuses a
# non-streaming request outright" — that guard exists, but messages.create only
# reaches it when the client timeout is the SDK default, and _client() always
# sets one. So it has never applied to David, and reasoning from it would have
# capped this at a limit nothing was enforcing.
#
# 16000, up from 8192, because on Sonnet 5.5 the model's THINKING counts toward
# this cap too, even though its text is never returned: 8192 was sized for the
# answer alone. It is a ceiling, not a charge — a call pays for what it uses.
ANTHROPIC_MAX_TOKENS = int(env_or("ANTHROPIC_MAX_TOKENS", "16000"))

# The routing calls answer with a LIST OF SECTION NAMES, not prose, so they are
# a genuinely smaller budget and capping them separately is real money on the
# Implement path. It is named here because it was the same anonymous 2048 in
# services/implement.py and services/implement_diet.py, which is one edit away
# from being two different numbers for one decision.
#
# 4096, up from 2048, for the same reason as the cap above: thinking now counts
# toward it. At ANTHROPIC_ROUTE_EFFORT the model mostly skips thinking, but a
# long source can still draw some, and a routing call cut off at the cap fails
# the whole Implement.
ANTHROPIC_ROUTE_MAX_TOKENS = 4096

# INPUT cap: how much source text one summarisation may be given. ~100k chars
# covers a 2-hour video transcript in a single call.
#
# This constant is owned by what CONSUMES the text, not by what fetches it, and
# there is exactly one of it because the alternative already shipped: the article
# extractor capped at 12,000 while the summariser accepted 100,000, so every
# article over ~12k chars was summarised from its first eighth and nothing said
# so. Two independent numbers describing one budget drift the moment either
# moves. An extractor must NOT pre-truncate to this value either — then
# `run_learn` could not tell a source of exactly the budget from one cut down to
# it, and the warning below would be unreliable at its own boundary.
#
# services.learn.run_learn is the single place text is cut to fit, and it says so
# in the reply when it does. A partial summary you are told about is a different
# thing from a thin Manual entry you discover months later.
SUMMARY_INPUT_CHARS = 100_000

# INPUT caps for the two Implement paths: how much of the SOURCE page one merge
# may be given. Separate from SUMMARY_INPUT_CHARS above, and not one number
# shared between them, because each bounds a different input:
#
#   MANUAL_SOURCE_CHARS   the Learn page's text, in the flat-Manual prompts
#                         (services/implement.py: route, merge, first-run build)
#   DIET_SUMMARY_CHARS    the Learn page's text, in the Diet toggle-tree prompts
#                         (services/implement_diet.py: route, merge)
#
# They are lower than SUMMARY_INPUT_CHARS because these prompts are not only
# source text: each also carries the current content of every section being
# merged into, and that half is sent WHOLE (Hard Rule 3 — a section is sent
# entire or not at all, because the merge's reply replaces what is on the page).
#
# Each of these was five anonymous literals — `source_text[:60000]` at three
# call sites and `summary_text[:50000]` at two — so a long Learn page merged into
# a Manual from its first 60k characters and the reply read exactly like a full
# merge. Same defect as the extractor/summariser pair documented above, one layer
# along. services.implement.fit_to_budget is now the only place either cut
# happens, it logs the pre-truncation length at WARNING, and it says so in the
# reply. The prompt builders must NOT re-slice: with a cap at both ends, a source
# of exactly the budget and one cut down to it are the same string, and the
# warning stops being reliable at its own boundary.
MANUAL_SOURCE_CHARS = 60_000
DIET_SUMMARY_CHARS  = 50_000

# Retries on 429 / 5xx / 529 and network errors, with exponential backoff. The
# Notion client has had this for ages; the Anthropic calls did not, so a single
# rate-limit response after two minutes of transcript fetching threw the whole
# job away and the re-run paid for the tokens a second time.
#
# NOTE the interaction with ANTHROPIC_TIMEOUT: worst case is
# ANTHROPIC_READ_TIMEOUT × (ANTHROPIC_MAX_RETRIES + 1), which is longer than the
# outer wait_for. That is accepted rather than tuned away — retries are triggered
# by 429/529, which fail in milliseconds, so the worst case needs three
# separately-stalled generations. If wait_for does fire first the user is told it
# gave up, and nothing has been written to Notion at that point either way.
ANTHROPIC_MAX_RETRIES = 3

# ─── DAILY SPEND GUARD ─────────────────────────────────────────────────────────
# A runaway loop or a habit of re-running `Learn` on long videos is invisible
# until the invoice arrives. The guard refuses new calls once the day's estimated
# spend passes the threshold, and the refusal reaches Telegram as the command's
# error — every Anthropic call in David is user-initiated, so there is always
# someone at the keyboard to read it.
#
# Rates are per MILLION tokens (input, output), one pair per model David calls,
# and MUST move with the model names above — tests/test_anthropic_client.py
# (PUBLISHED_RATES) goes red when they drift. They were one pair, the main
# model's, and every call was priced at it: a Haiku call would have counted
# twenty times its cost. complete_json refuses a model with no rates here, since
# a call the guard cannot count is one it cannot stop. Output tokens include the
# model's thinking, which is billed as output. Haiku's pair holds up to a
# 100K-token prompt; the interpreter's is a few thousand.
ANTHROPIC_RATES = {
    ANTHROPIC_MODEL:           (2.00, 10.00),
    ANTHROPIC_INTERPRET_MODEL: (0.10, 0.50),
}
ANTHROPIC_INPUT_COST_PER_MTOK, ANTHROPIC_OUTPUT_COST_PER_MTOK = ANTHROPIC_RATES[ANTHROPIC_MODEL]

ANTHROPIC_DAILY_BUDGET_USD = float(env_or("ANTHROPIC_DAILY_BUDGET_USD", "5"))


# ─── WEEKDAYS ──────────────────────────────────────────────────────────────────
# python-telegram-bot's JobQueue.run_daily(days=...) numbers 0-6 as
# SUNDAY-saturday. It was monday-sunday before PTB v20, and a call site that
# kept the old "0=Mon" comment ran the budget recap on Friday and Saturday for
# months. Never write a bare integer at a run_daily call site — use these.
SUNDAY    = 0
MONDAY    = 1
TUESDAY   = 2
WEDNESDAY = 3
THURSDAY  = 4
FRIDAY    = 5
SATURDAY  = 6


# ─── PROACTIVE SYSTEM ──────────────────────────────────────────────────────────
# Timezone + schedule for proactive (push) jobs. Add new schedules here as you
# build out the features.
PROACTIVE_TIMEZONE      = "Europe/Rome"

# Morning Briefing — today's events + budget pace (the slot the old daily
# reminder job used).
MORNING_BRIEFING_HOUR   = 7
MORNING_BRIEFING_MINUTE = 30

# Evening Briefing — tomorrow's events (enough lead time to prep tonight).
EVENING_BRIEFING_HOUR   = 20
EVENING_BRIEFING_MINUTE = 0

# The switch for those two briefings, and for nothing else: for someone who gets
# the same summary from another assistant. On unless it says otherwise. Kept as
# written; proactive/scheduler.py reads it through briefings_enabled().
BRIEFINGS_ENABLED = env_or("BRIEFINGS_ENABLED", "on")
_SWITCH_ON  = ("on", "true", "yes", "1")
_SWITCH_OFF = ("off", "false", "no", "0")


def briefings_enabled(raw: str) -> tuple:
    """(enabled, complaint). A value that is neither on nor off keeps the briefings
    on, loudly: a typo must not silence two daily messages, nor stop startup."""
    value = raw.strip().lower()
    if value in _SWITCH_OFF:
        return False, None
    if value in _SWITCH_ON:
        return True, None
    return True, f"BRIEFINGS_ENABLED={raw!r} is neither on nor off — keeping the briefings on."


# Budget Pacing — a "trending over" alert (Step 4). Fires only when, past the
# noisy early-month days, you're projected to blow the ceiling by a meaningful
# margin. The Morning Briefing already shows the daily pace tag; this is the
# louder mid-day escalation with the projection + driver category.
BUDGET_PACING_HOUR          = 13     # 13:00 — a mid-day checkpoint, separate from both briefings
BUDGET_PACING_MINUTE        = 0
BUDGET_PACING_MIN_DAY       = 5      # skip days 1-4: total/day projections are too noisy that early
BUDGET_PACING_THRESHOLD_PCT = 0.05   # only warn if projected to exceed the ceiling by >= 5%

# Month Rollover — points the expense month at the new month's Notion page on the
# 1st, creating or renaming that page if needed (see services/month.py).
#
# 00:05 local, and DAILY rather than monthly: running it daily is what makes a
# FAILED or MISSED rollover retry tomorrow instead of waiting a month for the next
# firing. The job RUNS every night; it only SPEAKS when the run lands on a month
# David was not already on — see Rollover.rolled_over in services/month.py.
#
# 00:05 is also chosen to sit clear of Europe/Rome's DST switches (02:00→03:00 in
# March, 03:00→02:00 in October): a job scheduled inside that hour is either
# skipped or run twice on those two nights a year.
MONTH_ROLLOVER_HOUR   = 0
MONTH_ROLLOVER_MINUTE = 5

# Weekly Heartbeat — proof David is alive and its dependencies answer.
#
# It ALWAYS sends, which is the whole design: a probe that only speaks on failure
# is equally silent when the bot is dead, the JobQueue never registered, or the
# Telegram token was revoked — the outages most worth catching. The message is the
# liveness proof, so a MISSING Sunday message is itself the alarm.
#
# Sunday 20:30: late enough to sit clear of the 20:00 daily evening briefing, and
# on a weekday you have a weekly rhythm for, so an absence is noticeable.
HEARTBEAT_DAY    = SUNDAY
HEARTBEAT_HOUR   = 20
HEARTBEAT_MINUTE = 30

# Learn Nudge — the Learn pages you saved and never merged into a Manual.
#
# Weekly, and Saturday 10:00 specifically. Daily would be noise: the list barely
# changes between one day and the next, and a message you learn to swipe away is
# worse than none. Saturday morning is when acting on it is realistic, which is
# the only test a nudge has to pass.
#
# SATURDAY is the named constant, never a bare 6 — a run_daily call site with a
# hand-written weekday number is how the budget recap fired on the wrong days for
# months (see the weekday block above).
#
# The slot is also clear of all six existing jobs; test_no_two_jobs_share_a_slot
# asserts that no two ever collide.
LEARN_NUDGE_DAY    = SATURDAY
LEARN_NUDGE_HOUR   = 10
LEARN_NUDGE_MINUTE = 0

# How old an unimplemented page must be before it is named. Nudging about
# something you saved an hour ago trains you to ignore the nudge; a week is long
# enough that not having merged it was a decision rather than a delay.
#
# The comparison runs in NOTION, as `created_time before (now - this)`, and
# `before` is strict — so a page created exactly this many days ago is not yet
# named and becomes eligible a moment later.
LEARN_NUDGE_STALE_DAYS = 7

# How many get named. A list of forty is the same as no list: it is a backlog,
# not a task. The rest are counted, so the size of the debt is still visible.
LEARN_NUDGE_MAX_ITEMS = 5

# Takeaway of the Week — one bullet from one Learn page's takeaways, resurfaced.
#
# Sunday 11:00: a reading slot, an hour clear of the 09:30 recap and well clear
# of the 20:30 heartbeat. Weekly because it is a nudge to think, not an alert —
# daily would turn a resurfaced idea into wallpaper.
TAKEAWAY_DAY    = SUNDAY
TAKEAWAY_HOUR   = 11
TAKEAWAY_MINUTE = 0

# How many DISTINCT pages to open looking for a takeaways section before giving
# up for the week. Bounded because a database whose pages have no takeaways —
# every `Learn book` page whose summary came back without any, and everything
# saved before that section existed — would otherwise be opened one at a time,
# forever, on a worker thread.
#
# The pages are sampled WITHOUT replacement, so this counts pages rather than
# dice rolls: with replacement, a three-page database could spend all five
# attempts on the same page.
TAKEAWAY_MAX_ATTEMPTS = 5


# ─── DAILY NEWSPAPER ───────────────────────────────────────────────────────────
# `Giornale` and the morning job: RSS feeds → one EPUB, sent as a document. No
# model, no paid API — feedparser, trafilatura, rapidfuzz and ebooklib only.
#
# WHAT IS READ AND WHEN lives in news_sources.yaml, not here, because it is the
# part meant to be edited without reading code: the sources, the category map,
# the keywords, the clustering threshold and the time of the job. This block is
# the plumbing around it.
NEWSPAPER_SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "news_sources.yaml")
# The job's time when news_sources.yaml cannot be read at startup. The job still
# runs then, and reports the broken file in the chat — degraded out loud, never
# by failing startup. The file's own `schedule` wins whenever it loads.
NEWSPAPER_DEFAULT_HOUR   = 6
NEWSPAPER_DEFAULT_MINUTE = 30
NEWSPAPER_WINDOW_HOURS   = 24     # only items published in the last day
NEWSPAPER_FETCH_TIMEOUT  = 15     # per request: one feed, or one article page
NEWSPAPER_FETCH_WORKERS  = 6      # article pages fetched at once
# Below this many characters an extracted article is treated as a paywall or a
# teaser: the feed's summary is used instead, with a pointer to the site.
NEWSPAPER_MIN_TEXT_CHARS = 300
# Two titles in the SAME section at or above this rapidfuzz ratio are one story,
# and only the longest article is kept. Stricter than the cross-section
# clustering threshold in the YAML: this one deletes, that one only groups.
NEWSPAPER_DEDUPE_THRESHOLD = 90
# The outer cap on a whole build (Hard rule: long reads get an asyncio.wait_for).
# ~13 feeds and ~70 articles at 6 at a time is well under a minute on a good day;
# this is for the day a publisher trickles bytes.
NEWSPAPER_BUILD_TIMEOUT  = 300


# ─── ENVIRONMENT CONTRACT ──────────────────────────────────────────────────────
# Every environment variable David reads, in one place. The descriptions here are
# what the startup error and the not-set warnings print. docs/configuration.md
# and .env.example describe the same variables for someone setting David up:
# a variable added here gets a row there and a line there, in the same PR.

REQUIRED_ENV = {
    "TELEGRAM_TOKEN":    "Telegram bot token from @BotFather.",
    "OWNER_ID":          "Numeric Telegram user ID allowed to use the bot. Everyone else is ignored.",
    "CHAT_ID":           "Telegram chat that receives scheduled briefings and error reports.",
    "NOTION_KEY":        "Notion internal integration secret.",
    "EXPENSES_ID":       "Notion Expenses database ID.",
    "LETTI_ID":          "Notion Books ('Letti') database ID.",
    "LITERATURE_ID":     "Notion page ID of the Literature area; books relate to it.",
    "LEARN_ID":          "Notion Learn database ID for videos, articles, podcasts and PDFs.",
    "ANTHROPIC_API_KEY": ("Anthropic API key used to summarise Learn and Implement content, "
                          "and to read a plain sentence as a command."),
}

OPTIONAL_ENV = {
    # OPTIONAL SINCE services/month.py STOPPED DEPENDING ON IT. It used to be
    # required, and was contradicted by the module that reads it: that module
    # treats it as a first-boot SEED and resolves the real page by title, so David
    # starts and runs correctly with it unset. Leaving it in REQUIRED_ENV meant a
    # deploy without it died at startup over a value nothing needs — required by
    # contract, optional in practice, which is the kind of gap that gets
    # "resolved" by pasting a stale page ID back in to make the error go away.
    "MONTH_ID":                ("Fallback Notion page ID for the current month, used only if "
                                "Notion cannot be reached. David resolves the real page itself."),
    "SUPADATA_KEY":            "Supadata API key for YouTube transcripts. Without it, `Learn video` fails.",
    "GOOGLE_CREDENTIALS_JSON": "Service-account JSON for Google Calendar. Without it, reminders fail.",
    "GOOGLE_CALENDAR_ID":      ("Your calendar's ID (for your main calendar, your Gmail address). "
                                "Without it the calendar commands refuse: a service account's "
                                "'primary' is its own calendar, which nobody can see."),
    "DIET_ID":                 "Notion Diet area database ID. Needed by `Implement ... - Diet`.",
    "BRAIN_ID":                "Notion Brain area database ID. Needed by `Implement ... - Brain`.",
    "FINANCE_ID":              "Notion Finance area database ID. Needed by `Implement ... - Finance`.",
    "BUDGET_CEILING":          "Monthly budget ceiling in euros. Defaults to 300.",
    "BRIEFINGS_ENABLED":       ("Whether the 07:30 and 20:00 briefings are sent: on or off. "
                                "Defaults to on. No other scheduled message changes."),
    "MONTHS_DB_ID":            ("Notion database the month pages live in. Discovered from the "
                                f"Expenses '{EXPENSE_MONTH_RELATION}' relation when unset."),
    "ANTHROPIC_MAX_TOKENS":       ("Output-token ceiling for one Claude answer, thinking "
                                   "included. Defaults to 16000. Raise it if a long source "
                                   "is summarised to a truncated page — that error names "
                                   "this variable."),
    "ANTHROPIC_DAILY_BUDGET_USD": ("Estimated Anthropic spend allowed per day before Learn, "
                                   "Implement and reading sentences are refused. Defaults to 5."),
    "ANTHROPIC_SPEND_FILE":       ("Where the running daily spend is recorded. "
                                   "Defaults to .anthropic_spend.json."),
    "LOG_LEVEL":                  ("Logging verbosity: DEBUG, INFO, WARNING, ERROR or "
                                   "CRITICAL. Defaults to INFO."),
    "GROQ_API_KEY":               ("Groq API key (free tier) used to transcribe voice notes. "
                                   "Without it a voice note is answered that transcription "
                                   "is not configured."),
    "KINDLE_TOKEN":               ("Shared secret the Kindle sends with each highlight. Without "
                                   "it the Kindle quote endpoint does not start."),
    "ASSISTANT_TOKEN":            ("Shared secret the Android assistant (HTTP Shortcuts) sends "
                                   "with each request. Without it the assistant endpoint is off."),
    "PORT":                       ("Port the HTTP endpoint (Kindle quotes, Android assistant) "
                                   "listens on. Defaults to 8080."),
}


def validate() -> None:
    """Fail fast when the environment is incomplete. Call first thing at startup.

    Reads os.environ directly rather than the module constants above, so it
    reports the real state of the process.

    WHY: every ID below is read at import time, so a missing one becomes None and
    then a confusing downstream symptom — a missing NOTION_KEY builds the header
    "Bearer None" and surfaces as a 401 hours later, against whichever command
    happened to run first. Every problem is collected and reported in ONE exit so
    a misconfigured deploy takes one fix, not one redeploy per variable.

    Raises SystemExit if anything required is missing or malformed. Optional
    variables only log a warning: the bot runs fine without them, minus the
    feature each one powers.
    """
    problems = []

    missing = [name for name in REQUIRED_ENV if not env_or(name)]
    if missing:
        problems.append(f"Missing {len(missing)} required environment variable(s):")
        problems += [f"    {name} — {REQUIRED_ENV[name]}" for name in missing]

    # OWNER_ID gates every inbound message and is turned into an int to build the
    # Telegram filter, so a non-numeric value is just as fatal as a missing one —
    # and would otherwise crash with a bare ValueError during handler setup.
    owner_id = env_or("OWNER_ID")
    if owner_id and not _is_int(owner_id):
        problems.append(
            f"OWNER_ID must be a numeric Telegram user ID, got {owner_id!r}. "
            "Send /start to @userinfobot to find yours."
        )

    if problems:
        raise SystemExit(
            "David cannot start — the environment is incomplete.\n\n"
            + "\n".join(problems)
            + "\n\nSet them in the environment file the server starts David with and "
              "restart it — or, on a local run, in your .env file, then "
              "`dotenv run -- python david.py` again."
        )

    for name, purpose in OPTIONAL_ENV.items():
        if not env_or(name):
            logger.warning("%s is not set — %s", name, purpose)


def _is_int(value: str) -> bool:
    try:
        int(value)
    except ValueError:
        return False
    return True
