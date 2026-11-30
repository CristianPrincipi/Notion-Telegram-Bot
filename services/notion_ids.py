"""
Notion ID diagnostic + lookup helpers for David.

WHY THIS EXISTS
---------------
When `Add e …` or `B` fail with "Could not connect to Notion", the cause is
almost always one of:
  • EXPENSES_ID is wrong / malformed in David's environment
  • the database isn't shared with your Notion integration
  • a column was renamed (e.g. "Account" → "Conto"), so the API rejects the write
  • the month page can't be resolved (see services/month.py and `Month`)

None of these are visible from the generic error message. This module asks
Notion directly and reports the real IDs + schema back, so you can copy the
correct values straight into David's environment variables.

COMMANDS (adapters in bot/notion_ids.py, wired in david.py)
-----------------------------------------------------------
  Diag           full diagnostic: EXPENSES_ID, its schema, and the month page
  Find [query]   search every page/database the integration can see → return IDs
  DBs            list every database the integration can access → name + ID

Everything here is READ-ONLY. Nothing writes to or deletes from Notion.

THE REPORTS GO OUT ON THE MARKDOWN CHANNEL, which is the opposite of `Get` and
is deliberate: every ID is in a `code span` so it is one tap to copy into
David's environment, and every interpolated value — a database title, a column name, a
Notion error — is escaped here at the interpolation site. Splitting a long
report to fit Telegram is the adapter's job; see bot/long_messages.py.

It also runs standalone (prints to logs) if you ever prefer that route:
  run `python -m services.notion_ids` with David's environment loaded.
"""

import os
import asyncio

from config import (
    EXPENSE_AMOUNT_PROPERTY, EXPENSE_CATEGORY_PROPERTY, EXPENSE_DATE_PROPERTY,
    EXPENSE_MONTH_RELATION, EXPENSE_TITLE_PROPERTY,
)
from services.month import canonical_title, current_month_id
from telegram_text import escape_md
from clients.notion_client import (
    NOTION_BASE, notion_request, extract_rich_text, get_database, get_page_title,
)

EXPENSES_ID = os.environ.get("EXPENSES_ID")
NOTION_KEY  = os.environ.get("NOTION_KEY")

# The columns the expense + budget code depends on, and the type each MUST be.
EXPECTED_EXPENSE_PROPS = {
    EXPENSE_TITLE_PROPERTY:     "title",
    EXPENSE_AMOUNT_PROPERTY:    "number",
    EXPENSE_DATE_PROPERTY:      "date",
    EXPENSE_CATEGORY_PROPERTY:  "multi_select",
    EXPENSE_MONTH_RELATION:     "relation",
}


# ─── SMALL HELPERS ─────────────────────────────────────────────────────────────

def _short(obj_id: str) -> str:
    """Notion IDs come with or without dashes; normalise to the 32-char URL form."""
    return (obj_id or "").replace("-", "")


# _esc used to be defined here. It is now the shared telegram_text.escape_md —
# same four characters, one implementation, so every module escapes identically.
_esc = escape_md


def db_title(db: dict) -> str:
    return extract_rich_text(db.get("title", [])) or "(untitled database)"


# ─── READ-ONLY NOTION CALLS ────────────────────────────────────────────────────

def search_all(query: str = "", only: str | None = None):
    """Search every object the integration can access.

    query : optional text filter ("" = everything)
    only  : "database" or "page" to restrict, or None for both
    Returns (results, error) — results is the raw list of Notion objects.
    """
    results, cursor = [], None
    base = {"page_size": 100}
    if query:
        base["query"] = query
    if only:
        base["filter"] = {"value": only, "property": "object"}

    try:
        while True:
            body = dict(base)
            if cursor:
                body["start_cursor"] = cursor
            resp = notion_request("POST", f"{NOTION_BASE}/search", json=body)
            if resp.status_code != 200:
                return [], f"Notion {resp.status_code}: {resp.text[:200]}"
            data = resp.json()
            results.extend(data.get("results", []))
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return results, None
    except Exception as e:
        return [], str(e)


def list_db_pages(db_id: str, limit: int = 40):
    """List pages (rows) in a database. Returns (pages, error)."""
    try:
        resp = notion_request(
            "POST",
            f"{NOTION_BASE}/databases/{db_id}/query",
            json={"page_size": min(max(limit, 1), 100)},
        )
        if resp.status_code != 200:
            return [], f"Notion {resp.status_code}: {resp.text[:200]}"
        return resp.json().get("results", []), None
    except Exception as e:
        return [], str(e)


