# Troubleshooting

Organised by what you see. Most problems are a variable or a Notion connection;
`Diag` and `DBs` answer most Notion questions from inside the chat, and David's
log (`docker logs david`, or your host's log view) answers the rest.

## The bot does not answer at all

In order of likelihood:

1. **`OWNER_ID` is not your ID.** David ignores everyone else *silently* — by
   design, so a stranger cannot tell the bot is alive. Check the number with
   [@userinfobot](https://t.me/userinfobot).
2. **David is not running.** Open David's log. If it says
   `David cannot start`, see the next section.
3. **Two copies are running** — a local run and the deployed one, or two
   deployed containers, with the same token. Telegram lets one poll at a time and the log
   shows `Conflict: terminated by other getUpdates request`. Stop one.
4. **The token is wrong** — the log shows an authorization error at startup.
   Copy it again from @BotFather.

## The log says "David cannot start"

The message lists every required variable that is missing or blank, with what
each one is for. Set them all, then redeploy (or re-run `dotenv run -- python
david.py`). See [Configuration](configuration.md).

If instead the log ends in a `ValueError` about converting a string to a number,
a numeric variable — `BUDGET_CEILING`, `ANTHROPIC_MAX_TOKENS` or
`ANTHROPIC_DAILY_BUDGET_USD` — holds something that is not a number. (Blank is
fine; `abc` or `300€` is not.)

## A command fails with a Notion 400

Notion rejects a write that names a column the database does not have, or gives
a column the wrong type of value — and nothing is saved. The error usually says
which column, e.g. `Author is not a property that exists`.

- Compare the database with [Notion schema](notion-schema.md): every column name
  is exact, capitals included.
- `Learn article` failing while `Learn video` works is almost always the missing
  `Author` column in Learn.
- If you renamed a column on purpose, rename its constant in `config.py` too
  ([Customization](customization.md#notion-column-names)).
- `Diag` checks the Expenses columns for you.

## "Notion did not confirm the write … It may have been saved anyway"

Notion was asked to create something — an expense, a book, a page, a quote,
lines in a Manual — and the answer never came back clearly: Notion's gateway
failed (502, 504) or the connection dropped after the request went out. David
does not know whether it was saved, so it does not send it again, because that
is how one expense became two.

Open Notion and look. If it is there, you are done. If it is not, send the
command again. A Manual or Diet section in this state is listed as
half-written: check the lines that reply names.

## Notion says a database does not exist

`Could not find database with ID …` (a 404) means one of two things:

- **The integration is not connected.** Open the template's top page → **•••** →
  **Connections**, and add it ([Setup § 3](setup.md#give-it-access)).
- **The ID is wrong**, or is a page's ID where a database's belongs (or the
  reverse for `LITERATURE_ID`). Send `DBs`: it lists every database David can see
  with its ID.

## Calendar commands say `GOOGLE_CALENDAR_ID` is not set

Set it to your calendar's ID ([Setup § 4](setup.md#4-google-calendar), step 7).
David refuses to run without it — and refuses `primary` — because for a service
account `primary` is its *own* calendar: reminders would be created where nobody
sees them, and `Agenda` would read that empty calendar and call a busy day free.

## Reminders are confirmed but never show up

`GOOGLE_CALENDAR_ID` names a calendar other than the one you are looking at.
Check it against **Settings → your calendar → Integrate calendar → Calendar ID**.

## Calendar commands fail

- **"Not found" or "forbidden"** — the calendar is not shared with the service
  account's email, or is shared without **Make changes to events**.
- **"API has not been used in project … or it is disabled"** — enable the Google
  Calendar API in the service account's project.
- **A JSON error on the first calendar command** —
  `GOOGLE_CREDENTIALS_JSON` was pasted incompletely. It must be the whole file,
  braces included; in a `.env` file, inside single quotes.

## `Learn video` fails

- **`SUPADATA_KEY not set`** — add the key ([Setup § 5](setup.md#5-anthropic-and-supadata)).
- **No transcript** — the video has no captions Supadata can read. Nothing to
  fix on your side.

## A long quote is refused or cut

- **"That passage is … characters"** — a quote cut out of a PDF holds at most
  180,000 characters, about a hundred pages. The Begin text most likely matched
  earlier than you meant, or the End text later; longer markers are less likely
  to match somewhere else. Nothing was saved.
- **"I didn't get that" right after pasting a long quote** — Telegram stops a
  message at 4,096 characters and sends the rest as a second message, which has
  no `Add q` in front. The first part WAS saved, as a quote of its own: delete it
  in Notion, then use the PDF form for that passage.

## A quote went to the wrong book, or its book is "not found"

- **The reply names another book: "added to 'Dune Messiah' (searched for
  'Dune')"** — no book in Letti is titled exactly what you typed, so the quote
  went to the newest title containing it. Move the quote in Notion, and either
  add the missing book (`Add b`) or type its title in full.
- **"I didn't find 'It' in the library" for a book you have** — a name of three
  letters or fewer has to match the whole title. Check the title in Letti for a
  stray character.
- **`Add b`: "Could not add … Notion said: …"** — Notion's own reason follows.
  A 400 is usually a column name or genre option that differs from Letti's; see
  [A command fails with a Notion 400](#a-command-fails-with-a-notion-400).

## Kindle quotes are not arriving

- **The Kindle says "Wrong or missing token"** — the secret in the plugin's
  settings differs from `KINDLE_TOKEN` in David's environment. Copy it again; spaces count.
- **The Kindle cannot reach David** — check, in order: `KINDLE_TOKEN` is set (the
  log says `KINDLE_TOKEN is not set — the Kindle quote endpoint is off` when it is
  not); the tunnel is up and points at David's port
  (`tailscale funnel status`, or your tunnel's own status); the address in the
  plugin starts with `https://`. **Test connection** on the Kindle calls
  `/kindle/ping` and needs nothing from Notion.
- **"could not search your library … It stays queued on the Kindle"** — Notion
  was unreachable. Nothing was written; the Kindle sends it again by itself.
- **"the book is not in your library and creating it failed … Notion said: …"**
  — the highlight stays queued and is sent again later. A 400 that repeats needs
  fixing in Letti: see [A command fails with a Notion 400](#a-command-fails-with-a-notion-400).
- **A book appeared twice in Letti** — its Notion title shares no prefix with the
  EPUB title (say "Il Principe" against "Principe, Il"), so David did not find it
  and created one. Move the quote, delete the new row, and rename one of the two
  so they match.

## A summary or Manual comes back cut short

The reply says the answer was truncated and names `ANTHROPIC_MAX_TOKENS`. Raise
it (the default is `16000`; try `24000`) and run the command again. The cap
counts the thinking Claude does before it answers, not just the answer.

If the reply instead warns that the *source* is too long — "Source is … characters;
summarising the first …" — the source was longer than David reads in one go. That is a
deliberate limit, and the reply is telling you the summary is partial.

## `Learn` or `Implement`: "Claude declined to answer this one"

Claude's safety checks stopped the request. Nothing was saved. The reply names
the category when the API gives one — `cyber`, `bio`, `frontier_llm`,
`reasoning_extraction` or `general_harms` — and `general_harms` can fire on
ordinary material. If running the command again gets the same reply, try a
different source on the same subject, or a shorter excerpt of this one.

## `Learn` or `Implement` is refused: daily budget reached

David's estimate of today's Anthropic spend passed `ANTHROPIC_DAILY_BUDGET_USD`
(default $5). Wait for midnight (Europe/Rome), or raise the variable. Sentences
stop being read as commands too — the reply says "Reading it as a sentence
failed too" and names the budget; typed commands and the menu still work.

## A sentence gets "I didn't get that", or the wrong command

- **"Reading it as a sentence failed too: …"** — the reason follows: the daily
  budget (above), Anthropic unreachable, or no answer within 30 seconds. Type
  the command, or use 📋 Menu.
- **Plain "I didn't get that"** — David could not match the sentence to any
  command. Say what you want more directly ("aggiungi spesa Carrefour 12
  euro"), or type the command.
- **The proposed command is wrong** — tap ❌ No; nothing is written. A question
  (`B`, `Agenda`, `Get`) runs without asking, but it changes nothing.
- **A long message is never read** — over 500 characters is taken for a paste,
  not a request.

## A voice note gets no proposal

- **"Voice notes are not set up"** — `GROQ_API_KEY` is not set in David's environment. See
  [Setup § Groq](setup.md#voice-notes-groq).
- **"That voice note is N seconds"** — the limit is 30 seconds: one command per
  note.
- **"Groq's free-tier limit is reached"** — wait the seconds it names, or type
  the command.
- **"Groq refused the key (401)"** — the key was deleted or mistyped; create a new
  one and replace `GROQ_API_KEY`.
- **"Groq heard nothing"** — the note was silent or too quiet.
- **"Heard" is right but the command is wrong** — tap ❌ No; nothing is written.
  The rest is the same as a [typed sentence](#a-sentence-gets-i-didnt-get-that-or-the-wrong-command).
- **"Something above is still waiting for your answer"** — a numbered list or a
  menu question is open, and only a typed or tapped answer closes it: answer it,
  tap ❌ Cancel, or wait 2 minutes.

## The Android assistant answers "Wrong or missing token", or nothing

- **"David is not reachable"** — the domain in `david_url` is wrong (no slash at
  the end), or the tunnel is down. Open it in a browser:
  `…/kindle/ping` answering anything at all means the server is up.
- **"Wrong or missing token"** — `david_token` on the phone is not
  `ASSISTANT_TOKEN` in David's environment. The Kindle's token does not work here.
- **"David answered 404"** — `ASSISTANT_TOKEN` is not set, so the assistant's
  routes are off; the deploy log says `ASSISTANT_TOKEN is not set`.
- **"That proposal has lapsed"** — a Yes after more than 2 minutes, or after a
  new question. Say it again.
- **"…: that picks from a numbered list, so do it from Telegram"** — on purpose:
  `D e`, `U e`, `Cancel`, `undo`, the menu, `Learn` and `Implement` are
  Telegram-only.
- **The answer is cut off when read aloud** — HTTP Shortcuts reads 400
  characters; the rest is in the dialog and the chat.
- The rest — "I didn't get that", the budget — is the same as for a
  [typed sentence](#a-sentence-gets-i-didnt-get-that-or-the-wrong-command).

## `Implement`: an edit is "ignored", or a section is "unchanged"

Claude asked to change a line David will not touch, and nothing was done for that
edit. Lines with other lines nested under them, and blocks that are not plain text
(callouts, quotes, to-dos), are never rewritten or removed by a merge: David reads
one level of the page, so it cannot see what is nested there. An edit naming a
line that is not in the section, or the same line twice, is ignored too. If every
edit for a section was ignored, the section is listed as unchanged. This is the
same on a Manual and on the Diet page.

On the Diet page, a section listed as unchanged with "not one of the sections
Claude was shown" means Claude named a section it was never given. David only
writes to the sections it showed Claude; run the command again if that section
should have changed too.

Make that change by hand in Notion. To let `Implement` edit a line in future,
move the lines nested under it out of it, or turn the block into a plain bullet.
David's log has one line per section naming each ignored edit and why.

## `Implement`: a section is "Half-written"

The edit stopped part-way, and the section needs a look in Notion:

- **"… of … insertions written, nothing removed"** — Notion failed in the middle
  of adding lines. What landed is on the page; nothing old was removed, so a line
  being replaced is there in both versions. Delete the one you do not want.
- **"every line was written, but … could not be removed and is still on the
  page"** — the new lines are in, and Notion refused to delete the old one, which
  the reply quotes. Delete it by hand. If it is already gone, someone removed it
  in the meantime and there is nothing to do.

Running `Implement` again does not fix either: Claude would see both lines.

## `Implement` says an update is already in progress

Two `Implement` runs into the same area are not allowed at once — the second is
refused rather than merged against a page that is changing under it. Wait for
the first to finish.

## The menu keeps asking the same question, or says it has closed

- **"… would read the name as …"** — the answer holds something its command
  uses to separate parts: ` - ` in a book title or author, ` / ` in a quote's book
  or title, a date inside a reminder's name, a dash in an `Implement` page name.
  Type it without that, or send the whole command typed instead.
- **"That menu has closed"** — a question lapses after 2 minutes. Tap **📋 Menu**
  and start again. A reply typed after it lapsed is an ordinary message, which is
  why it may get "I didn't get that".
- **A command you typed was taken as an answer** — while the menu is asking, the
  next message is the answer, whatever it says. Tap **❌ Cancel** first.
- **No 📋 Menu button under the chat** — send `m` once; the button stays after
  that.

## Scheduled messages never arrive

- **`CHAT_ID`** is not the chat you are reading. For a private chat with the bot
  it equals `OWNER_ID`.
- **You never pressed Start** in the bot's chat. A bot cannot open a
  conversation.
- The Sunday 20:30 **heartbeat** always sends. If even that is missing, David is
  not running.

## The newspaper does not arrive, or a source is missing

- **"Non sono riuscito a preparare il giornale: news_sources.yaml …"** — the file
  has a mistake, and the message lists every one: a section name not among the
  six, a `max` that is not a whole number, a `schedule` that is not `HH:MM`.
  At startup a broken file only moves the morning job to 06:30.
- **"Fonti non raggiunte: Il Post (HTTP 403)"** under the file — that feed refused
  or did not answer; the rest of the paper is built anyway. Run
  `python scripts/check_feeds.py news_sources.yaml` to see each feed's status,
  latest item and categories. (Il Post answers 403 on `/feed/` and works on
  `/feed`, without the slash.)
- **A section says "Nessun articolo oggi"** — its feeds published nothing in the
  last 24 hours (Carbon Brief often does not, and AGI or Il Sole on a weekend), or
  every `auto` item was sorted elsewhere.
- **An article shows only a few lines and "Articolo completo sul sito"** — the page
  was behind a paywall or a consent wall, or gave under 300 characters of text.
- **A changed `schedule` has no effect** — it is read at startup; it takes effect
  on the next deploy.

## Expenses go to last month, or `B` shows the wrong month

Send `Month`. It finds or creates this month's page and says which one it is
using. It also runs by itself every night at 00:05.

## I pushed a change and nothing happened

Send `v`. It answers with the commit David is actually running; if that is not
the commit you pushed, the deploy did not land. The previous version keeps
running when a build fails — the tests run inside the build, so a red commit
fails it — or when no build was started, and David says nothing about it. Check
the deploy's own log on the server: the build output names the failing test.

If `v` itself gets "I didn't get that", the running version is older than the
command.

## `v` says `unknown — … is not set`

David reads the build from variables the image is built with — see
[Configuration](configuration.md#set-by-the-build-not-by-you). On a local run they
do not exist, and `unknown` is the correct answer there. In a container, a
missing one means the image was built without that `--build-arg`: rebuild it as
in [Setup § 6](setup.md#6-deploy-with-docker). Do not set it by hand.

## The automated PR review fails within seconds

For contributors with the review workflow enabled: a review that fails in a few
seconds, with no tokens spent, means the `CLAUDE_CODE_OAUTH_TOKEN` secret has
stopped working. Replace it — see
[Architecture](architecture.md#the-automated-review-on-a-fork).

## The automated PR review is green but left no comment

Then it has told you nothing yet — do not read it as a pass. Open the review job
and read its last step, **Show what the review concluded**: it prints the review's
final message and the tool calls it was refused.

- **"No execution file".** The pull request edits a file under
  `.github/workflows/`: the action skips it, and GitHub shows the skip as a pass
  within seconds. Expected; the tests are the only gate for that pull request.
- **A final message saying the pull request does not need a review, in under a
  minute.** The review's first step decides whether to review at all, and it
  judged the change too small to need one — seen on a pull request that changed
  nine lines of documentation. Nothing is broken and nothing was reviewed; the
  tests are the only gate for that pull request.
- **A final message about waiting for background agents, after about 20
  seconds.** The workflow lost `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`: the review
  started its agents in the background, and the run ended before they reported.
- **A final message that reports findings, and still no comment.** The workflow
  lost `--comment`, or the inline-comment tool in `--allowedTools`.

`tests/test_review_workflow.py` fails if the workflow loses any of those three
settings. Refused tool calls are normal — the first complete review listed 19 —
so read the final message, not the count.

**No review ran on your latest push?** Expected: the review runs once, when the
pull request is opened. Close and reopen the pull request to run it again.

More in [Architecture](architecture.md#the-automated-review-on-a-fork).
