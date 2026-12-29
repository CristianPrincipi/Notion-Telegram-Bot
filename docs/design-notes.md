# Design notes

Why David's code is the way it is. [`CLAUDE.md`](../CLAUDE.md) states the rules
tersely; this page keeps the reasoning, and almost every entry is a bug that
shipped or nearly did. Read the note before changing what a rule protects —
most of these guards look removable until you know what they stopped.

[Architecture](architecture.md) is the overview; this is the detail behind it.

## Layers

```
bot/        Telegram adapters — parse the update, call a service, send what comes back
services/   the work itself — no telegram, no update parameter, reports via callbacks
clients/    the wire: Notion, Google Calendar, Anthropic, Telegram file download
```

Arrows point one way: **bot → services → clients**. A service that imports a handler
is the same tangle `david.py` used to be, spread over more directories, so the
direction is asserted rather than assumed (`tests/test_layering.py`).

### THE RULE, and it is enforced by a test, not by discipline

> Nothing under `services/` may import `telegram`, and no service function may take
> `update` as a parameter.

`tests/test_layering.py` walks the ast of every file under `services/` and fails on an
`import telegram` (including `from telegram.ext …`, and one hidden inside a function),
a parameter named `update`, a direct `reply_text`/`send_message` on any object, an
import of `telegram_text.reply`/`send`, or an import pointing back up the stack. It
carries its own offender rows and a positive control against `david.py`, so it cannot
pass by scanning nothing.

### How progress gets out

A service reports by calling back:

```python
async def run_something(..., *, notify, notify_md=None) -> None
```

`notify(text)` is plain and the only channel a caller must supply — `bot/` passes
`update.message.reply_text`, a test passes a list's `append`, a job passes something
that logs. `notify_md(text)` is the Markdown channel and **defaults to `notify`**. Two
channels because David already had two and the difference is load-bearing: David's own
`*bold*` goes out with `parse_mode` and every interpolated value escaped, while a raw
Notion error or a slice of an uploaded PDF goes out plain precisely because escaping
cannot save it inside a `code span`. `bot/notify.py` is the only place they are bound.

## Conventions

### Fallible functions return `(value, error)`, never a bare `None` and never a raised exception across a module boundary

A lone `None` conflates "this failed" with "there is
nothing here", and the two need opposite handling. That is not hypothetical: `read_diet_tree`
used to discard errors below the top level (`h2_blocks, _ = get_children(...)`), so a
transient read failure made a section look **empty** — which is exactly what makes Claude
decide to populate it, and `apply_updates` then replaced real content with content merged
against nothing. Nothing errored. See `services/implement_diet.py`'s `_children_of_many`.

### An error is never the same value as an empty result

The corollary of the rule
above, and the one that cost the most. `proactive/briefing.py` used to write
`if err or not events: return None`, so a revoked calendar share and a free evening
produced identical output — the reminders stopped and nothing said so. The morning
half was worse: on an error it set `events = []`, and an empty list renders as
"nothing scheduled", so during an outage David stated the day was clear. A missing
message you eventually notice; a confident wrong answer you act on. Every proactive
builder now returns `(text, error)`, and `scheduler._run_job` is the single place
those three states — send / stay silent / report — are told apart.

