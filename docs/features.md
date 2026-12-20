# Features

Everything David does, from your side of the chat. For how to set it up, see
[Setup](setup.md); for why it is built the way it is, see
[Architecture](architecture.md).

## How to talk to David

A message runs a command only when the **whole message** is that command —
mentioning `B` in the middle of a sentence does nothing. Capitals do not matter,
and neither does whitespace around the message. Send `h` at any time for the
in-chat list.

Editing a message you already sent does **not** run it again, so fixing a typo
never creates a second entry.

### The menu

Don't remember how a command is written? Send `Menu` (or `m`), or tap **📋 Menu**
under the chat. David shows every command as a button; tap one and it asks for
each part in turn — with buttons wherever the answer is a fixed list (category,
genre, today or tomorrow, area) — then runs the command and shows you the one it
built, e.g. `▶️ Add e Carrefour 2.20 f`. The menu only writes the command out for
you: it runs exactly what you could have typed, with the same checks.

- **While David is asking, your next message is the answer** — whatever it says.
  An expense can be called `B`; it does not show your budget. Tap **❌ Cancel**
  to stop, or **📋 Menu** to start again.
- **A question lapses after 2 minutes**, like a numbered list. After that a reply
  is an ordinary message again, and a button tapped late says the menu has
  closed.
- **A part that David would read differently is asked again**, with the reason:
  a book title containing ` - ` (that is what separates title, author and genre),
  a quote title containing ` / `, a reminder name that contains a date, an
  `Implement` page name with a dash. Type the command instead if you need one of
  those.
- `Learn pdf` is not in the menu: a PDF is sent as a file with the command as its
  caption. The diagnostics (`Diag`, `Find`, `DBs`), `Month`, `v` and `h` are not
  in it either.

### Plain sentences

A message that is not a command is read as a sentence: "ho speso 12 euro da
Carrefour", "cosa ho domani?", "ricordami il dentista venerdì alle 15". David
works out which command you mean and writes it out.

- **Anything that writes waits for ✅ Yes.** David shows the command it read —
  `Add e Carrefour 12 f` — and runs it only when you tap ✅ Yes (or type `sì`).
  ❌ No drops it. Typing something else instead drops it too, and that message is
  read on its own.
- **A question runs at once**: `B`, `Agenda`, `Get` and the other commands that
  change nothing. The reply starts with the command David read (`▶️ Agenda tr`),
  so you can see when it misread you.
- **A missing part is asked for.** "Ho fatto la spesa da Carrefour" gets "How
  much?" — your answer is read together with the first message.
- A command run this way passes every check a typed one does: `D e` with
  several matches still lists them and waits for a number.
- Like a numbered list, a ✅ Yes waits **2 minutes**.
- Reading a sentence is a small Claude call (Claude Haiku, a few hundredths of a
  cent) and counts toward `ANTHROPIC_DAILY_BUDGET_USD`. Typed commands, menu
  taps, bare numbers and messages over 500 characters never reach Claude.

### Voice notes

Record a voice note in the chat with David — "ho speso dodici euro da Carrefour",
"cosa ho domani?" — and it is transcribed, then read like a plain sentence:

```
you:    🎤
David:  🎙️ Heard: «Ho speso dodici euro da Carrefour.»
        Did you mean this?
        Add e Carrefour 12 f            [✅ Yes] [❌ No]
```

- **What was heard comes first**, so a misheard word shows before anything runs.
- **Everything waits for ✅ Yes — even a question.** A typed "cosa ho domani?"
  runs at once; a spoken one asks first, because the words were heard, not typed.
- **A voice note never answers a numbered list or a menu question.** While one
  is open, a voice note is not read (David says so) and the list or question
  stays as it was: type or tap the answer. "Due" heard as `2` must not pick row 2.
- It can answer David's own question ("How much?"): the answer is read with the
  first message, then confirmed like everything else — and a question a voice
  note raised still waits for ✅ Yes when you type the answer.
- **One command, at most 30 seconds.** A longer note is refused before it is
  downloaded.