# ─── DIAGNOSTIC REPORT (pure — no Telegram, so it works from logs too) ─────────

def build_diagnostic_report() -> list:
    """Run all checks and return a list of Telegram-ready message blocks."""
    blocks = []

    if not NOTION_KEY:
        return ["❌ NOTION_KEY is not set in David's environment. Nothing can work without it."]

    # 1) Databases the integration can access ───────────────────────────────────
    dbs, err = search_all(only="database")
    if err:
        return [
            f"❌ Couldn't reach Notion at all: {_esc(err)}\n\n"
            "This usually means NOTION_KEY is wrong, expired, or revoked."
        ]

    db_block = ["🗂️ *Databases your integration can access*", ""]
    if dbs:
        for db in dbs:
            db_block.append(f"• {_esc(db_title(db))}")
            db_block.append(f"  `{_short(db.get('id', ''))}`")
    else:
        db_block.append(
            "⚠️ None visible. In Notion, open each database → ••• menu → "
            "Connections → add your integration."
        )
    blocks.append("\n".join(db_block))

    # 2) Inspect the configured EXPENSES_ID ─────────────────────────────────────
    if not EXPENSES_ID:
        blocks.append(
            "❌ *EXPENSES_ID* is not set in David's environment.\n"
            "Set it to your Expenses database ID (pick it from the list above)."
        )
        return blocks

    db, err = get_database(EXPENSES_ID)
    if err:
        hint = ""
        if "404" in err:
            hint = (
                "\n\n→ Either EXPENSES_ID is wrong, or the Expenses database isn't "
                "shared with your integration.\nFix: open the Expenses DB in Notion → "
                "••• → Connections → add your integration, then copy its ID from the "
                "list above."
            )
        elif "400" in err:
            hint = "\n\n→ EXPENSES_ID looks malformed. Copy the 32-character ID exactly."
        elif "401" in err:
            hint = "\n\n→ NOTION_KEY is invalid or expired."
        blocks.append(
            f"❌ Configured *EXPENSES_ID* (`{_short(EXPENSES_ID)}`) failed:\n{_esc(err)}{hint}"
        )
        return blocks

    # EXPENSES_ID resolves — verify the schema the code relies on
    props = db.get("properties", {})
    schema = [
        f"✅ *EXPENSES_ID* → “{_esc(db_title(db))}”",
        f"`{_short(EXPENSES_ID)}`",
        "",
        "*Required columns* (expense + budget code):",
    ]
    account_rel_db = None
    for name, want in EXPECTED_EXPENSE_PROPS.items():
        prop = props.get(name)
        if not prop:
            schema.append(f"❌ {_esc(name)} — MISSING (needs type: {want})")
            continue
        got = prop.get("type", "?")
        ok = (got == want)
        schema.append(
            f"{'✅' if ok else '⚠️'} {_esc(name)} — {got}"
            + ("" if ok else f"  (code expects {want})")
        )
        if name == EXPENSE_MONTH_RELATION and got == "relation":
            account_rel_db = prop.get("relation", {}).get("database_id")

    extras = [n for n in props if n not in EXPECTED_EXPENSE_PROPS]
    if extras:
        schema.append("")
        schema.append("Other columns present: " + ", ".join(_esc(n) for n in extras))
        schema.append(
            "_(If a required column shows MISSING but a similar name appears here, it "
            "was renamed — rename it back in Notion, or tell me and I'll adapt the code.)_"
        )
    blocks.append("\n".join(schema))

    # 3) The month page — list the pages the Account relation points to ──────────
    if not account_rel_db:
        blocks.append(
            f"⚠️ No working *{_esc(EXPENSE_MONTH_RELATION)}* relation found, so I can't "
            f"auto-list month pages.\nOnce {_esc(EXPENSE_MONTH_RELATION)} is a relation "
            "column, re-run `Diag`."
        )
        return blocks

    pages, err = list_db_pages(account_rel_db, limit=40)
    if err:
        blocks.append(f"⚠️ Couldn't list the month/account pages: {err}")
        return blocks

    # The page David is ACTUALLY using, which since the rollover was automated is
    # no longer necessarily the MONTH_ID sitting in the environment — that is only the
    # seed value now. Reporting the environment variable here would send you off
    # to "fix" a page ID that nothing reads.
    in_use = current_month_id()
    expected_title = canonical_title()

    month = [
        f"🗓️ *This month's page should be “{_esc(expected_title)}”*",
        f"_(the {_esc(EXPENSE_MONTH_RELATION)} relation targets database_ "
        f"`{_short(account_rel_db)}`_)_",
        "",
    ]
    matched = False
    for pg in pages:
        pid = _short(pg.get("id", ""))
        title = _esc(get_page_title(pg))
        here = bool(in_use and _short(in_use) == pid)
        matched = matched or here
        month.append(f"{'👉' if here else '•'} {title}")
        month.append(f"  `{pid}`")

    month.append("")
    if not in_use:
        month.append(
            "❌ No month page resolved yet. Send `Month` to create or adopt "
            f"“{_esc(expected_title)}”."
        )
    elif matched:
        month.append("✅ Expenses are being written against the page marked 👉.")
        month.append(
            f"It rolls over to “{_esc(expected_title)}” automatically at 00:05 on the 1st. "
            "Send `Month` to force a check now."
        )
    else:
        month.append(
            f"⚠️ The page David is using (`{_short(in_use)}`) matches none of these — "
            "that alone breaks expenses. Send `Month` to re-resolve it."
        )
    blocks.append("\n".join(month))

    blocks.append(
        "✅ *Diagnostic complete.*\n"
        "Update any wrong variable in David's environment, restart David, "
        "then retry `Add e Test 1` and `B`."
    )
    return blocks


