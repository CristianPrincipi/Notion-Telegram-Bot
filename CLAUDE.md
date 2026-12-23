# CLAUDE.md

**David** — a single-user Telegram bot that writes to Notion, reads Google Calendar and
summarises with the Anthropic API; one polling worker in a Docker container on the owner's home
server (`Dockerfile`: tests inside the build, then `python david.py`).
`OWNER_ID` gates every update through a PTB filter, so an unauthorized update never
reaches handler code.

This file is the rules. Almost every one is a bug that shipped; the stories are in
[docs/design-notes.md](docs/design-notes.md), under the same headings — read the note
before changing what a rule protects. The overview and the full module map are in
[docs/architecture.md](docs/architecture.md); user docs are in [docs/](docs/).

## Layers

- `bot/` → `services/` → `clients/`, never back. New features get a module; `david.py`
  routes to them and does not absorb them.
- Nothing under `services/` imports `telegram` or takes an `update` parameter
  (`tests/test_layering.py`).
- A service reports through `notify(text)` (plain, required) and `notify_md(text)`
  (Markdown, defaults to `notify`). `bot/notify.py` is the only place they are bound.

## One home each

| Thing | Lives only in |
| --- | --- |
| HTTP to Notion | `clients/notion_client.py` |
| Anthropic calls; the model names, effort levels and rates | `clients/anthropic_client.complete_json`; `config.ANTHROPIC_MODEL`, `ANTHROPIC_EFFORT` / `ANTHROPIC_ROUTE_EFFORT`, the interpreter's `ANTHROPIC_INTERPRET_*`, and `ANTHROPIC_RATES` (one pair per model; an unpriced model is never called). Each feature owns its prompt and schema (structured output's subset, scanned), not retry or token accounting |
| Speech to text (Groq) | `clients/speech_client.transcribe`; `config.TRANSCRIBE_MODEL` / `TRANSCRIBE_LANGUAGE` |
| The HTTP server (Kindle, Android assistant) | `bot/http_server.py` starts it; each route set has its own token (`KINDLE_TOKEN`, `ASSISTANT_TOKEN`) |
| Reading a sentence as a command | `services/interpret.py` writes it; `bot/sentences.read` — the one reading for the chat, voice notes and the assistant — gates it and checks it is exactly one command; each channel confirms a write its own way |
| Google Calendar | `clients/calendar_client.py` |
| The clock | `calendar_client.now_local()`. Never a clock read without a timezone (scanned) |
| Markdown to Telegram | `telegram_text` — `escape_md` at every interpolation site; `reply` / `send` are the only `parse_mode` senders |
| Notion column names, looked-up page titles | `config.py`'s NOTION SCHEMA, per database even where two agree (scanned) |
| Environment variables | `config.REQUIRED_ENV` / `OPTIONAL_ENV`; a default only through `config.env_or` (scanned). The build's own `GIT_COMMIT_SHA` / `GIT_BRANCH` / `GIT_COMMIT_MESSAGE` / `DEPLOY_ID` (Dockerfile `ARG`s) are read in `services/version.py`, outside that contract on purpose |
| Splitting a long reply | `bot/long_messages.py` |
| The pending prompt (a numbered list, or the menu's open question) and the undo record | `pending_choice.py` — ONE of each across every destructive command and the menu |
| Turning text into a handler call | `david.dispatch_text`, for every channel; a BUILT command only through `david.run_composed` |
| The button menu: its flows, checks and keyboards | `bot/menu.py` — composes, never runs |
| Cutting source text to a budget | `run_learn` (`SUMMARY_INPUT_CHARS`); `run_implement` / `run_implement_diet` via `fit_to_budget` |
| Sending scheduled messages | `proactive/scheduler.py`; builders return `(text, error)` and never send |
| The unverified-source marker | `config.UNVERIFIED_MARKER` + `is_unverified_source` |
| Rendering calendar events | `services/agenda.format_events_inline` |
| The daily newspaper (`Giornale`, the 06:30 job): feeds → EPUB, no model and no paid API | `services/newspaper.py` and its `newspaper_*` modules (flat, not a package: several scans walk `services/*.py` only); what it reads, the category map, the keywords and the time live in `news_sources.yaml` — [docs/newspaper.md](docs/newspaper.md) |
| Edit operations on a section's numbered lines: numbering, checking, writing, the additions-only filter, the diff in the reply | `services/edit_ops.py`, for the Manual and the Diet page alike. Each caller keeps its prompt, schema, what line 0 means and the sections it refuses |

## Conventions

- **Fallible functions return `(value, error)`** — never a bare `None`, never an exception across a module boundary.
- **An error is never an empty result.** Check `err` first; an error path never
  renders `[]`, which reads as "nothing scheduled".
- **Nor is an empty result an error.** `search_page_in_db` answers `(page, None)` /
  `(None, None)` / `(None, error)`; a create-if-missing caller refuses on an error and
  never reads it as missing.
- **The three error reporters and `v` send plain text on purpose** — `david.notify_error`,
  `david.on_error`, `proactive.scheduler._report_error`, `run_version`. Never convert them to Markdown.
- **No secret in a log line or a reply.** Every Telegram URL carries the bot token:
  `observability.QUIET_LOGGERS` (`httpx`, `urllib3`) stay at WARNING whatever
  `LOG_LEVEL` says, and an error that can quote a Telegram file URL goes through
  `telegram_files.redact_token`.
- **One budget, one number, one cut.** Extractors return text WHOLE; prompt builders
  never re-slice; the SECTION half of a merge prompt is never clipped (refuse instead);
  the reply says when source text was cut; the cut runs before `is_unverified_source`.
- **A create is sent once.** `notion_request` retries a create (`notion_client.creates`:
  a POST that is not a query or search, a PATCH to `children`) only on a 429 or a
  connection never made; any other failure raises `UnsureWrite`, which says Notion may
  have saved it. An unconfirmed append is `Written.unsure`, and so partial.
- **A partial write is a third outcome.** `append_children` returns `Written` (a list
  with `batches_done` / `batches_total`); callers print the tally and warn that a
  re-run duplicates. A test double returns `Written` too (`conftest.written_*`).
  A failed delete is one too: `delete_block` returns `(ok, error)`, and
  `edit_ops.write_edit` reports the line still on the page as half-written.
- **A merge edits lines; it never rewrites a section** — on a Manual and on the Diet page.
  Claude answers with `add` / `replace` / `remove` on numbered lines
  (`edit_ops.number_lines`, from the one read taken before anything is written); a line no
  operation names is never written to. A block with children, or that is not plain text,
  is FIXED: added after, never replaced or removed. An operation naming a missing, fixed or
  twice-named line is ignored and counted in the reply — twice across the whole answer:
  entries naming one section are merged first (`edit_ops.merge_by_section`). Only a section Claude was shown
  can be written. Line 0 is a section's top on a Manual and its END on Diet (Notion
  cannot insert above a block's first child).
- **A recollection may add to a Manual or the Diet page, never rewrite it.** `Learn book`
  pages carry the marker as their FIRST block; `edit_ops.hold_back_rewrites` passes only
  its `add` operations and holds back every replace and remove, named in the reply as
  their own outcome. Only that check is a guarantee — the prompt rule is a hint; never
  describe it as one.
- **A recollection carries no quotes.** Two independent guards: `_RECALL_SUMMARY_SCHEMA`
  has no `quotes` field (structured output enforces it), and `build_notion_blocks`
  renders none on a `KNOWLEDGE_RECALL_TYPES` page. Keep both.
- **`📚 Sources` is David's ledger.** Appended on every Implement; kept unwritable by
  two independent guards (`routable_sections`, `apply_section_updates`). Keep both.
- **Learn de-duplicates by URL, before the fetch.** Normalisation folds only what cannot
  change the bytes (query kept, sorted). A missing `Source URL` column skips the check
  and the write, out loud; a failed check is reported and the run continues.
- **A book lookup prefers the exact title** (`books.find_Book_Page`: case and spaces
  folded; then the newest title containing it, only for ≥ `MIN_CONTAINS_CHARS`), and
  every reply names the row written to (`books.landed_on`), never the search.
- **Title columns are discovered for reads** (`title_property`: cached only on success,
  refused on failure, never guessed as `"Name"`), and named from `config` for writes.
- **An area is an environment variable:** `get_area_db_id` maps `Brain` → `BRAIN_ID`.
- **Article extraction is trafilatura → BS4** with `MIN_ARTICLE_CHARS`; `import
  trafilatura` stays unguarded; log which parser won. Re-run the manylinux dry-run in
  `requirements.txt` before bumping either pin.
- **The environment is validated first.** `config.validate()` lists every problem in one
  exit. A new variable gets `REQUIRED_ENV` / `OPTIONAL_ENV`, a row in
  `docs/configuration.md` and a line in `.env.example`. A blank variable is unset.
- **Optional features degrade in their own commands, out loud** — never by failing
  startup, never silently (e.g. the calendar refuses an unset `GOOGLE_CALENDAR_ID`).
- **Async:** every synchronous call (requests, Notion, Anthropic, pypdf, Google) runs
  via `asyncio.to_thread`, and those functions stay synchronous. Long reads get an
  `asyncio.wait_for` cap from `config`; writes never do.
- **Every channel composes; only the router runs.** The menu builds the canonical
  command text (`Add e Carrefour 2.20 f`) and never picks a handler;
  `david.run_composed` runs it only if it fullmatches the command named with the
  groups named, else shows it and sends nothing. A part its command would cut
  differently is asked again — a separator in it, or, where a service cuts the
  text itself (`Remind`, `Get`, `Implement`), the service's own pattern reading it
  back (`Flow.reads_back`). While a menu question is open the next message answers
  it, a command word included; only ❌ Cancel, 📋 Menu or the 2-minute expiry close
  it. Reply-keyboard buttons, never inline ones: a callback query bypasses the
  OWNER_ID filter.
- **A sentence is read last, and a write read from one waits for ✅ Yes.** Only a
  message nothing else claimed reaches the interpreter (never a typed command, a
  bare number, or over `INTERPRET_MAX_CHARS`). Its proposal runs only if it
  fullmatches exactly one command; at once only if that command is `read_only`
  (the set is named in a test). Anything but Yes / No drops the proposal and is read
  as itself (`pending_choice.NOT_AN_ANSWER`); a clarifying question, like the menu's,
  takes any reply — `h` is a genre there, not the help. A model failure is reported,
  never a write.
- **A voice note is a sentence that is always confirmed.** `bot/voice.py` shows what
  was heard and calls `understand(always_confirm=True)`: even a read waits for ✅ Yes.
  It never reaches the registry; while a numbered list or a menu question is open
  it is refused and the prompt kept — it answers only the interpreter's own
  clarifying question, whose `Clarifying.always_confirm` keeps ✅ Yes for a typed
  answer. Over `VOICE_MAX_SECONDS`, or with no `GROQ_API_KEY`, nothing is downloaded.
- **The Android assistant is a sentence with no chat on the other end.** A read runs
  at once, a write only on `/assistant/confirm` with the id it was given (pending_choice's
  slot in the assistant's own `user_data`, 2 minutes). `david.ASSISTANT_REFUSED` names what it may not run — destructive
  commands, the menu, `undo`, `Learn`, `Implement` — and a test names what it may.
  What it runs is mirrored to the chat (`bot/chat_target.py`, through
  `telegram_text.send`) — header included — while it holds the dispatch lock.
- **Free, or a few cents a month.** A new outside service, model or app is free or
  costs a few cents a month at most; the PR body states its estimated monthly cost.
  A Claude call that does not need Sonnet uses the cheapest model that works, as a
  named `config` constant.
- **`Remind` / `Agenda` dates** follow
  [.claude/rules/dates-and-times.md](.claude/rules/dates-and-times.md), loaded when you
  touch those files.

## Hard rules

1. **Notion is the single source of truth.** Nothing local is authoritative — the
   container's disk dies with every deploy. A cache must be harmless to delete, preferably in
   memory; get the no-cache path right first.
2. **Never delete before the replacement is committed:** snapshot the block IDs → append
   → on error return → delete from the SNAPSHOT, never from a re-read
   (`apply_section_updates`, `apply_updates`; `tests/test_safe_writes.py`).
3. **Never send a section the source did not touch:** route on section names, merge
   only the affected sections, write only those (`tests/test_implement_sections.py`).
4. **A destructive command never guesses which row it meant.** Defined ordering
   (`CREATED_DESC`, `orderBy="startTime"`); a scope that is refused, never widened (this
   month; `CANCEL_SEARCH_DAYS`); more than one match writes nothing and asks; every write
   records its reversal — snapshotted from the object the LOOKUP returned — before
   reporting success. The lookup runs inside the lock. `Cancel`'s undo RE-CREATES (say
   "re-created", never "restored") and matches the event title only, never the API's `q`.
5. **Concurrency is deliberately narrow.** `concurrent_updates` stays off
   (`tests/test_async_io.py`); only `Learn`, `Implement`, `Giornale` and the PDF uploads go
   through `bot.tasks.run_detached`. Locks key on a DATABASE id, never a page id. Before
   widening, every find-then-mutate cycle needs a lock and a test driving two real
   handlers concurrently (`tests/test_concurrency.py`). `services/month.py` uses a
   `threading.RLock`, because its cycle runs on worker threads.

| Cycle | Lock key | On contention |
| --- | --- | --- |
| Implement → area Manual | `area_db_id` | refused |
| Implement → Diet page | `DIET_ID` | refused |
| `U e` / `D e` (lookup **and** write), and the number answering them | `EXPENSES_ID` | queues |
| `Remind`; `Cancel` (lookup **and** delete), its number and its `undo` | `CALENDAR_ID` | queues |
| Kindle quote: find **or create** the book, then append | `LETTI_ID` | queues |
| A chat message, and an Android assistant run | `david.dispatch_lock()` (per event loop) | queues |

## Testing

```bash
pip install -r requirements-dev.txt -c constraints.txt && ruff check . && pytest
```

- **Every install passes `-c constraints.txt`** (Dockerfile, CI, docs): the exact version of the whole tree. A new
  or bumped dependency updates it in the same PR; its header has the command.
- Offline: `tests/conftest.py` fakes the environment at import; `responses` intercepts HTTP.
- **Every bug fix ships with a test that fails before it and passes after**, against the
  shipping code path. Verify every guard by removing it and watching a named test go red.
- `tests/test_router.py` is the pre-deploy gate. A new command needs a `Command`, a
  `SPY_TARGETS` entry and rows; a `known_bug` row is updated in the commit that fixes it;
  a moved function moves its spy (`SPY_HOMES`); no input may match two commands.
- The help is generated from `david.COMMANDS`; `tests/test_docs_sync.py` checks docs against code ("(tested)" below).
- Source scans (layering, `parse_mode` senders, weekdays, lock keys, Notion names,
  environment reads, clock reads, logger names) walk the root and `bot/`, `clients/`,
  `services/`, `proactive/`. A new package joins all of them. Each scan has a can-it-fail test.
- A process-lifetime cache needs an autouse fixture clearing it (`_title_props`, `_db_schemas`).
- A fixture whose shape depends on the runner builds every shape by hand; bulk-text
  fixtures never repeat a paragraph (trafilatura drops duplicates).

## Deployment

A push to `main` deploys: within five minutes the server rebuilds from `main` (ruff and
pytest run inside the `Dockerfile` build), and a failed build or a container that keeps
dying is silent here — the previous version keeps running (`v` says which). The
`Dockerfile` must keep stamping every name `services/version.py` reads (tested). Branch → `/ship-feature` (contract, CHANGELOG, tests,
PR) → `test` green → merge; never commit to `main` — it is protected, owner included; never loosen that.
The review action is pinned by SHA with a model and answers with a COMMENT — green with
none reported nothing; if it fails in seconds with no tokens spent, replace `CLAUDE_CODE_OAUTH_TOKEN`.

## Documentation contract

| Change | Update in the same PR |
| --- | --- |
| A command added, changed or removed | the Commands table in `docs/features.md` (tested); examples there |
| An environment variable | `config.REQUIRED_ENV` / `OPTIONAL_ENV`, `docs/configuration.md`, `.env.example` (tested) |
| A Notion column, database or looked-up page | `config.py` NOTION SCHEMA, `docs/notion-schema.md` (tested), and the Notion template (say so in the PR) |
| A scheduled job or its time | the scheduled-messages table in `docs/features.md` (tested) |
| A setup step or a new account/service | `docs/setup.md` |
| A new way for setup or a command to fail | `docs/troubleshooting.md` |
| A rule or convention | this file (the rule) and `docs/design-notes.md` (the why) |
| A module added or moved | `docs/architecture.md`'s module map; the "One home" table if it owns something |
| Anything a user would notice | `CHANGELOG.md`, under `[Unreleased]` |

## Open questions

Known and deliberately unresolved: [docs/design-notes.md#open-questions](docs/design-notes.md#open-questions).
Do not "fix" one by guessing intent. When a decision settles one, record it there.

## Implementation Plan Tracking

For any non-trivial task (multi-file changes, new features, refactors, migrations),
maintain a plan file at `PLAN.md` in the project root.

**`PLAN.md` is local-only.** It is in `.gitignore` (with `ROADMAP.md` and
`CLAUDE.local.md`) and is never committed — do not `git add -f` it. So nothing
committed may cite it: a code comment or doc that says "see PLAN.md" points a public
reader at a file they do not have. When a plan settles something the repo needs to
remember, write it where it lives — the code, `docs/design-notes.md`'s Open questions,
or `docs/`.

### Before writing any code
1. Create or update `PLAN.md` with the full list of steps required, grouped under
   milestones.
2. Each step is a checkbox: `- [ ] Step description`.
3. Show me the plan and wait for confirmation before starting.

### Format
~~~
# Plan: <task name>
_Last updated: YYYY-MM-DD_

## Milestone 1: <name>
- [x] Completed step
- [ ] Pending step — <one-line note on approach or blocker>

## Open questions
- ...
~~~

### Rules for keeping it current
- The moment a step is finished, mark it `[x]` before moving to the next one. Never
  batch updates at the end.
- If requirements change, rewrite the affected steps immediately and note what changed
  and why under a `## Changelog` section.
- If you discover a step that wasn't in the plan, add it rather than doing it silently.
- If a step turns out to be unnecessary, strike it through
  (`- [ ] ~~step~~ — dropped: reason`) instead of deleting it.
- Re-read `PLAN.md` at the start of every session so you resume from the correct state.
- Keep steps atomic: each one should be independently verifiable.