- Transcription is Groq's Whisper, on its free tier (`GROQ_API_KEY`, see
  [Setup](setup.md#voice-notes-groq)); reading the transcript is the same small
  Claude call as a sentence. Without the key a voice note is answered that voice
  notes are not set up, and nothing else changes.

### The Android assistant

Ask David from the phone without opening Telegram: tap a quick-settings tile,
dictate "ho speso 12 euro da Carrefour" or "cosa ho domani?" with the keyboard's
🎤, and hear the answer. A question is answered at once; anything that writes
asks **Yes / No** first; a missing part is asked for. Everything also appears in
the chat. `D e`, `U e`, `Cancel`, `undo`, the menu, `Learn` and `Implement` stay
Telegram-only, and it says so. Needs `ASSISTANT_TOKEN` and the free HTTP Shortcuts
app — the whole setup is in [The Android assistant](assistant-android.md).

## The idea: Learn → Implement → Get

Most of David is bookkeeping — expenses, books, reminders. The part that is not
is a small knowledge system built from three commands:

1. **`Learn`** reads something — a YouTube video, an article, a podcast page, a
   PDF, or a book you name — and saves a structured summary as a page in your
   **Learn** database. Learn is the inbox: everything lands there first.
2. **`Implement`** takes one of those pages and merges what it teaches into the
   **Manual** of an **Area** — Brain, Finance, or any area you add. A Manual is
   one living page per area: a `⚙️ Perfect Process`, its improvements, a
   step-by-step breakdown, and a `📚 Sources` log of everything merged into it.
   Only the sections the new source touches are edited, line by line; the rest
   of the page is left exactly as it was.
3. **`Get`** reads a section back out of a Manual into the chat, when you need it.

Every Saturday David lists the Learn pages you saved over a week ago and never
implemented, and every Sunday it resurfaces one key takeaway from a random Learn
page, so the inbox does not quietly become an archive.

**Diet** is the one area that works differently: instead of a flat Manual it
keeps a structured page — categories, rows inside them, and the evidence behind
each row — and `Implement … - Diet` updates only the rows a source is about,
line by line, with the same reply as a Manual (below).

## Commands

| Command | What it does |
| --- | --- |
| `Menu` | Every command as buttons — see [the menu](#the-menu). `m` and the 📋 Menu button work too |
| `Add e [Name] [Amount] [Category]` | Add an expense. Categories: `s` Shopping, `f` Food, `g` Gift, `h` Health, `t` Travel, `a` Activity, `o` Other (default `f`) |
| `U e [Name] [Amount] [Category]` | Change an expense's amount (and category). **This month only**; several matches → numbered list, reply with a number |
| `D e [Name]` | Delete an expense. Same matching as `U e` |
| `undo` | Reverse the last delete, update or cancelled reminder |
| `B` | This month's budget: spent per category, total, and what is left |
| `Month` | Make sure this month's page exists, and show its ID. Happens by itself on the 1st |
| `Add b [Name] - [Author] - [Genre]` | Add a book. Genres: `s` `h` `m` `p` `a` `ph` |
| `Add q [Book] / [Title] / [Quote]` | Add a quote to a book. The parts are separated by ` / `, not ` - ` |
| `Add q [Book] / [Title] / [Begin] \| [End]` | Cut a quote out of an attached PDF — send the command as the file's caption |
| `Learn video\|article\|podcast\|book\|pdf [source]` | Summarise into Notion. A URL already saved is reported instead of summarised again; end the command with ` !` to re-summarise anyway |
| `Implement [Page] - [Area]` | Merge a Learn page into that area's Manual |
| `Get [Topic] - [Area]` | Read a section of that area's Manual. `Get ? - [Area]` lists every topic |
| `Remind [Name] [Date] - [Time]` | Create a Google Calendar event — see [dates and times](#dates-and-times) |
| `Agenda [Day]` | What is on the calendar. Today if no day is given |
| `Cancel [Name]` | Delete a calendar event in the next 30 days. Several matches → numbered list with their times. `undo` re-creates it |
| `Diag` / `Find [name]` / `DBs` | Notion diagnostics: check the Expenses setup, find any page's ID, list every database David can see |
| `Giornale` | Today's news as an EPUB for the e-reader — see [the daily newspaper](newspaper.md). `/giornale` works too |
| `v` | Which build is running: commit, branch, commit subject, deployment ID and uptime. `version` works too |
| `h` | The in-chat command list. `help` and `aiuto` work too |

### Expenses

```
Add e Coffee 2,50
Add e Groceries 43.10 f
Add e Birthday present 30 g
U e Coffee 3
D e Coffee
B
```

Either decimal separator works (`2,50` or `2.50`), and the amount must be more
than zero. Leave the category out and it is Food; give one David does not know
and it says so instead of guessing. Dates follow Europe/Rome, not the server's
clock, so an expense logged just after midnight lands on the right day.

### Books and quotes

```
Add b Dune - Frank Herbert - a
Add q Dune / Fear / I must not fear. Fear is the mind-killer.
```

**Which book.** A title in Letti equal to the one you typed wins, ignoring
capitals and extra spaces; otherwise the newest title that contains it. A name
of three letters or fewer has to be the whole title, so `It` never lands on
"Little Women". When the book it found is not titled exactly what you typed,
the reply says so:

```
✍️ Quote added to 'Dune Messiah' (searched for 'Dune')!
```

`Add q` separates its parts with a slash, so a book or a title can contain a
dash: `Add q Dune - Part One / Fear - Litany / I must not fear.` A slash counts
only with a space on each side, so `and/or` stays part of a title. Once the
title is cut, the rest is the quote, slashes included: a poem written
`line / line` is saved as written.

However long it is, a quote is saved as one quote in the book. Typed, it can be
as long as one Telegram message, 4,096 characters: Telegram sends anything
longer as a second message, which David does not recognise.

For a long quote in a PDF, attach the PDF and write the command as its caption,
giving the first and last few words, separated by ` | `: `Add q Dune / Fear /
I must not fear | it will be gone`. David finds the passage and saves everything
between them, up to 180,000 characters (about a hundred pages). A longer passage
is refused, and nothing is saved. The same command typed without a file gets a
reply saying to attach the PDF, so the two markers are never saved as the quote.

### Kindle quotes

With the KOReader plugin `citazioni` on a jailbroken Kindle, a highlight goes
straight to the book in Letti, without Telegram: select a passage, tap **Invia a
David**, type a title for it (prefilled with the chapter and page). David saves it
like `Add q` and tells you here:

```
📖 Kindle quote added to 'Psicopolitica': Cap. 2 · p. 31
```

- **The book is found by its title**, and by its main title alone when the EPUB
  adds a subtitle: "Psicopolitica. Il neoliberismo…" lands on your
  "Psicopolitica". The title is matched [as for `Add q`](#books-and-quotes), and
  the message names the book the highlight went to, with the EPUB's title beside
  it when the two differ.
- **A book that is not in Letti is created**, with the title and author from the
  EPUB and **no genre**. The message says so; set the genre in Notion if you want it.
- **Offline, the Kindle keeps the highlight** and sends it when it is back on
  Wi-Fi. If Notion is down, it stays queued and is sent again later. A
  highlight sent twice is saved once.
- A highlight longer than one quote can hold, one that was only partly
  written, or one Notion did not confirm saving, is not retried — the Kindle
  shows why.

It needs `KINDLE_TOKEN` set and a public address for David
([setup](setup.md#kindle-quotes-optional)). Without the token, nothing listens.

### Learn

```
Learn video https://youtu.be/…
Learn article https://…
Learn podcast https://…
Learn book Thinking, Fast and Slow
Learn pdf                         ← as the caption of an attached PDF
```

- **video** — a YouTube link; David fetches the transcript (needs
  `SUPADATA_KEY`).
- **article** — any web page; David extracts the article text and skips the
  menus, cookie banners and footers around it.
- **podcast** — the episode's **web page**: David reads the text on the page
  (show notes, or a transcript if the page has one). It does not listen to
  audio.
- **book** — just a title. Nothing is read: the summary is Claude's recollection
  of the book, so the page opens with a red **UNVERIFIED** warning, has no
  quotations (there was no text to quote from), and is saved in **Books**, not
  Learn.
- **pdf** — attach the file (up to 15 MB) with `Learn pdf` as the caption.

Very long sources are summarised from their first ~100,000 characters, and the
reply says so when that happens.

### Implement and Get

```
Implement Atomic Habits - Brain
Implement Protein, Fiber and the Balanced Plate - Diet
Get ? - Brain
Get Perfect Process - Brain
```

`Implement` finds the Learn page by its title — any distinctive part of it is
enough — and the area by its name. The first run in an area builds the Manual from scratch; later
runs show you which sections they are changing, then change only those.

Inside a section, Claude adds, sharpens or removes individual lines; every line
it does not name stays exactly as it is, with its formatting. A line with other
lines nested under it is never rewritten or removed (David cannot see what is
nested there), and neither is anything that is not plain text. The reply says
what changed in each section:

```
Perfect Process — +1 added · ~1 sharpened · −1 removed
  ~ “Prime the material” — pre-tests beat re-reading
  − “Recall it cold” — now part of step 1
```

Every line that was replaced or removed is quoted with Claude's reason, because
the page no longer shows it. Additions are only counted: you can see them on the
page. An edit David could not apply (a line that is not there, or one it never
rewrites) is counted as **ignored**, and nothing is done for it.

`Get` matches the topic loosely — `Get perfect - Brain` finds `⚙️ Perfect
Process`.

### Calendar

```
Remind Dentist 12.06 - 14.30
Remind Dentist tr 10
Agenda
Agenda tr
Agenda 12.06
Cancel Dentist
```

Every confirmation names the **weekday and full date** — `Friday 12 June 2026 at
14:30` — so a date read differently from what you meant is visible in the reply,
not discovered later.

### Diagnostics

`Diag` checks the Expenses database, its columns and this month's page, and
names whatever is missing. `Find Literature` searches every page and database
David can see and replies with their IDs. `DBs` lists every database. All three
are read-only.

`v` says which build is answering you:

```
🤖 David
commit   b09739d
branch   main
message  The calendar could be written to and never read or undone
deploy   4addf1d4-c147-4cc9-a004-9b62180709f4
up       2026-08-17 17:07  (3h 12m)
```

A merge is not a deploy: when a build fails, the previous version keeps
running and says nothing. After you push, send `v` — if the commit is not the one
you pushed, it did not land. Where a value is not available (a local run, for
one) the line says `unknown` and names what was missing; it never prints a
placeholder that could pass for a real build.

## Dates and times

`Remind` and `Agenda` take the same day words.

| Day | Means |
| --- | --- |
| `12.06` | 12 June this year (for `Remind`, see the rule below) |
| `12.06.2027` | that exact date |
| `td` or `today` | today |
| `tr` or `tomorrow` | tomorrow |

| Time (`Remind` only) | Means |
| --- | --- |
| `14.30` | 14:30 |
| `10` | 10:00 |

The ` - ` between date and time is optional.

`Remind` refuses rather than guesses when:

- a date without a year has **just passed** (within the last day) — did you mean
  today, or next year? Add the year. A date further in the past means next year;
- `td` names a time that has **already gone** today — a reminder in the past
  never alerts you. Use `tr`, or a full date if you are recording something;
- you type a bare **`t`** — it used to mean tomorrow, and now names neither day;
- the time **does not exist or happens twice** because the clocks change that
  night.

`Agenda` reads a date without a year as this year, past or not — "what did I have
on 12.06?" is a normal question.

## When David is not sure which one you meant

`U e`, `D e` and `Cancel` change or delete something that already exists, so they
never guess between two matches.

- **One match** — done, and the reply says which.
- **Several** — nothing is changed. David lists them (amount, date and category
  for expenses; day and time for events) and waits for you to reply with a
  number. The list lapses after **2 minutes**, so a stray `2` an hour later does
  nothing. A number outside the list keeps it open.
- **None** — David says so.

Expenses are searched **this month only**; events, **the next 30 days**. If David
cannot work out which month it is in Notion, it refuses rather than searching
everything.

**`undo`** reverses the last delete, update or cancelled reminder — whichever
was most recent — and works once:

- a deleted expense comes back as it was;
- an updated expense gets its old amount and category back;
- a cancelled event is **re-created** as a new event, with the same title, time,
  description, location, recurrence and alerts. Anything Google tied to the
  original — guest replies above all — does not come back.

Only one numbered list and one `undo` exist at a time, across all three
commands: a number always answers the most recent list. The menu shares that
one slot — opening it closes a list that was waiting, so a `2` typed next
answers the menu, never the old list.

## Scheduled messages

All times Europe/Rome. They go to `CHAT_ID`.

| Time | Job | What it sends |
| --- | --- | --- |
| 06:30 daily | `newspaper` | Today's newspaper EPUB, as a file — see [the daily newspaper](newspaper.md). The time is `schedule` in `news_sources.yaml` |
| 00:05 daily | `month_rollover` | The new month's expense page. Silent unless something changed |
| 07:30 daily | `morning_briefing` | Today's calendar and a one-line budget pace |
| 13:00 daily | `budget_pacing` | A warning, **only** when the month is on course to overspend by 5% or more (from the 5th onwards) |
| 20:00 daily | `evening_briefing` | Tomorrow's events. Silent when tomorrow is empty |
| 09:30 Sunday | `budget_recap` | The full `B` recap |
| 11:00 Sunday | `takeaway` | One key takeaway from a random Learn page, and where it came from |
| 20:30 Sunday | `heartbeat` | Calendar and Notion checks plus activity counts. **Always sends** |
| 10:00 Saturday | `learn_nudge` | Learn pages saved over a week ago and never implemented. Silent when there are none |

The two briefings can be switched off with `BRIEFINGS_ENABLED=off`
([Configuration](configuration.md#optional)); the other messages do not change.

**A message is silent only when there is genuinely nothing to say.** If a job
cannot read your calendar or Notion, it tells you so, rather than going quiet in
a way that looks like a free day.

**The heartbeat always sends, and that is its job.** A missing Sunday heartbeat
means David is not running.

## Learn in more detail

### The same link twice

David checks the Learn database for a URL before fetching anything, so sending a
link again after a timeout costs nothing. The check ignores differences that do
not change the content — `http`/`https`, `www.`, tracking parameters like
`utm_source`, the `#fragment`, a trailing slash — while keeping the ones that do,
so `?v=abc` and `?v=def` stay two videos. A match is reported with the date it
was saved; end the command with ` !` to summarise it again anyway.

This needs the `Source URL` column in Learn
([Notion schema](notion-schema.md#learn--learn_id)). Without it, David says so
and saves without checking.

`Learn book` has no URL and is never de-duplicated.

### What a `Learn book` page can do to a Manual

A `Learn book` summary is a recollection, not a reading, so `Implement` treats it
with suspicion:

- **It can add to a Manual or the Diet page, but not rewrite it.** David writes
  the lines it adds and holds back every change or removal it asks for; the
  reply names the lines that would have changed. They stay as they are.
- **Nothing can check that what it adds is true.** That is why every merge is
  logged in the Manual's `📚 Sources` section, marked as read or recalled — the
  trail, so you can find what came from where.

### Half-written pages

Notion accepts at most 100 blocks per write, so a long summary is saved in
several batches. If one fails part-way, the reply says how many landed ("2 of
5 batches written") instead of a plain failure — because running the command
again would add a second copy of the part that is already there.

### Files

PDFs are accepted with the `Learn pdf` and `Add q … | …` captions. Other file
types and files over **15 MB** are refused, and a download that takes over two
minutes is abandoned rather than left hanging.