# ─── THE COMMANDS ──────────────────────────────────────────────────────────────

async def run_diag(*, notify, notify_md=None) -> None:
    """`Diag` — full read-only diagnostic of the expense/budget Notion wiring."""
    notify_md = notify_md or notify

    await notify("🩺 Running Notion diagnostic — a few API calls, one moment…")
    try:
        blocks = await asyncio.to_thread(build_diagnostic_report)
    except Exception as e:
        await notify(f"❌ Diagnostic crashed: {type(e).__name__}: {e}")
        return
    for block in blocks:
        await notify_md(block)


async def run_find(query: str, *, notify, notify_md=None) -> None:
    """`Find [query]` — search pages + databases by name, return their IDs."""
    notify_md = notify_md or notify

    query = (query or "").strip()
    if not query:
        await notify_md("Usage: `Find [name]`\ne.g. `Find July` or `Find Expenses`")
        return

    await notify(f"🔍 Searching Notion for “{query}”…")
    results, err = await asyncio.to_thread(search_all, query)
    if err:
        await notify(f"❌ Search failed: {err}")
        return
    if not results:
        await notify(
            f"No page or database matching “{query}”.\n"
            "If you expected one, it may not be shared with your integration."
        )
        return

    lines = [f"🔎 *Matches for “{_esc(query)}”*", ""]
    for obj in results[:40]:
        oid = _short(obj.get("id", ""))
        if obj.get("object") == "database":
            lines.append(f"🗂️ {_esc(db_title(obj))}  _(database)_")
        else:
            lines.append(f"📄 {_esc(get_page_title(obj))}  _(page)_")
        lines.append(f"  `{oid}`")
    await notify_md("\n".join(lines))


async def run_dbs(*, notify, notify_md=None) -> None:
    """`DBs` — list every database the integration can access, with IDs."""
    notify_md = notify_md or notify

    await notify("🔍 Listing databases your integration can access…")
    dbs, err = await asyncio.to_thread(search_all, "", "database")
    if err:
        await notify(f"❌ Search failed: {err}")
        return
    if not dbs:
        await notify(
            "⚠️ Your integration can't see any databases.\n"
            "In Notion, open each database → ••• → Connections → add your integration."
        )
        return

    lines = ["🗂️ *Accessible databases*", ""]
    for db in dbs:
        lines.append(f"• {_esc(db_title(db))}")
        lines.append(f"  `{_short(db.get('id', ''))}`")
    await notify_md("\n".join(lines))


# ─── STANDALONE FALLBACK (prints to the log) ─────────────────────────────

if __name__ == "__main__":
    for _block in build_diagnostic_report():
        print(_block.replace("*", "").replace("`", "").replace("_", ""))
        print("─" * 50)