**Nor is an empty result an error** — the same collapse the other way round.
`search_page_in_db` used to report "nothing matches" as `(None, "No page found
matching 'X'")`. The two callers that CREATE a page when it is missing (the Diet
page, an area's Manual) needed "missing" to fall through, so they discarded the
error — and every transient Notion failure built a second page, skeleton and all,
beside the real one, under a reply that said "First run". It now answers
`(page, None)` / `(None, None)` / `(None, error)`, and **a create-if-missing
caller refuses on an error, never reads it as missing** (`tests/test_lookup_outcomes.py`).

### Everything sent with Markdown goes through `telegram_text`

Legacy Markdown has
no literal asterisk, so one stray `*` in a Notion category, a Claude-written
heading, or a slice of an uploaded PDF made Telegram reject the whole message —
after the Notion write had already succeeded, so it looked like David ignoring you.
`escape_md` at the interpolation site (a sender cannot tell David's own `*bold*`
from data), plus a retry without `parse_mode` on `BadRequest` for whatever escape
gets forgotten. Enforced by an ast-based test.

### The three error reporters are exempt from that, deliberately

`david.notify_error`, `david.on_error` and `proactive.scheduler._report_error` send
plain text unconditionally. They interpolate an exception into a `code span`, where
Markdown v1 ignores backslash escapes — escaping cannot save them, so the reporters
used to fail on exactly the ugly Notion errors they existed to report. Do not
"fix" them back into Markdown; each carries a comment saying so.

`v` is the fourth, for the same reason from another side: it interpolates a commit
subject, and this repo's subjects are full of backticks, asterisks and underscores.
There the rule is not a comment — `services.version.run_version` has no `notify_md`
parameter at all, and a test asserts the signature.

### A budget belongs to whatever consumes it, and there is one of it

The article
extractor returned `text[:12000]`; the summariser accepted `text[:100000]`. Two
independent numbers describing one budget, so every article over ~12k chars was
summarised from its first eighth — silently, and indistinguishably from a full
summary in both the reply and the Notion page. You find out from a thin Manual
entry months later, with no way to tell which entries were affected.

`config.SUMMARY_INPUT_CHARS` is now the only number, and `run_learn` is the only
place text is cut — **for every content type**, since a 3-hour transcript and a
400-page PDF reach the same cap an article does. Two consequences worth keeping:

- **Extractors must return the text WHOLE.** An extractor that pre-truncated to
  the budget would leave the truncation undetectable at its own boundary — a
  source of exactly the budget and one cut down to it are the same string.
- **It says so in the reply.** A partial summary you are told about is a
  different object from one you discover later. `summarize_with_claude` keeps the
  same cap as a backstop, and that copy is deliberately NOT the primary: if it
  ever fires, it fires silently.

### Implement had the same bug, five times over, and it is fixed the same way

`route_sections`, `merge_sections` and `build_manual` each sliced
`source_text[:60000]`, and the two Diet builders sliced `summary_text[:50000]` —
five anonymous literals, three numbers, no relation to any constant and nothing
in the reply. So a long Learn page merged into a Manual from its first 60k
characters and the run reported a clean success.

`config.MANUAL_SOURCE_CHARS` and `config.DIET_SUMMARY_CHARS` are now the only
numbers, `services.implement.fit_to_budget` is the only implementation of the cut
(the Diet path imports it rather than copying it, so there is one wording of the
warning), and `run_implement` / `run_implement_diet` are the only places it is
applied. Three things to keep:

- **The prompt builders must not re-slice.** Same reason extractors must not, and
  with a nastier consequence: a builder capping at the number the caller already
  cut to is a **no-op that no end-to-end test can see**. That was verified by
  putting `[:50000]` back into the Diet merge, watching the entire file stay
  green, and writing the test that catches it —
  `test_the_prompt_builders_do_not_cut_again`, in both test files, which drives
  the builders with text the caller never cut. It is the only test that can see a
  second cap; the boundary tests cannot, and their docstrings say so.
- **The SECTION half of those prompts is deliberately uncapped**, and clipping it
  would be worse than the bug this fixed. Hard Rule 3 sends a section whole or
  not at all, and the merge's reply *replaces* the section — so a section clipped
  on the way in comes back short on the way out, and the tail is deleted from
  Notion. A ceiling there would have to refuse the run, not clip the input.
- **The cut runs before `is_unverified_source`**, so the predicate reads exactly
  the string the model gets. That is safe in one direction only: the marker is
  the FIRST block Learn writes, so a head-slice always keeps it. Asserted in both
  test files, because it is a property of two modules agreeing — were the marker
  ever moved down the page, truncation would silently disarm the additions-only
  rule on precisely the long recollections that need it.

### A create is sent once

`notion_request` used to retry every call on a 5xx and on any network error, read
timeouts included. For a read that costs nothing. For a create it is a duplicate: a 502
is the gateway giving up, not Notion refusing, and a timed-out or dropped answer says
nothing about whether the request was acted on. So an `Add e` that Notion saved before
its 502 was sent again, up to three times — two or three rows for one expense — and the
same for a book, a Learn page, a Manual, an appended quote or a Manual's new lines.

A create is now sent again only when Notion provably did nothing with it: a **429**
(Notion says so), or a connection that **was never made** — a connect timeout, a
refused connection, a failed DNS lookup (`_never_arrived`). Anything else raises
`UnsureWrite`, whose message says the write may have been saved and to check Notion
before trying again. Failing out loud was chosen over the duplicate: a missing expense
is noticed when you check, a duplicated one is noticed in the budget, if ever.

- **Which calls are creates is decided in one place,** `notion_client.creates`, from
  the method and the path — not by each caller passing a flag a new call site could
  forget. A POST creates unless it is a database query or a search; a PATCH to a
  block's `children` appends. Property updates, archive/restore and deletes set a value,
  and setting it twice changes nothing, so they keep their retries. A POST nobody
  listed counts as a create.
- **An unconfirmed append is partial** (`Written.unsure`): it may be on the page, so
  every caller already warns that a re-run may append a second copy — a quote says
  "may be on the page", a Manual section is half-written, and the Kindle does not keep
  the highlight queued. An unconfirmed book create from the Kindle stays retryable:
  the resend finds the book first (find-or-create), so it adds the quote rather than
  a second book.
- **`Add e` says what went wrong.** `add_Expenses` returned a bare bool, so every
  failure — a validation error, an outage, a missing month page — read "Could not
  connect to Notion. Check your API keys". It returns `(ok, error)` now, and the reply
  is the error.

### A partial write is a third outcome, not a failure

Notion caps an append at
100 blocks and has no transaction across the batches, so batch 3 of 5 failing
leaves batches 1 and 2 on the page — permanently, since deleting them would be a
second write that can fail the same way. Every caller used to report that as a
flat failure: `add_Quote` returned a bare `False` while two fifths of the quote
sat in the book, and `create_page` handed back the new page's id *together with*
the append error, which `if not page_id` cannot see — so a Learn page holding its
first 100 blocks came back as `✅ Saved to Notion!`.

The reason it matters is what you do next. Told it failed, you re-run, and the
part that already landed is appended a second time. So `append_children` returns
`Written` — a **list subclass**, because every caller already reads that value as
the blocks that were created, and a NamedTuple would have broken each of them at a
different call site — carrying `batches_done` / `batches_total`, and every caller
prints the tally plus the warning that a re-run duplicates. `implement`'s
`apply_section_updates` gained a third bucket for the same reason: a half-written
section is neither applied nor "unchanged", and it was being filed under the
latter, next to a heading that said so. The Diet path gained it with edit
operations, when one section became several appends that can fail part-way.

A DELETE that fails is the same state from the other side, and it was invisible:
`delete_block` was best-effort — no status check, every exception swallowed — so
after a replace whose delete Notion refused, the old line sat beside its replacement
while the reply said "~1 sharpened". It returns `(ok, error)` now; the delete
callbacks return the failures and keep going, and `edit_ops.write_edit` files the
section as half-written, quoting each line still on the page. A refused delete is
reported, never retried or guessed at: a block someone archived by hand in the
meantime is gone either way, and the reply saying "could not be removed" costs one
look at the page.

### A source with no source says so, in the page body

`Learn book X` summarises
from Claude's recollection — nothing is fetched, nothing is read — and the result
was filed next to pages built from a real transcript with nothing to tell them
apart. It then flows into a Manual through `Implement`, where even the fact that
it came from a `Learn book` command is gone.

`config.UNVERIFIED_MARKER` is stamped as a red callout at the top of those pages,
and it is **a sentence in the body rather than a property** for three reasons that
are all the same reason: it is visible in Notion without opening a panel, it
survives `blocks_to_text`, and therefore it is already inside the text `Implement`
sends to the merge call. Detecting it costs no extra read. One predicate
(`config.is_unverified_source`) serves the writer and the reader, because two `in`
checks in two modules is how a marker gets reworded in one of them and silently
stops being detected in the other.

### A recollection carries no quotes

The summary schema asked every type for "verbatim quotes worth preserving" — including
`Learn book`, where nothing was read, so a verbatim quote could only come from
memory. A sentence the author never wrote, set in a quote block, is the most
convincing kind of invention on the page: it looks like the one thing that was
checked. Since the move to structured output (see "One model name, one client") the
schema is a guarantee, so the fix is a schema, not a prompt rule:
`_RECALL_SUMMARY_SCHEMA` is the summary schema without `quotes`, and the API cannot
return a field a closed object does not declare. `build_notion_blocks` also renders no
quote block on a recollection's page, whatever the summary holds. **Two guards**, for
the same reason as the Sources ledger's below: each one alone is undone by a change
that looks reasonable by itself — one summary schema for every type again, or a
builder that renders whatever it is handed. Both are asserted in
`tests/test_unverified_sources.py`. Pages written before this keep their quotes, and
still carry the red warning that says they may be fabricated.

### The Manual keeps a ledger, and it is the one section a merge cannot touch

`📚 Sources` used to be written on the first run and never again, so a Manual
recorded nothing about what had been merged into it since. It is now appended to
on every run — title, whether the source was unverified, and the date — and it is
the only place an unverified source's provenance survives, because a marker inside
a section does NOT: every line of a section a source touches goes back through the
model on the next run, which may replace or remove it at its discretion.

Kept unwritable by **two independent guards**, and they are independent because
each one alone is undoable by a change that looks reasonable on its own:
`routable_sections` keeps it out of what the router is SHOWN (an inline
`[s.path for s in sections]` at the call site puts it back), and
`apply_section_updates` refuses a Sources path however it was arrived at (a model
can name a section it was never offered). Both are asserted in
`tests/test_implement_sections.py`.

### A merge edits lines; it never rewrites a section

The merge used to return each affected section's FULL content, and the writer
replaced every block in it. A line Claude kept word for word was still deleted and
written back as plain text, so it lost its bold label, its links, and every line
nested under it — and `get_children` reads one level, so those nested lines had never
been sent to Claude at all. Content disappeared that the model never saw.

Now Claude is shown each section as numbered lines (`edit_ops.number_lines`, from the
read taken before anything is written) and answers with operations: `add` after `[n]`
(0 = the top), `replace [n]`, `remove [n]`, each with a short `why`. Merging two lines that
say the same thing is a pair, `replace` one and `remove` the other, so every operation
still touches exactly one line. A line no operation names is never written to.

- **FIXED lines.** A block with children, or one that is not a paragraph, bullet or
  numbered item, is shown as `(fixed)` and can only be added after. Replacing it would
  delete what is nested under it, unseen. The prompt says so; `plan_edits` refuses it
  anyway.
- **Bad operations are ignored, out loud.** A missing line, a fixed line, or a line
  named by two replace/remove operations (they contradict each other; keeping the
  line loses nothing). The reply counts them and the log names each one.
- **One section, one edit, however many entries name it.** Claude can name a section
  in two entries of its answer. Planned one entry at a time, each was checked against
  the same numbered lines on its own, so "named twice" held only inside an entry: two
  replaces of one line wrote it twice, a remove in one entry ran before an add anchored
  on that line in the next, and a new step named twice got two headings.
  `edit_ops.merge_by_section` folds them into one list of operations first, keyed by
  the section each path resolves to (found by the #68 review; fixed 2026-11-19).
- **Hard Rule 2 per section.** One append per anchor line, the replacement first so the
  order survives the delete; deletes only after every append in the section landed,
  from the pre-write index. A failure after the first append is `partial`: nothing was
  removed, so a line being replaced is there twice. So is a delete that fails after
  every append landed (see "A partial write is a third outcome").
- **A replacement keeps its line's type** (a numbered step stays numbered) **and a
  leading bold label** when the new text starts with it. Other formatting belonged to
  the old text and goes with it.
- **The reply is the diff:** per section `+N added · ~N sharpened · −N removed`, and
  every replaced or removed line quoted with Claude's reason, because the page no longer
  shows them. Additions are counted only, because the page shows them. Nothing bounds
  how many lines that is, so `bot/implement.py` splits the Markdown channel.

**One home, two callers.** `services/edit_ops.py` numbers, checks, writes and reports;
the flat Manual and the Diet page each keep their prompt, schema, and where a section's
lines live. The writer is handed the caller's `append_children` and delete function, so
the writes still go through the caller's module. The Diet page differs in three ways:

- **Line 0 is the END of a Diet section.** Its lines are a toggle heading's CHILDREN, and
  Notion (API `2022-06-28`) can insert a child only after another child or at the end,
  never above the first. A flat-page section's lines are siblings of its heading, so 0
  anchors on the heading there. Each prompt says which.
- **One read.** `read_section_contents` returns the routed sections' numbered lines, and
  the writer uses them. `apply_updates` used to read each section again at write time —
  a wasted request inside the lock, and with numbers it would have been a second
  numbering.
- **Only a section Claude was shown can be written.** `apply_updates` used to resolve
  Claude's paths against the whole page, so a merge that named a section it had never
  been sent replaced that section's content with lines written against nothing (Hard
  Rule 3). It is now limited to the routed sections, whose lines were read.

The Diet merge also returned a `conflicts` list, printed as ⚖️ lines. It was dropped
(2026-11-05): every replace or remove now carries its own why, quoted in the reply
next to the line it changed.

### An unverified source may add to a Manual; it may not rewrite one

`edit_ops.hold_back_rewrites` passes an unverified merge's `add` operations and holds back
every other one, named in the reply by the line it would have changed. Held back is a
fourth outcome in the reply, next to edited / skipped / partial, because "David
refused" and "Notion failed" need different next steps.

It used to compare the merge's full rewrite of a section with the lines already there,
and refuse the WHOLE section, additions included, unless every line survived verbatim.
A model copying twenty lines word for word eventually rewords one, so the safe
direction cost real content. With edit operations nothing has to be copied: an add
cannot touch an existing line, so only an edit that asked to change one is held back.

Be precise about what this buys, in the code and in any PR describing it:

- **Enforced:** no line already in the Manual is replaced or removed on the authority
  of a recollection. Deterministic — it reads the kind of each operation.
- **Prompt-only:** `_UNVERIFIED_MERGE_RULE` asks the model to use `add` only. It keeps
  the held-back list short; it is not what makes the rule true.
- **The Diet page too, since 2026-11-05.** It used to warn in the plan and then let a
  recollection rewrite anything on the page. With edit operations the same filter cost
  nothing to apply, so it does; its prompt carries its own add-only hint.
- **Not checked by anything:** whether an ADDED line is true. That is the ledger's
  job, and the ledger is a trail, not a verdict. An addition can also sit next to a
  line it contradicts: the rule keeps the old line, not the page consistent.

### Learn asks whether it has seen this URL before, and asks Notion, not itself

The same link twice — which is what you send after a timeout — made a second page
and paid for a second summarisation, and the two near-identical titles are exactly
what `search_page_in_db`'s `contains` filter cannot choose between afterwards. The
check runs **before the fetch and before Claude**, so a duplicate costs one query.

Two properties of it are load-bearing:

- **Normalisation answers one question** — would these two strings have fetched
  the same bytes. So scheme, host case, `www.`, default ports, `utm_*` and the
  named trackers, the fragment and a trailing slash fold away, while the remaining
  query is **sorted rather than dropped**: `?v=abc` and `?v=def` are two videos.
  Anything a site might route on (`page`, `id`, YouTube's `t`) stays out of the
  tracking list, because collapsing two real sources into one is the worse error.
- **It degrades rather than blocks, out loud.** The `Source URL` property is not
  created by David and may not exist; absent, the check *and* the write are
  skipped and said, because writing a property Notion does not know is a 400 on
  the page CREATE — which would turn "you have not added the column" into "Learn
  does not work". A check that ERRORS is reported and the run continues, naming
  the duplicate it could not rule out. Refusing the command is the worse failure
  when the safeguard is optional; that asymmetry is the opposite of
  `title_property`'s, and it is deliberate — there, guessing produces a *wrong
  answer*, here, refusing costs you the command.

### A book lookup prefers the exact title, and the reply names the row

`find_Book_Page` asks Notion for every Letti title CONTAINING the search, newest
first, and used to take the first row whatever it was. With "Dune" and a later
"Dune Messiah" in the library, `Add q Dune / …` and a Kindle highlight from Dune
were saved in Dune Messiah; a Kindle book titled "It" went to any title with "it"
in it. And the reply named the SEARCH — "Quote added to 'Dune'!" — so nothing
showed where the quote had actually gone.

Now a title equal to the search wins (`same_title`: case and runs of spaces folded,
punctuation and accents not); failing that, the newest title containing it, but
only for a search of at least `MIN_CONTAINS_CHARS` (4) — the same floor the Kindle
already used for a main title tried alone. The fallback stays because a Letti row
often carries more than you type ("Dune (Fanucci)"). The lookup returns a `Book`
with the row's own title, and every reply goes through `landed_on`, which adds
`(searched for '…')` when the two differ. That line is the backstop: an append is
not a destructive command, so Hard Rule 4's "refuse and ask" was not worth a
prompt on every quote, but a quote that went somewhere unexpected has to say so.

### Notion is asked what its columns are called

`search_page_in_db` filtered on a
hard-coded `{"property": "Name"}`. Notion answers a 400 when the title column is
named anything else, and that 400 came back as `"No page found matching 'X'"` — an
error about your data, for a bug in this line, while `get_page_title` twenty lines
away had always resolved the title property properly. `notion_client.title_property`
now discovers it, cached per database.

That cache is **populated only on success and read before any network call**, which
is the whole reason refusing is safe: a database read once keeps working through a
later outage, and only one never read successfully fails. On failure the lookup is
REFUSED and names the schema read — never widened back to `"Name"`, because guessing
would restore exactly the misleading error it removes, *intermittently*, which is
harder to diagnose than a bug that happens every time.

### Every Notion name has one home: `config.py`'s NOTION SCHEMA

Column names and
the titles of pages David finds by name (`Manual`, `Diet`) are declared there, **per
database** even where two agree — Books and Learn both say `"Name"`, and renaming one
must not rename the other. Only writes name a title column; reads discover it (above).
There used to be fifteen names and three constants, and one of those three,
`IMPLEMENTED_PROPERTY`, sat in `proactive/` where its writers in `services/` could not
import it — so all three spelled it out. `tests/test_notion_schema.py` refuses a quoted
name in a payload, filter, schema table, property read or page lookup anywhere else.

### Notion database IDs are `{AREA}_ID` in the environment

`get_area_db_id` derives the
name (`"Brain"` → `BRAIN_ID`), so adding an area means adding an env var, not code.

### Article extraction is a ladder, and the rungs are declared dependencies

trafilatura scores the DOM for content density, so navigation, cookie banners and
footers do not reach the summariser; BS4's `get_text()` cannot do that, because to
it every string in the document is equally text. BS4 remains the fallback, and
`MIN_ARTICLE_CHARS` guards the case `is None` cannot: trafilatura's failure mode on
an odd layout is a *fragment* — a caption, a standfirst — that looks like success.

`import trafilatura` is at module scope and **unguarded, on purpose**. This path
used to open with `from newspaper import Article` inside a `try/except ImportError`
while newspaper was not in `requirements.txt`, so the import failed on every call,
the bare except swallowed it, and BS4 did the work every time — a branch documenting
extraction quality nothing was delivering. A guarded import converts a build failure
(loud, at deploy, fixable) into a permanent silent downgrade. Which parser won is
logged for the same reason.

lxml was the original objection and no longer is: it ships manylinux wheels. Before
touching either pin, re-run the check in `requirements.txt`'s comment —
`--only-binary=:all:` against `manylinux_2_17_x86_64` fails if anything in the tree
needs a compiler, which is the Docker build failing on your laptop instead of on
the server.

### All secrets come from environment variables

`config.validate()` runs first in
`__main__` and raises `SystemExit` listing *every* problem at once — a misconfigured deploy
costs one fix, not one redeploy per variable. Add a var to `REQUIRED_ENV`/`OPTIONAL_ENV`,
a row to `docs/configuration.md` and a line to `.env.example` when you introduce one.

### No secret in a log line or a reply

Coming from environment variables keeps a secret out of the repository; it does not keep
it out of the log. The bot token is part of every Telegram URL —
`https://api.telegram.org/bot<TOKEN>/getUpdates`, and `/file/bot<TOKEN>/…` for an
uploaded file — and two libraries print URLs:

- **httpx**, python-telegram-bot's transport, logs every request with its full URL at
  INFO. INFO is David's default level, so the token was in the Railway log on every
  poll, readable by anyone who could read the log, for as long as the log is kept.
- **urllib3**, under requests, logs each request's path at DEBUG, and the `Learn pdf` /
  `Add q` download's path is the token again.

`setup_logging` caps both at WARNING, never below `LOG_LEVEL` (a record meets only its
own logger's level, so a flat WARNING would let their warnings through
`LOG_LEVEL=ERROR`). Their request lines added nothing David's own lines do not say.

The same URL reached the chat: requests quotes it in its exceptions, and the download
error was sent as it was. `telegram_files.redact_token` cuts the token out and keeps
the rest of the URL, which still says which request failed. PTB's own network errors
were checked and carry no URL.

### A blank variable is an unset one, and `config.env_or` is the only reader with a default

`os.environ.get(name, default)` falls back only when the key is ABSENT, so
a `.env` line `BUDGET_CEILING=` or a Railway variable created empty reached
`float("")` and killed David at import, before `validate()` — which already treated
the same blank as unset — could say anything. `tests/test_config_validate.py` refuses
a two-argument `os.environ.get` / `os.getenv` anywhere else.

### One model name, one client

`config.ANTHROPIC_MODEL` is the only place the model
is named, and `clients.anthropic_client.complete_json` is the only way to reach the API. A
feature module owns its system prompt and its JSON Schema; it does not own retry,
truncation handling, or token accounting.

The move from Claude Sonnet 4.5 (retiring 2026-11-30) to Sonnet 5.5 showed why the
one client matters: the new model broke the call itself, twice, and both fixes
landed in one function.

- **The answer is structured output, not a forced tool call.** Sonnet 4.5 had no
  structured output, so the schema went in as a tool the model was forced to call.
  Sonnet 5.5 answers a forced `tool_choice` with a 400. The schema now goes in
  `output_config.format`, and the API enforces it — which also means the API
  checks the schema, and refuses one it cannot enforce: an object without
  `additionalProperties: false`, a `maxLength`, a `minimum`. Not one of the six
  schemas David had met that, because the tool path accepted anything. That is a
  400 on every call, invisible offline, so `tests/test_claude_schemas.py` finds
  every schema from its `complete_json` call site and checks it.
- **Effort is named, always.** Sonnet 5.5 thinks before it answers, `disabled` is a
  400, and its default effort is `high`. Thinking is billed as output, the
  expensive half, so swapping the model alone would have made a cheaper model cost
  more. `ANTHROPIC_EFFORT` (`medium`) and `ANTHROPIC_ROUTE_EFFORT` (`low`) are
  starting points from Anthropic's guidance, not a measurement of David's traffic;
  a call site names one of them, never a literal (scanned, like the output cap).
  Thinking also counts toward `max_tokens`, so the caps doubled: 16000 and 4096.
- **The answer is read by block type.** With thinking on, the first block can be
  an empty `thinking` block. Reading `content[0]` would find nothing.
- **No refusal fallback.** The `fallbacks` beta retries a declined request on
  another model, but on Sonnet 5.5 only for two categories (`cyber`,
  `frontier_llm`), neither likely for a summary. Declined (2026-11-05) to keep the
  client off a beta API; a refusal is reported with its category instead.
- **The cost rates move with the model, tested.** They were a comment's promise;
  `PUBLISHED_RATES` in `tests/test_anthropic_client.py` now fails until the rates
  in `config.py` match the configured model.

### Async discipline

Every synchronous call — `requests`, Notion, Anthropic, pypdf,
Google Calendar — runs via `asyncio.to_thread`. PTB runs updates on one event loop, so a
blocking call in an `async def` freezes the whole bot: a 300-second Anthropic read took
David down for five minutes. Keep those functions **synchronous** so they stay directly
testable; the handler does the offloading. Long *reads* also get an `asyncio.wait_for` cap
from `config.py` — **writes do not**, because `wait_for` cancels the awaiting coroutine but
cannot cancel the worker thread, so timing out a write reports failure while it is still in
flight. Notion writes are bounded by `notion_request`'s timeout and bounded retries instead.

### The calendar is named, never defaulted

`GOOGLE_CALENDAR_ID` used to default to `primary`, and to a service account
`primary` is its own calendar — real, writable, and visible to no human. A deploy
that set the key and not the ID booked every `Remind` there and confirmed it,
`Agenda` read that empty calendar back and called a busy day free, and the
heartbeat's probe passed. It now has no default, and `calendar_client._get_service`
refuses an unset or `primary` ID — after the cached-service read and before a
service is built, so a cached service always means a valid ID. It refuses in the
CLIENT, not in `validate()`: the calendar is optional, and a startup refusal would
take expenses and Learn down with it. `tests/test_calendar_target.py`.

### No clock read without a timezone

`clients/anthropic_client._today()` read `date.today()` — the host clock, UTC on
Railway — so the daily Anthropic budget turned over at 01:00 or 02:00 Rome time,
long after the same bug had been fixed for expense dates at that one call site.
`now_local()` is the project clock, and `tests/test_data_integrity.py` now refuses
`date.today()`, `datetime.today()`, `datetime.utcnow()` and a bare `datetime.now()`
anywhere in production code: fixing the class, not the line.

### Every channel composes; only the router runs

The button menu was the first way to reach David that is not a typed message, and
two more are planned (a sentence turned into a command, a voice note). Each could
have called handlers itself; each would then have needed its own copy of the
checks a typed command passes — the OWNER_ID gate, the numbered list a
destructive command prints, the router tests — and a copy is a check that drifts.

So a channel produces TEXT, and only the router turns text into a handler call:
the menu writes `Add e Carrefour 2.20 f` out of three answers and hands it to
`david.run_composed`, which routes it through `COMMANDS` like anything typed.
The menu cannot do anything a typed command cannot, and the reply shows the
command it built, so it teaches the syntax it saves.

Building text from parts has one trap: a part can hold its command's separator.
"Dune - Part One" as a book's title arrives as the book "Dune" by "Part One";
`Remind Meet td 12 tr - 10` books "Meet", today at 12:00, though every part of it
was fine on its own. So there are three checks, from the narrowest up: each part
is refused if it holds the separator its command cuts at; where a service cuts
the text itself (`Remind`, `Get`, `Implement`), the finished text is read back
with that service's own pattern and a part that comes back different is asked
again; and `run_composed` refuses text that does not fullmatch the command named
with the groups named. The last is the one that cannot be forgotten by a new
flow, and the first two are what make its refusal rare and its message specific.

The menu uses reply-keyboard buttons, whose tap is an ordinary text message
through the owner-only handler. Inline buttons send callback queries, which PTB's
filters do not cover: the OWNER_ID gate would have become an `if` in handler code.

Its open question lives in `pending_choice`'s one slot, for the reason the slot
is one: a numbered list and a menu question open at once would make `2` mean
either. While a question is open the next message is its answer, whatever it
says — an expense can be called "B" — and it lapses after the list's two minutes,
because the last answer of `Cancel` is a delete.

### A sentence is read last, and a write read from one waits for ✅ Yes

A model reads "ho speso 12 euro da Carrefour" better than any pattern, and it is
also the one part of David that can be wrong in a way nothing else catches: it
can hear an amount that was not said. So it is fenced on every side.

It comes LAST — after an open prompt, the registry and a late menu tap — so a typed
command never costs a call or waits on one, and the router's behaviour for
everything it already understood is unchanged. It only WRITES a command; the bot
layer checks that the text fullmatches exactly one command (zero or two is "I
didn't get that", never the nearest guess), and `run_composed` runs it like a
typed message, so a `D e` read from a sentence still lists its matches.

Whether it runs at once is `Command.read_only`. A wrong reading of `B` or
`Agenda` costs one look and shows itself in the `▶️` line; a wrong reading of
`Add e` is a wrong row. So a write waits for ✅ Yes, and the read-only set is
named in a test, because adding a writing command to it would run that command
unconfirmed. `read_only` defaults to False, so a new command is confirmed until
someone decides otherwise.

The confirmation is a yes-or-no. A new command typed instead of an answer is a
new command: the proposal is dropped (said so) and the message read as itself,
through `pending_choice.NOT_AN_ANSWER`. Swallowing it as a "no" would lose it;
reading it as a "yes" would be a guess about a write.

A clarifying question is the other way round: it takes ANY reply, as the menu's
open question does, because its answers are parts of a command and parts are
often command words. It first handed back a reply that fullmatched a command, and
the review of #77 found the cost: "Which genre?" answered `h` (History) opened the
help, `m` (Manga) the menu, and the book was lost. The reply now goes to the model
with the sentence and the question, and the model is told a one-letter reply is a
shortcut and only a complete request replaces the earlier one.

The daily guard prices every call at its own model's rates. Before this it priced
every call at the main model's, which was right while there was one model; a
Haiku call would have counted twenty times its cost and refused `Learn` on money
never spent. A model with no rates is not called at all — a call the guard
cannot count is one it cannot stop.

### A voice note is a sentence that is always confirmed

A voice note is transcribed (Groq's Whisper: Claude takes no audio) and then read
exactly like a typed sentence — the same interpreter, the same exactly-one-command
check, the same `run_composed`. Two things are stricter, because the words were
HEARD and a typed sentence's were not.

Even a read waits for ✅ Yes. A typed "cosa ho domani?" that becomes `Agenda tr`
is safe to run at once: the only doubt is the model's, and the `▶️` line shows
it. A spoken one has a second doubt underneath — "domani" heard as "lunedì" — and
the "🎙️ Heard" line shown before anything runs is the only place to catch it.

It never goes to the registry or a numbered list, even when the transcript is
word for word a command. That would make Whisper's guess a typed command: "D e
Carrefour 2" for "D e Carrefour", or "due" heard as `2` while `D e` is waiting
for a number — the second row deleted on a mishearing. The one prompt it may
answer is the interpreter's own question ("How much?"), because that answer is
read by the model with the sentence and then confirmed.

The review of #78 found the two ways the first version broke that. A voice note
went past an open prompt it did not answer, and its proposal overwrote the one
slot: a menu question closed by something other than ❌ Cancel, 📋 Menu or its
expiry, a numbered list dropped. Now a voice note meeting a list or a menu
question is refused before the download and the prompt is left alone; an open
✅ Yes is still replaced, as a typed message replaces it. And `always_confirm`
lived only for the call: a voice note that raised a question, answered by
typing, ran a read unconfirmed. The question record carries it now.

The 30-second limit and the key check run before the download: a command is a
sentence, and neither a long note nor a missing key can end in one, so neither
spends the free tier's audio allowance or a Telegram download.

### The Android assistant is a sentence with no chat on the other end

The phone sends text — it listens itself, through the keyboard's dictation,
because HTTP Shortcuts has no speech input — so the assistant is the plain-
sentence path again: the same interpreter, the exactly-one-command check,
`run_composed`, a read at once and a write only after a yes. What changes is that
there is no chat to fall back on, and three rules follow from that.

Some commands are refused, by name, with the reason said aloud. A destructive
command finds its rows and, when more than one matches, shows a numbered list
and waits for a number — a list read aloud and answered by voice is exactly the
mishearing Hard Rule 4 exists to stop. `undo` undoes what was done in the chat.
The menu is buttons. `Learn` and `Implement` answer minutes later, in the chat.
The allowed set is named in a test, so a new command is a decision.

What runs is mirrored to the chat. The handlers answer through
`update.message.reply_text`; the assistant hands them a stand-in
(`bot/chat_target.py`) whose replies go to the chat AND are kept as speech, so
the chat stays the one record of what David did. The stand-in carries its own
`user_data`: nothing the assistant runs can answer or close a prompt open in the
chat.

It holds the chat's lock. PTB hands David one update at a time, which is the
ordering guarantee (`Add e` then `B`); an HTTP request is outside that queue and
would interleave with a chat message at every await. A dispatch lock taken by
every chat message and every assistant run gives the assistant the same
one-at-a-time. Its pending write lives in memory for two minutes — a redeploy
loses a question, never a write.

The review of #79 found three ways the first version broke this. It read the
sentence with its own copy of the gate and the exactly-one check, and kept its
pending write in a slot of its own: it now calls `sentences.read`, the reading
the chat and voice notes use (so a bare `2` costs no Claude call there either),
and parks in pending_choice's slot in its own `user_data`. Its stand-in sent
replies with `bot.send_message`, so a reply whose Markdown the chat rejected was
spoken but never shown: it now goes through `telegram_text.send` and its
plain-text retry. And the "🗣️ From the assistant" header was sent before the
lock, so it could land between a chat command's replies: it is inside now.

### Free, or a few cents a month

David is a personal bot with one user, and a hobby tool should not grow a running
bill. Cristian set the rule on 2026-11-20, when the menu, voice notes and a voice
assistant were planned: everything David uses — an outside API, a model, a phone
app — is free or costs a few cents a month at most. So voice transcription uses
Groq's free tier, the Android side uses HTTP Shortcuts rather than a paid app, and
a Claude call that does not need Sonnet (turning a sentence into a command) uses
the cheapest model that does the job. Every PR states its estimated monthly cost,
so the rule is checked when the cost is decided, not when the bill arrives.

### The newspaper is built without a model, and read without trusting the page

Asked for on 2026-11-23 with one constraint: no LLM and no paid API. So the
"three stories of the day" are not chosen by judgement but counted — how many
distinct publishers ran a story, plus one if ANSA's top-news feed carries it —
and every article is extracted by trafilatura, not summarised. Three things the
first real build showed, each now in the code:

- **ANSA's top-news feed republishes ANSA's own items.** Every ANSA article on it
  scored 1 source + 1 bonus = 2, the same as a story two publishers ran, and on
  recency alone the 08:00 market openings beat a story ANSA and Il Post both
  covered at 06:44. A tie now goes to the group with more distinct sources first,
  then the newest.
- **The per-source `max` hid the overlap.** The seventh ANSA Mondo item was often
  the one BBC ran too. Stories are grouped over every classified item of the day;
  only one with an article IN the paper can lead, and it leads with that one.
- **A consent wall is 300+ characters.** ANSA answered some fetches with its
  "Consentless" subscription offer, which trafilatura extracted whole as the
  article. `WALL_MARKERS` sends those to the feed summary, like a paywall.

`/giornale` is the one slash command. The text handler drops every `/command`
(`~filters.COMMAND`), so it has its own exactly-matching handler that dispatches
like any text — the registry, the router tests and the owner filter apply as to
`Giornale`.

### Shipping goes through the Documentation contract

The docs drifted every time they were left to memory. The hand-written help
advertised `Learn recipe`, which `run_learn` rejects, and never mentioned `Learn
podcast`; the README's environment table and the startup error described the same
variables in two texts that were supposed to be one; a workflow comment shipped
naming a cause that was false. None of it failed a test, because nothing read the
docs.

So the contract in `CLAUDE.md` names, for each kind of change, the docs it must
update in the same PR, and `/ship-feature` applies it: it classifies the diff row by
row, shows the table — "not needed" always with a reason, because a row skipped
silently is a doc that drifts — updates what applies, and only then opens the PR.
It never merges: merging deploys, and that decision stays with a person.

The skill is the first line and `tests/test_docs_sync.py` the second, because a
procedure can be skipped and a test cannot. Wherever a doc copies a list the code
owns — the environment variables, the Notion names, the scheduled jobs, the
command names, the link targets — a test compares the two in both directions, and
each check is proved able to fail by deleting an entry from the real doc in memory.
What the tests cannot see (whether a sentence is still true) stays the skill's job.

### `main` is protected, its owner included

A push to `main` deploys, and a failed deploy is silent, so CI on the pull request
is the only warning before a broken router reaches Telegram. Until 2026-10-03 that
was a habit and not a rule: nothing stopped a merge on a red or still-running check,
or a push straight to `main`. The docs tests above bind only if the check they run
in does.

So `main` carries a branch protection rule: a pull request, up to date with `main`,
with the `test` check green — the check tied to GitHub Actions, so nothing else can
report it.

- **Admins are included.** The owner is the only person who merges, so a rule that
  exempts admins binds nobody here.
- **Up to date**, because CI on a pull request tests the merge with `main` as it was
  when the run started; a merge in between lands a combination nobody tested.
- **No approval is required.** A solo owner cannot approve their own pull request.
- **`claude-review` is not required.** It skips on a pull request that edits a
  workflow and dies with its token, and a required check that fails for reasons
  outside the diff teaches you to override it.

It was not tested by pushing to `main`: had the rule failed, the test itself would
have deployed. It was watched on the first pull request under it instead — blocked
while `test` ran, mergeable once it was green.

### The review's answer is its comment

For two months a green `claude-review` was read as "reviewed, nothing found". The
workflow ran 53 times, 50 of them green, and the repository held no inline comment,
no pull-request review and no bot comment from any of them. Three things were
missing, and each alone was enough:

- **`--comment`.** The review plugin posts nothing unless its prompt carries it: it
  prints what it found to the terminal, which in Actions is the job log, where the
  action hides it.
- **The inline-comment tool in `--allowedTools`.** The action installs the server
  that posts a finding only when `claude_args` names its tool.
- **`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`.** The review starts its first agents in
  the background and ends its turn; the action stops reading at Claude's first
  result message, so the run was over before the agents reported. Only the 12
  most recent reviews had their logs read — the 11 that ran on pull requests #37
  to #49 (the two that edited the workflow were skipped), and the first review of
  the pull request that added this note. 5 of the 12 went that way: about 20
  seconds, no Opus agent, green. The other 7 were the runs where the model
  happened to wait inside its turn. The earlier runs were not examined.

The check was green because the job finished. Those 11 pull requests were merged
on "review green, no comments": for 4 of them nothing had been reviewed, and for
the other 7 — as for every run before them, whatever it did — nothing found could
have been posted. The twelfth run already had `--comment`, and stopped the same
way. It is the calendar's bug in another place — silence read as an answer, like
an empty agenda read as a free day.

It took three pull requests, and their order is the lesson. The first added
`--comment` and the tool, both read from the plugin and from the action's source at
the pinned SHA before shipping; `--comment` alone, the first idea, would have
posted "No issues found" on a clean pull request and had no tool to post a finding
with. The next review was still silent, and the log hid why. So the second added
no fix at all, only a step that prints the run's final message and the tool calls
it was refused — not the transcript, which can carry any tool's output into a
public log. It printed "Both background agents are running; I'll wait for their
completion notifications", and the third fix was chosen from that sentence instead
of guessed. The token that was mistaken for a broken release, the day before, was
the same lesson learned the expensive way: when a failing run hides its error, get
the error first.

So the rule reads the comment, not the check, and the step stays: a review that
leaves no comment has reported nothing, and the step says how it ended.
`tests/test_review_workflow.py` holds the workflow to all three settings.

Two things the first complete review taught. Refused tool calls are not the
signal: it was refused 19 and posted its finding anyway. And a finding is a claim
to check, not an edit to apply: its one comment flagged a line that was indeed
stale, for a reason that was false, with a suggested wording that was wrong too.
The two reviews after it were simply right, both about this note's own counts.

The last of those took 30 minutes, where the others took 6 to 9, and nothing was
limiting it: a review that hung would have run for GitHub's default six hours. So
the job has a `timeout-minutes` of 45 — above the slowest review that was worth
waiting for, and the test refuses a limit at or below it. A job it stops shows as
cancelled, which is loud; the failure worth fearing was always the quiet one.

And it runs once per pull request, when it is opened. While 5 reviews in 12 were
ending in twenty seconds, a review on every push was cheap by accident; once every
review ran in full, the pull request that verified the fix was reviewed three
times in an hour, each one drawing on the Claude subscription the token belongs
to. The plugin's own stop — "Claude has already commented on this PR" — did not
fire for any of them, so the limit is the trigger, not the prompt: `synchronize`
is gone, and closing and reopening a pull request is the deliberate way to ask
for another review. The cost is that a fix pushed after the review is read by
nobody but the tests.

One of the plugin's stops does fire. Its first step ends the run if "The pull
request does not need code review (e.g. automated PR, trivial change that is
obviously correct)". The 1.1.0 release — nine lines across the changelog and this
file — went that way: green in 52 seconds, three turns, no comment. Nothing had to
be guessed, because the step added for the background agents printed the final
message, and the message said it. So this is a third way to be green and silent,
beside a workflow edit and a lost setting, and the only one that is the review
working as written. The judgement is a model's, not a threshold: a five-file
documentation pull request was reviewed three times. The rule already covered the
1.1.0 release's skip — no comment, nothing reported — and the tests were that
release's only gate.

### A rebuild installs the versions that were tested, and no others

`requirements.txt` gives floors, so every rebuild without a cached layer asked PyPI for the
newest release of the whole tree. The build runs the tests, but tests do not notice a
compromised release, and it would run beside every secret David has: Notion, Telegram,
Anthropic, Google (security audit, 2026-12-23). The floors had already let an untested
major version in once — the note on `anthropic` in `requirements.txt`.

`constraints.txt` fixes every package, direct or not, and `-c` applies it in the
Dockerfile, in CI and in the docs' commands. The floors stay: they say what David needs,
the constraints say what was tested. The cost is that security fixes no longer arrive by
themselves: updating the file is a PR of its own, and its header has the command. A package
missing from the file would be installed unpinned and in silence, so the list is always the
whole `pip freeze`, never edited by hand. `.github/workflows/audit.yml` makes up for the fixes
that no longer arrive: on the 1st of each month `pip-audit` reads the list and the run fails if
a pinned version has a known vulnerability. It only warns; it never updates anything.

### `v` answers from the running process, never from the repository

`Agenda` and `Cancel` merged, passed CI, and were missing from the running bot for
three days: Railway's last deploy predated the merge, and the merges after it
produced no deployment at all. A failed deploy was already known to be silent;
what was missing was a way to notice. Finding out took a local run, a start-up
smoke test and thirty deployment records read through the GitHub API. David knew
the answer the whole time and could not say it.

So `v` reports the commit, branch, subject and deployment from the variables
Railway injects into the container it actually started. A committed `VERSION`
file, or one written by a build step, records what the SOURCE says, which was
never in doubt — the two had drifted three days apart. Three decisions follow from
that, and `services/version.py` argues each at length:

- **A missing value is named, never guessed.** `unknown — GIT_COMMIT_SHA is not set`,
  with no placeholder that could pass for a commit. An unknown build that renders
  like a known one is the bug this command exists to end.
- **The four build names are outside `REQUIRED_ENV` / `OPTIONAL_ENV`.** That
  contract is what the owner sets, and `config.validate()` warns about what is
  unset — it would tell every local run to set a variable the build owns.
  `docs/configuration.md` documents them outside the two tested tables.
- **Uptime is there because a commit alone cannot tell a fresh deploy from a
  restart of the same build,** and it comes from `now_local()`.

The command was written in August 2026, in a pull request that was closed
unmerged, and ported unchanged in October.

**Off Railway, November 2026.** David moved to a Docker container on the owner's
home server, and the four names became the build's own: `GIT_COMMIT_SHA`,
`GIT_BRANCH`, `GIT_COMMIT_MESSAGE`, `DEPLOY_ID`, passed as `--build-arg`s by the
deploy from the commit it checked out and turned into `ENV` by the `Dockerfile`.
That is still the process's answer, not the repository's: the values live in the
image that is running, stamped by the build that made it, and a container from
an older image reports the older commit. The names now exist in two places, so
`tests/test_version.py` reads the `Dockerfile` and fails if one of them stops
being stamped — the drift that would make `v` say `unknown` in production while
every other test stayed green.

The same move put **the tests inside the build**: the `Dockerfile`'s `test` stage
runs ruff and pytest, and the final stage copies a marker out of it, so a red
commit produces no image and cannot replace a running one. CI on the pull request
remains the gate before the merge; the build is the gate before the deploy.

## Dates and times

The grammar `Remind` and `Agenda` share. The rules themselves are in
[`.claude/rules/dates-and-times.md`](../.claude/rules/dates-and-times.md); the
user-facing version is in [Features](features.md#dates-and-times).

### `Remind` never guesses which moment you meant

The command takes a date and a
time, and the accepted forms are:

| Date | |
| --- | --- |
| `12.06` | that day this year, subject to the rollover rule below |
| `12.06.2027` | that year, taken at face value — past or not |
| `td` / `today` | today, provided the time has not already passed |
| `tr` / `tomorrow` | the day after today |

| Time | |
| --- | --- |
| `14.30` | 24-hour |
| `10` | a bare hour, meaning o'clock |

The ` - ` between them is optional, so `Remind Dentist tr 10` and
`Remind Dentist 12.06 - 14.30` are both whole commands. `reminder.REMIND_PATTERN`
decides which TOKENS are legal; `clients.calendar_client.parse_date_time` decides what they
MEAN. Keep that split — a shorthand resolved in the regex is a date rule nothing
can unit-test.

### The day shorthands are a matched PAIR, and they are two letters on purpose

There used to be one, `t`, and it meant tomorrow: a single letter for one of two
adjacent days, with no room for today beside it and nothing in the letter to say
which of the two it had picked. `td` and `tr` cost one keystroke and remove the
class. Neither is a prefix of the other, and the long forms stay because a
shorthand nobody remembers is worse than none.

Six things are refused rather than resolved, and each one is a bug that already
shipped or nearly did:

- **A bare `DD.MM` inside the last 24 hours** (`PAST_GRACE`). The old rule rolled
  ANY past datetime to next year, so at 10:00 a reminder for 09:00 today was
  booked for next August and confirmed as though it were fine. Beyond a day past,
  `12.06` in December still obviously means next June, so that still rolls.
- **`td` naming a time already gone.** The one thing the pair can do that `t`
  could not — tomorrow is a future day by construction. A past event pings
  nothing: Google's alerts are 1 day and 1 hour before, both gone, and the morning
  poll ran at 07:30, so booking it is a silent no-op confirmed as "Reminder set!".
  `PAST_GRACE` deliberately does NOT reach this path — it exists because a bare
  `DD.MM` is ambiguous between this year and next, and `td` answers that outright.
  The refusal offers both readings (`tr` for tomorrow, or the date spelled out
  with its year to record something that happened) rather than picking one.
- **A bare `t`.** It meant tomorrow and now names neither day, so it is refused BY
  NAME rather than dropped from the grammar — dropping it gives the generic usage
  message, which does not say what changed. What it must never do is keep working:
  `t` sits one letter from both replacements, so any silent reading is a coin flip
  between two adjacent days. The refusal names BOTH, because naming only `tr`
  ("it used to mean tomorrow") nudges toward one of them at the exact moment David
  has no idea which was meant.
- **Local times that are not one real instant.** `localize()` defaults to
  `is_dst=False`, which silently shifted the hour skipped at the start of summer
  time and silently picked one of the two at the end. `is_dst=None` raises, and
  both are reported with the hour to avoid. On the spring-forward day `td 02.30`
  is both nonexistent and past; the DST check runs FIRST, because that message
  says the hour cannot be booked on any day while "already past" would send you to
  try the same time tomorrow, where it exists.
- **A shorthand running into the next token.** It otherwise matches the leading
  letters of any word starting the same way and the rest becomes the TIME:
  `Remind Bus td4 to town 10` parsed as "Bus", today, 04:00 — wrong name AND wrong
  time. A lookahead requires the token to end where the word does, which costs
  `td10` and is worth it.
- **A run-together time.** `1030` would match its first two digits and book 10:00.

Every one of those guards was verified by REMOVING it and watching a named test go
red. A lookahead that guards nothing is worse than none, because it reads like
protection.

### `REMIND_PATTERN`'s alternation order is legibility, not protection, and it says so in the file

It lists the tokens longest-first, which reads like the thing
keeping `t` from claiming the head of `today` — and it is not. Reversing it leaves
every token resolving to the same day, because the lookahead after the date group
makes the order irrelevant. It was written as a guard, failed the revert check,
and is now labelled. Do not re-promote it to one.

The confirmation is the backstop for all of it: it names the weekday and the full
date (`Friday 07 August 2026 at 10:00`), plus a line of its own when the year is
not the current one. A terse shorthand is safe to type precisely because the reply
is not terse.

### `Agenda` takes the same tokens and reads two of them differently, on purpose

`clients.calendar_client.parse_day` is a second entry point beside
`parse_date_time`, not a flag on it, because two of the refusals above exist for
a reason that does not survive the trip to a read:

- **A bare `DD.MM` is taken at face value, in the current year, past or not.** No
  rollover. `Remind` rolls a comfortably-past date to next year because a
  reminder in the past never pings; "what did I have on 12.06?" is an ordinary
  question, and answering it with next June's empty day is a wrong answer that
  looks exactly like a right one.
- **`td` naming a past time cannot arise**, because no time is named.

What makes the permissive reading safe is the same thing that makes `Remind`'s
shorthands safe: **the reply names the day in full** (`Friday 12 June 2026`), so
a wrong reading is visible in the answer instead of discoverable later. Deleting
that line is what would make `parse_day` a guess. `t` is still refused by name,
in both parsers, and both refusals name BOTH replacements.

And `Agenda`'s three outcomes are three messages — a failed read, an empty day
and a full one. `[]` renders as "nothing scheduled", so a single fall-through on
the error branch restores the affirmative false statement the briefings were
rewritten to remove. That is asserted directly
(`test_the_three_outcomes_are_three_different_messages`).

## Hard rules

### 1. Notion is the single source of truth

No local mirror, no local database, no cached copy treated as authoritative. The container's
filesystem is ephemeral — anything written locally dies with the container. Caches for
performance are fine *if deleting them is harmless*, and the safest place for one is
**memory**: `services/month.py` holds the resolved page for the life of the process and a fresh
container just asks Notion again, at a cost of two API calls.

`services/month.py` used to persist that cache to `.month_state.json`, and removing it is
instructive. The saving was negligible on a platform that deletes the file every deploy —
but the file had quietly become load-bearing, because while it existed the fallback path
behind it was never reached, and that path handed back a stale `MONTH_ID` **without asking
Notion at all**. A cache whose absence changes behaviour is not a cache. If you add one,
the no-cache path is the one to get right first.

### 2. Never delete before the replacement is committed

Notion has no transactions, so **ordering is the only safety mechanism available**. The
pattern, in this order, every time:

1. snapshot the existing block IDs
2. append the new content
3. on error, **return early** — nothing has been deleted, the old content is intact
4. only on success, delete the snapshotted IDs — from the *snapshot*, never from a re-read
   after appending, which would delete the new content too

Reference implementations: `services/implement.py`'s `apply_section_updates` (Manual
sections) and `services/implement_diet.py`'s `apply_updates` (Diet sections). Clear-then-append meant a 502 or a Railway
restart between the two left the page **permanently empty**, with no transaction to roll
back and no second copy anywhere. The page briefly showing old-then-new content is the
accepted cost of never showing neither. Locked down by `tests/test_safe_writes.py`.

### 3. Never send a section the source did not touch

Everything sent to the model can come back reworded. Implement used to send
the **whole** Manual and rebuild the page from the reply, so untouched sections drifted
a paraphrase at a time, and a Manual over 40k characters had its tail silently dropped
from the prompt (`manual_text[:40000]`) and therefore from the rebuilt page.

So both Implement paths are sectioned: index by heading, a cheap routing call over
section NAMES, a merge over only the affected sections, and a write back to only those.
**The only guarantee that a section is unchanged is that it was never sent.** Locked
down by `tests/test_implement_sections.py`.

### 4. A destructive command never guesses which row it meant

`U e` and `D e` are find-then-mutate over a `contains` filter, and they used to act
on `results[0]`. **Notion documents no ordering for query results**, so with two
Coffees on the page the row that was archived was arbitrary — and the reply said
"deleted successfully" either way. No exception, a 200 from Notion, a confident
confirmation, and a missing row discoverable only by opening Notion.

Three independent guards, and they are independent on purpose — each one alone
still leaves a way to hit the wrong row:

1. **`sorts=CREATED_DESC` on every lookup that reads `results[0]`**
   (`clients/notion_client.py`'s `CREATED_DESC`). This does not make "first" *correct*, it makes
   it *defined* — the same row on two identical calls. Applies to
   `find_expense_matches`, `find_Book_Page` and `search_page_in_db`.
2. **Expense lookups are scoped to the current month.** If the month cannot be
   resolved the lookup is REFUSED, never widened: falling back to an unscoped
   search restores exactly the reach the filter removes, at the moment David is
   least sure of its own state.
3. **More than one match writes nothing** and asks, via `expense_safety`. The
   pending list lives in `context.user_data` and expires after 2 minutes, so a
   stray `2` cannot answer a prompt from an hour ago.

Then **every destructive write records its own reversal** before reporting success,
and `undo` applies it. The update snapshot must come from the page object the
LOOKUP returned — re-reading after the PATCH records the new amount as the old one,
producing an undo that changes nothing and says it worked.

**`Cancel` is the third destructive command and carries the same four guards**,
with the nouns changed: `orderBy="startTime"` for defined ordering, a window of
`config.CANCEL_SEARCH_DAYS` for scope (**refused, never widened**, on a failed
read), a numbered list on more than one match, and a reversal snapshotted from
the event the lookup returned. Two things about it are genuinely different and
both are in the code:

- **The undo RE-CREATES rather than un-deletes**, because Google has no
  reversible archive. So the snapshot-before-write rule is not merely correct
  here, it is the only order that can exist — after `events.delete` there is
  nothing left to read. The confirmation says "re-created" and says the event is
  new, because the ID does not come back and neither does anything Google keys to
  it (guest replies above all). Do not reword that into "restored".
- **Matching is on the event TITLE only**, in Python, not through the Calendar
  API's `q`. That parameter is a full-text search over description, location and
  attendees, so `Cancel Gym` would have matched an unrelated event whose
  description mentions the gym. A destructive command that matches on prose is a
  destructive command that surprises you.

**There is ONE pending slot and ONE undo slot across every destructive command,
not one per feature** (`pending_choice.py`). `expense_safety.remember_pending`
already argued the case *within* expenses: David prints one list at a time, so
the only list a bare number can sensibly answer is the last one printed. That
argument does not stop at the feature boundary — two slots would allow a live
expense list and a live event list at the same instant, with `2` meaning
whichever prompt you had scrolled to. `undo` likewise reverses the last
destructive thing David did, not the last destructive *expense*; `bot/undo.py`
holds the kind → service table and `david.SELECTION_HANDLERS` the kind → handler
one.

The lookup runs **inside** the expense lock, not just the write. Splitting
find-from-mutate into two functions made it possible to lock only the second half,
which reads as safe — no two writes overlap — while leaving both queries free to
resolve to the same row. Locked down by `tests/test_expense_safety.py` and
`tests/test_concurrency.py::test_no_two_expense_cycles_are_ever_in_flight_together`.

### 5. Concurrency is deliberately narrow

`concurrent_updates` is **off**. Do not enable it; `tests/test_async_io.py` fails if you do.
Responsiveness is bought per-command instead: only the long commands (`Learn`, `Implement`,
`Giornale`, both PDF uploads) go through `bot.tasks.run_detached`. Everything else runs inline, strictly
ordered — which is what makes `Add e Carrefour 5` followed by `B` always report the new
total. **Locks do not give that back**: they stop two cycles interleaving, they do not decide
which runs first. That is why the decision is per-command and not a global switch.

Before widening concurrency, every find-then-mutate cycle must be locked *and verified by a
test that drives two real handlers concurrently* (`tests/test_concurrency.py`). Current
locks — always keyed on a **database** ID, never a page ID, because a page ID is not known
until the lookup the lock has to cover:

| Cycle | Key | On contention |
| --- | --- | --- |
| Implement → area Manual | `area_db_id` | refused |
| Implement → Diet page | `DIET_ID` | refused |
| `U e` / `D e` (lookup **and** write) | `EXPENSES_ID` | queues |
| A number answering an ambiguous `U e` / `D e` | `EXPENSES_ID` | queues |
| `Remind` | `CALENDAR_ID` | queues |
| `Cancel` (lookup **and** delete) | `CALENDAR_ID` | queues |
| A number answering an ambiguous `Cancel`, and its `undo` | `CALENDAR_ID` | queues |
| Kindle quote: find **or create** the book, then append | `LETTI_ID` | queues |

The ambiguous path releases the lock while it waits for your number — holding it
across a reply would stall every expense write for as long as you took to answer,
and the selection writes by page ID, so it has no lookup left to protect. Same on
the calendar side, for the same reason.

`Cancel` and `Remind` share `CALENDAR_ID` deliberately rather than by accident:
`Remind`'s conflict check running while an event is mid-delete would see an event
that is about to stop existing. Serialising them costs nothing — both take about
a second — and it is exactly what one key per DATABASE buys.

`services/month.py` uses a `threading.RLock`, not `page_lock`: its cycle is reached from worker
threads, and an `asyncio.Lock` between two threads acquires without ever blocking.

**The Kindle endpoint is the one place concurrency was widened, and only for itself.**
A highlight arriving over HTTP (`bot/kindle_http.py`) is handled in the same event loop
as the poller, so it can interleave with a Telegram command — `concurrent_updates`
itself stays off. The cycle it adds is find-**or-create**: two highlights from a book
not yet in Letti, close together, would both miss the lookup and create the book twice.
So the whole of it — the retry check, the lookup, the create, the append — runs under
`page_lock(LETTI_ID)`; `test_two_quotes_from_a_new_book_create_it_once` fails without
it. `Add b` and `Add q` take no lock: `Add b` never looks anything up, and `Add q`
only appends to a book it found, so neither can race the Kindle into a second row.

**Why HTTP at all.** A bot cannot send a message to another bot, and the Kindle has no
Telegram client. The KOReader plugin the Kindle used before ("Send to Bot") relayed
every highlight through a third-party server to reach Telegram. A direct endpoint keeps
the path Kindle → David → Notion, gated by `KINDLE_TOKEN` (compared in constant time)
instead of `OWNER_ID`. Without the token nothing listens: a public endpoint without a
secret is not a degraded mode.

**Why a missing book is created, when `Add q` refuses.** `Add q` has you at the
keyboard to fix the title and resend; the Kindle does not, and a refused highlight would
sit in its queue forever. The new row gets the EPUB's title and author and an EMPTY
genre — `add_New_Book(genre=None)` omits the column rather than sending a guess, so the
row never claims a choice you did not make.

**Why the remembered ids live in memory.** The Kindle resends a highlight whose response
it never saw. `services/kindle._saved` maps its id to the result, bounded by
`KINDLE_SEEN_IDS`, and is checked inside the lock so a retry overlapping the first send
waits for it. It is a cache in the hard-rule-1 sense: deleting it (a restart) only
re-opens the case where the response was lost AND David restarted before the retry —
a duplicate quote you can delete, never a lost one. Only successes are remembered, so a
failed send's retry still writes.

## Testing

Fully offline: `tests/conftest.py` installs a fake environment at import time (before any
project module loads — several read `os.environ` at module scope) and `responses` intercepts
HTTP. Nothing reaches Notion, Telegram or Google.

`tests/test_router.py` is the pre-deploy gate: a table of `input → handler → parsed args`
driving the **real** `handle_message`. Which command wins depends on the order of
`david.COMMANDS` and on `fullmatch` vs `match` — invisible when reading one entry, and
exactly what breaks when a command is added in the wrong place. Adding a command means
adding a `Command`, a `SPY_TARGETS` entry, and rows; the registry tests fail until the
table covers it. Rows marked `known_bug` assert current *wrong* behaviour on purpose;
fixing one turns its row red, and the row is updated in the same commit.

`SPY_HOMES` next to that table is not decoration: a spy only works if it is installed on
the module whose namespace the caller resolves the name through AT CALL TIME. A stub on
`david.add_Expenses` stopped doing anything the moment the write moved to
`services/expenses.py`, and would have left the test passing against nothing had the
attribute still existed. When you move a function, move its spy.

**Two tests drive a service without a bot at all**, which is the point of the split:
`conftest.with_update(update)` builds the `notify` pair by calling `bot.notify.for_update`
itself, so a test cannot pass against a binding production does not use — and a test that
does not need an update passes a list's `append` instead.

### A command declares itself once

Pattern, handler, help entry and the `destructive`
flag live on one `Command`; the help message is GENERATED from that list. The
hand-written help had already drifted — it advertised `Learn recipe`, which
`run_learn` rejects as an unknown type, omitted `Learn podcast`, which works, and
never mentioned that `Implement … - Diet` merges into a toggle tree instead of a flat
Manual. Nothing catches that class of error, because nothing runs the help.

Registry order is still precedence — dispatch takes the first pattern that fullmatches —
but it is arranged for reading, since every pattern is anchored on a distinct literal
prefix and no input can satisfy two. That is asserted, not assumed
(`test_no_input_can_be_claimed_by_two_commands`): a new command that overlaps an existing
one turns it red and has to be positioned deliberately.

`tests/test_layering.py` is the architectural gate, in the same family as
`test_telegram_text`'s parse_mode walk, `test_data_integrity`'s weekday scan,
`test_concurrency`'s lock-key scan and `test_notion_schema`'s column-name scan. All five
read the SOURCE, because no runtime assertion can tell a database id from a page id, a
service from a handler, or a column name from a string that merely looks like one. All
five carry a can-this-guard-actually-fail test, because a guard that cannot go red reads like
protection and is not.

### The source scans walk `bot/`, `clients/`, `services/` and `proactive/`, not just the repo root

They used to stop at the root, which meant a file that moved into a package
dropped silently out of the guard while it kept passing green. If you add a package, add
it to those lists.

### A test that listens for a log line names a logger that exists

`test_every_call_logs_its_token_counts` passed in the full suite and failed when
its file ran alone, for two months. It raised the level of the logger
`anthropic_client` and asserted on what was captured — and that had been the
module's logger until the clients moved under `clients/`, where `getLogger(__name__)`
became `clients.anthropic_client`. The test went on raising the level of a logger
nothing wrote to. It stayed green in the full suite because an earlier file imports
`david`, whose logging setup puts the ROOT logger at INFO; alone, the root is at
WARNING and the line is never emitted.

A stale name is silent in exactly the run everybody does, so
`tests/test_observability.py` checks every `logger=` a test names against the
loggers the code creates. Fixing the one line would have left the next moved
module to do the same. After the fix every test file was run alone: all 42 pass.

### A process-lifetime cache needs an autouse fixture that clears it

`notion_client._title_props` lives for the life of the process, which is right in
production and poisonous in a suite: whichever test ran first would satisfy every
later test's schema lookup, so a test asserting the schema IS fetched passes
without it being fetched, and the refusal tests silently depend on file order.
`test_notion_client.forget_title_properties` clears it on the way in *and* out.
`_db_schemas` is the second one, with `test_learn_idempotency.forget_database_schemas`
doing the same job — two caches because merging them would rewrite the most
carefully-reasoned function in `notion_client` to save one GET per process.

### A test double must return the type production returns

`append_children`
hands back `Written`, and a double returning a bare list looks correct and drops
the batch tally — so the caller under test can no longer tell a write that landed
nothing from one that landed half, and the assertions pass either way.
`conftest.written_ok` / `written_nothing` / `written_half` build the real type;
`test_partial_writes` covers each one against the real function too, so the
doubles cannot drift into describing a shape nothing produces.

### A test that only exercises the shape YOUR machine produces guards half a bug

`<title>Post <em>name</em></title>` reaches `_title_from_html` as a tag with
children on CPython 3.12.3 and as one RCDATA string still containing
`<em>name</em>` on 3.12.13 — same beautifulsoup4, different `html.parser`. The
first raises `AttributeError`; the second raises nothing and puts raw markup in
a Notion page title. A fixture parsed from markup tests whichever shape the
runner produces and silently leaves the other unguarded, which is exactly how
that reached CI green from a laptop. `test_the_rcdata_title_shape_is_covered_on_every_machine`
builds the other shape by hand.

### Fixtures that build bulk text must not repeat themselves

The first version of
`test_article_extraction.paragraphs` made a long body by repeating one paragraph
twenty times, and trafilatura — which drops duplicate blocks — extracted 54
characters from it. The "no truncation" assertions failed for a reason that had
nothing to do with truncation, against correct code. Each paragraph is indexed now.

**Every bug fix ships with a test that fails before it and passes after**, asserting against
the shipping code path — a test that rebuilds the logic only proves it agrees with itself.
The six guards in `article-extraction` were each verified by reverting them and watching a
named test go red: `.string.strip()`, the 12k extraction cap, the truncation warning, the
collapsed `except`, the hard-coded `"Name"`, and caching a failed schema read.

## Open questions

Found in the code, not resolved here — do not "fix" these by guessing intent:

- ~~**Unreferenced code:** `DATABASE_ID` in `david.py` — still the only one left, and still
  unexplained, so it stays.~~ Removed in October 2026, by decision rather than by
  guess: nothing read it, nobody could say what it had been for, and a variable kept
  because it is unexplained is one the next person sets on their server for nothing.
  (`implement.clear_page_blocks` was on this list and no longer
  exists; only `clear_page_blocks_by_id` does, and it is live. `reminder.build_today_message` /
  `build_tomorrow_message` were here too and have been deleted — they had zero
  callers and carried a copy of the error/empty collapse that made them look like
  the bug's home. The live copy was in `briefing.py`. `david.headers` — a second
  Notion header dict, superseded by `clients/notion_client.py` and read by nothing — has been
  deleted along with the `NOTION_KEY` that existed only to build it.)
- **What an unverified source may do to a Manual or the Diet page is now bounded, and
  the bound is narrower than it looks.** `edit_ops.hold_back_rewrites` writes only
  its `add` operations, so a recollection can ADD but cannot replace or remove. That
  is deterministic and it is the only part that is enforced. Nothing checks whether an added line is
  TRUE — nothing can — which is what the Sources ledger is for.
  `_UNVERIFIED_MERGE_RULE` in the prompt is a hint that helps the model comply,
  never the guarantee; do not describe it as one. How often it holds an edit back
  is now in the log (`Implement <section>: held back N edit(s) from an
  unverified source`), since the merge stopped asking for whole sections; whether
  those held-back edits are usually corrections worth having is still open.
- **The force gate on `Implement` was considered and declined.** A prompt-level
  refusal (`Implement … - Brain !`) was the obvious symmetry with Learn's token
  and was rejected deliberately: a gate that fires on every book page is a gate
  you stop reading. The plan message is the checkpoint.
- **`Learn book` is not de-duplicated.** It has no URL. The equivalent would be a
  title match against `LETTI_ID`, which is a fuzzy-match decision of its own.
- ~~**The Learn-nudge job does not exist.** Both Implement paths tick an `Implemented`
  checkbox described as feeding it; the checkbox is written and never read.~~
  Resolved: `proactive/learn_nudge.py` reads it weekly (Saturday 10:00) and names the
  pages you saved over `LEARN_NUDGE_STALE_DAYS` ago and never merged. Step 5
  (takeaway of the week) followed, as `proactive/takeaway.py`; Step 7 (tasks) is
  still unbuilt. Two things about the nudge are worth keeping straight:
  - **"Pending" is decided by Notion, in one filter**, not fetched and sieved in
    Python. So the boundary is Notion's `before`, which is strict — a page exactly
    N days old is not yet named — and no test can assert that from the builder's
    output. `test_the_staleness_cutoff_is_now_minus_the_threshold` asserts the
    REQUEST instead, which is where the behaviour lives.
  - **A missing `Implemented` column refuses**, which is the OPPOSITE of the
    `Source URL` asymmetry (see "Learn asks whether it has seen this URL before"
    under Conventions), and deliberately so. There the
    safeguard is optional and refusing costs you the command; here the checkbox
    is the whole feature, so there is nothing to degrade to — listing everything
    is noise and listing nothing is indistinguishable from "you are caught up".
- ~~**`MONTH_ID` is in `REQUIRED_ENV` but `services/month.py` treats it as an optional seed.**~~
  Resolved: it is in `OPTIONAL_ENV` now, which is what the module reading it always
  meant. Unset, the first run resolves the month from Notion by title.
- **`(value, error)` is still not universal**, but the remaining gaps are narrower and
  named:
  - ~~`budget.compute_budget()` returns `dict | None`, collapsing a Notion failure
    into "nothing to report" for `briefing._budget_line` and
    `budget_watch._should_warn`.~~ Resolved: `compute_budget` and `budget` both
    return `(value, error)` and neither returns a bare `None`. There is no third
    state to design around — an empty month is a dict whose total is `0.0`, which
    is exactly what stops the quiet month and the failed read from being the same
    value. All four readers report: the `B` command and the Sunday recap
    interpolate the reason instead of one generic sentence, the pacing warning
    returns `(None, error)` where it used to go silent, and the morning briefing
    says "I could not read your budget" beside the calendar half's equivalent
    line and returns both errors joined. `test_pacing_is_silent_when_notion_is_down`
    was the `known_bug` row asserting the old behaviour and was rewritten in the
    same commit, per the convention above.
  - `calendar_client` returns `[], err` on failure — the failure value IS the
    legitimate empty value, which is the root cause every caller has to work around
    by checking `err` FIRST. Changing it ripples into `find_conflicts`,
    `services.reminder.run_remind` and three test files.
  - `services.reminder.run_remind` discards the `find_conflicts` error into `_`, so a
    calendar read failure is indistinguishable from "the slot is clear". Deliberate
    (a failed check degrades to no warning rather than blocking the reminder) but
    undocumented until now. Named by FUNCTION, not by line: this entry said
    `reminder.py:93` and the line had since moved to 132, which is what a line
    number in a document nobody recompiles is always eventually worth. (The
    function has since been renamed by the M5 split, which a line number would
    have survived and a stale name would not — so the name is worth keeping
    current, and that is a cost the line number does not avoid, only hide.)

### Left by the layering split, deliberately

Each of these was seen while moving code and NOT changed, because that PR was a pure
refactor and a fix hidden inside a move is a fix nobody reviewed.

- ~~**Five modules never got the treatment.** `month.py`, `budget.py`, `pkm.py`,
  `reminder.py` and `notion_ids.py` are still at the root…~~ Resolved: four of
  them are `services/` + `bot/` pairs now, under the layering guard that could
  not see them at the root, and `bot/commands.py` — which existed only to hold
  their one-line delegators — is gone. `budget.py` stays at the root and is not
  an omission: it never took an `update`, so `bot/budget.py` is a real adapter.
  Two things the split produced that are worth knowing:
  - **`_send_long` was two copies of one splitter**, one private to `pkm.py` and
    one to `notion_ids.py`. It is `bot/long_messages.py` now, and WHICH channel
    it wraps is each adapter's decision: `Get` splits the plain channel because a
    retrieved section is arbitrary Notion content, the ID diagnostics split the
    Markdown one because every ID is in a `code span`. Bound as
    `partial(send_long, notify)`, which is itself a notify — so a service still
    calls its channel once with the whole message and never learns it was split.
  - **A `SPY_HOMES` entry is only correct if the spy sits in the namespace the
    caller resolves through at CALL time.** Each of the four was verified by
    bypassing its `handle_*` inside `cmd_*` and watching the router rows go red;
    a stub left on the old module would have kept them green against nothing.
- **`escape_md` drags python-telegram-bot into `services/`.** A service formats its own
  Markdown, which is correct — escaping belongs at the interpolation site — but the
  function lives in `telegram_text.py`, which imports `telegram.error.BadRequest` for the
  senders' fallback. So `services/` transitively needs PTB installed for a regex. The
  guard permits it explicitly. Splitting `escape_md` into a telegram-free module would
  close it and would touch every call site.
- **The PDF parse cap is named after the download.** `services/books.py` bounds
  `extract_quote_from_pdf` with `clients.telegram_files.DOWNLOAD_TIMEOUT_SECONDS`, read
  live off the module so the two stay one value, as they were in `david.py`. It is the
  right duration and the wrong name.
- ~~**`LEARN_ID`, `DIET_ID`, `BRAIN_ID` and `FINANCE_ID` in `david.py` have no reader.**
  They predate the split (each feature module reads its own), and they are left alongside
  `DATABASE_ID` rather than swept up in a refactor that was supposed to move code, not
  delete it.~~ Removed, with a `BRAIN_ID` read in `services/implement.py` that nothing
  used either. The variables themselves are untouched — the feature modules read them.
  Ruff does not flag an unused module-level name, so `tests/test_config_validate.py`
  now refuses a name bound from the environment that no production code reads; run on
  the code as it was, it named exactly these six.
- ~~**`test_async_io.test_a_slow_command_no_longer_freezes_the_bot` can hang the suite
  rather than fail it.** Its watcher coroutine spins on `while not in_flight.is_set()`
  with no timeout, so if the stall it waits for never starts — which is exactly what a
  mis-targeted `monkeypatch` produces — pytest never returns.~~ Resolved: the watcher
  has a deadline (`PATIENCE`) and fails with a message that names the likely cause.
  Checked by aiming the patch at the wrong name: without the deadline the test was
  still running when it was killed at 25 seconds; with it, a red in 7.
- ~~**`tests/test_anthropic_client.py` fails when run alone.**
  `test_every_call_logs_its_token_counts` passes in the full suite and fails as a
  single file — an order dependency, probably the daily-spend state.~~ Resolved, and
  it was neither the spend state nor unrelated to layering: the test listened to the
  logger name the module had before it moved under `clients/`. See "A test that
  listens for a log line names a logger that exists" under Testing.
