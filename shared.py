"""Shared collections and team membership — data the site's TEAM shares.

The base's /api/c/{col} is per-user (each person sees only their own rows).
This router adds collections that the whole team shares (a message board,
team tasks, a shared calendar, comments, a chat channel) and the membership
gate in front of them: signing up makes an account, not a team member.

Shared data (every route needs an ACTIVE member — see Membership)
    GET    /api/s/{col}?limit=1000             → {items, deleted, now, more, next} newest first
    GET    /api/s/{col}?cursor=<next>&limit=1000 → the following (older) page; repeat while `more`
    GET    /api/s/{col}?since=<ms>&limit=200   → {items, deleted, now, more} changes since <ms>
    GET    /api/s/{col}/{id}                   → one document
    POST   /api/s/{col}                        create (author = signed-in user) → 201; a live fixed id → 409
    PATCH  /api/s/{col}/{id}                   merge fields into the document
    PUT    /api/s/{col}/{id}                   replace the document's fields
    DELETE /api/s/{col}/{id}                   author / admins (or anyone if _open_delete); tombstone → 204
    POST   /api/s/_file {upload_id, col, doc_id} → {id, url, expires_in, filename, content_type}
           a fresh link to a teammate's upload that the document references

Membership
    GET    /api/members/me                     {"user": {...as /api/auth/me} | null,
                                                "membership": {status, role, mode}} — 200, never 401/403
    PUT    /api/members/me {name}              set the signed-in user's display name
    POST   /api/members/join {code}            join with an invite code → {"membership": {...}}
    GET    /api/members                        active members [{id, name, email, picture, role, status}]
                                               (admins also get the pending requests, status "pending")
    POST   /api/members/{id}/approve           admin: pending/removed → active
    POST   /api/members/{id}/remove            admin: → removed (also "decline" for a pending request)
    POST   /api/members/{id}/role {role}       admin: owner | admin | member
    GET    /api/members/invites                admin: [{id, hint, role, created_at, expires_at, max_uses, uses, revoked, active}]
    POST   /api/members/invites {role, expires_in_days, max_uses} → the invite + its full `code` (shown ONCE)
    DELETE /api/members/invites/{id}           admin: revoke → 204
    GET    /api/members/settings               {mode}   (any active member)
    PUT    /api/members/settings {mode}        admin: "approval" | "invite_only" | "open"

Membership rules
* site_members(user_id, role owner|admin|member, status active|pending|removed).
  The FIRST signed-in account to touch any route here becomes the owner
  (atomic: two first users can't both win). Later accounts become "pending"
  until an owner/admin approves them or they join with an invite code — or
  "active" members straight away when the mode is "open" (community sites).
* The base's demo login (DEMO_EMAIL, default demo@example.com) and guest
  accounts are never members: their status is always "none".
* Not an active member → 403 {"detail": "not_a_member", "status":
  "pending"|"removed"|"none"} on every /api/s route and /api/members route
  except /api/members/me, which always answers 200 (so a page can ask on load
  without an error in the browser console).
* Ranks: owner > admin > member. An admin acts only on people ranked below
  them (owners act on admins and members); nobody removes or demotes ANOTHER
  owner; an owner may step down only while another owner remains.
* Invite codes are random (60 bits), stored hashed, shown in full only in the
  answer that creates them; they expire (1–90 days), have a use limit (1–500)
  and can be revoked. A removed person can't rejoin with a code — an admin
  approves them again instead.
* Mode: stored in site_settings (owner/admins change it); the default comes
  from server/seed.json → top-level "membership": "open" | "invite_only" |
  "approval", else "approval".
* Existing sites: when this file first starts on a data.db that has accounts
  but no site_members table yet, every existing account (not demo, not guest)
  becomes an active member — the oldest account the owner — so a live site
  keeps working.

Document rules
* Any active member may PATCH/PUT a document, unless:
  - "_locked": true — only its author may change it (only the author locks/unlocks);
  - "_editors": [user ids] — only the author, those members and admins may change it;
  - "_admin_only": true — only owners/admins may change or delete it.
  Only the author or an admin may set or change "_editors" / "_admin_only".
* Delete: the author, any owner/admin, or anyone who can see it when
  "_open_delete": true (set by the author) — but "_admin_only" documents only
  by owners/admins.
* Server records: a document your route writes with create_system_doc for an
  author that is not a real account ("system", "portal", …) and locked (the
  default) is PROTECTED — nobody, admins included, may change or delete it
  through /api/s (403); only your routes can (update_system_doc /
  delete_system_doc). It comes back with "_protected": true. Pass locked=False
  for a record the team works on through /api/s (a ticket, a candidate).
* "_permanent": true (set only by the server: create_system_doc(permanent=True),
  update_system_doc(permanent=…), or a seed doc) — nobody may delete it through
  /api/s (403); editing follows the usual rules. Browsers can't set it.
* "_visible_to": [user ids] makes a document private (direct messages, private
  channels): only its author and those users can list, read, change or delete
  it, or receive its tombstone; everyone else gets 404 / never sees it — admins
  too. [] = the author only; null = everyone again. Only the author may set or
  change it. Users taken off the list receive a tombstone on their next poll.
* A full read (no `since`) is paged, newest first: while `more` is true, ask
  again with `cursor=<next>` (keep the FIRST page's `now` for polling).
* Times are milliseconds since 1970. `since` returns only documents changed
  after that time plus `deleted` ids (tombstones), for cheap polling: pass the
  previous answer's `now` back as `since`. `now` includes a 2-second overlap,
  so a change can arrive twice — merge by id.
* Managed fields on every document: id, _created, _updated (ms), _author
  {id, name, email}, _editor {id, name} (last writer). Fields the browser
  sends with these names are ignored, and so are "_protected" and "_permanent".
  "_locked", "_visible_to", "_open_delete", "_editors", "_admin_only",
  "_protected" and "_permanent" come back only when set.
* Team files: POST /api/s/_file signs a link to an upload when the requester
  can see the document, the document's body contains the upload id, and the
  upload belongs to an active member (the base's /api/uploads/{id}/url is
  owner-only).
* Starter content: server/seed.json may hold {"shared": {"<col>": [{...}]}}.
  A collection is seeded once, the first time anyone reads it. A seed doc may
  carry a fixed "id" (kept as is), "_ago_ms": 3600000 or "_ago": "3h" (30s,
  15m, 3h, 2d, 1w) to set its _created/_updated that long before the first
  read, and _locked/_visible_to/_open_delete/_editors/_admin_only/_permanent
  (seed docs are never "_protected": they are sample content). Top-level
  "anchor": "<ISO date>" with "shift_fields": ["due", "close_date", ...] moves
  those fields (any depth; "YYYY-MM-DD", ISO date-times or ms numbers) forward
  by whole days from the anchor to the day of the first read.

PUBLIC API for a template's own routes (server/routes/<name>.py) — import only
these names; underscore names are private and may change:
    from routes.shared import (require_member, require_admin, MemberRoute, membership, is_admin,
        active_members, admins, get_doc, list_docs, create_system_doc, update_system_doc,
        delete_system_doc, set_author, doc_from_row, display_name, new_id, now_ms, seed_once)
membership(), is_admin(), active_members() and admins() only READ: they never
create a membership row for someone (asking about an id that is not an account,
or an account that never opened the site, answers "none" / False / leaves them out).
Only a signed-in account using the site (require_member, /api/members/me…) joins.

Mounted by server/main.py (see the ROUTES: line in template.json notes_md):
    from routes.shared import router as shared_router
    app.include_router(shared_router)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field

from auth import current_user
from db import connect, db, db_path

_MAX_BODY_CHARS = 64_000
_COL_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_UPLOAD_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
_RESERVED_COLS = {"_file"}
_MANAGED = ("id", "_created", "_updated", "_author", "_editor", "_deleted", "_protected", "_permanent")
_OVERLAP_MS = 2000
_MAX_NAME = 80
_MAX_VISIBLE = 500
_UNSET: Any = object()
_SEED_PATH = Path(os.environ.get("APP_SEED_PATH") or Path(__file__).resolve().parent.parent / "seed.json")

ROLES = ("owner", "admin", "member")
MODES = ("approval", "invite_only", "open")
_RANK = {"owner": 3, "admin": 2, "member": 1}
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
_CODE_LEN = 12
_JOIN_FAILS, _JOIN_WINDOW_S = 10, 600
_join_fails: dict[str, deque] = defaultdict(deque)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS shared_docs (
  col          TEXT NOT NULL,
  id           TEXT NOT NULL,
  author_id    TEXT NOT NULL,
  author_name  TEXT NOT NULL DEFAULT '',
  author_email TEXT NOT NULL DEFAULT '',
  editor_id    TEXT NOT NULL DEFAULT '',
  editor_name  TEXT NOT NULL DEFAULT '',
  body         TEXT NOT NULL,
  locked       INTEGER NOT NULL DEFAULT 0,
  deleted      INTEGER NOT NULL DEFAULT 0,
  visible_to   TEXT NOT NULL DEFAULT '',
  revoked      TEXT NOT NULL DEFAULT '',
  open_delete  INTEGER NOT NULL DEFAULT 0,
  editors      TEXT NOT NULL DEFAULT '',
  admin_only   INTEGER NOT NULL DEFAULT 0,
  protected    INTEGER NOT NULL DEFAULT 0,
  permanent    INTEGER NOT NULL DEFAULT 0,
  created      INTEGER NOT NULL,
  updated      INTEGER NOT NULL,
  PRIMARY KEY (col, id)
);
CREATE INDEX IF NOT EXISTS shared_docs_updated ON shared_docs(col, updated);
CREATE INDEX IF NOT EXISTS shared_docs_created ON shared_docs(col, created, id);
CREATE TABLE IF NOT EXISTS shared_seeded (col TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS site_members (
  user_id      TEXT PRIMARY KEY,
  role         TEXT NOT NULL DEFAULT 'member',
  status       TEXT NOT NULL DEFAULT 'pending',
  joined_at    INTEGER NOT NULL,
  approved_by  TEXT NOT NULL DEFAULT '',
  updated      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS site_invites (
  id           TEXT PRIMARY KEY,
  code         TEXT NOT NULL UNIQUE,
  hint         TEXT NOT NULL DEFAULT '',
  role         TEXT NOT NULL DEFAULT 'member',
  created_by   TEXT NOT NULL,
  created_at   INTEGER NOT NULL,
  expires_at   INTEGER NOT NULL,
  max_uses     INTEGER NOT NULL,
  uses         INTEGER NOT NULL DEFAULT 0,
  revoked      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS site_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


# Columns added after the first release: an older data.db gets them on start.
_ADDED_COLUMNS = (
    ("visible_to", "TEXT NOT NULL DEFAULT ''"),
    ("revoked", "TEXT NOT NULL DEFAULT ''"),
    ("open_delete", "INTEGER NOT NULL DEFAULT 0"),
    ("editors", "TEXT NOT NULL DEFAULT ''"),
    ("admin_only", "INTEGER NOT NULL DEFAULT 0"),
    ("protected", "INTEGER NOT NULL DEFAULT 0"),
    ("permanent", "INTEGER NOT NULL DEFAULT 0"),
)


def _demo_email() -> str:
    return os.environ.get("DEMO_EMAIL", "demo@example.com").strip().lower()


def _init() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
        conn.executescript(_SCHEMA)
        have = {r["name"] for r in conn.execute("PRAGMA table_info(shared_docs)").fetchall()}
        for name, decl in _ADDED_COLUMNS:
            if name not in have:
                conn.execute(f"ALTER TABLE shared_docs ADD COLUMN {name} {decl}")
        if "protected" not in have and "users" in tables:
            # Records the server wrote before protection existed: locked, by no real account.
            conn.execute("UPDATE shared_docs SET protected = 1 WHERE locked = 1 AND author_id <> 'seed' "
                         "AND author_id NOT IN (SELECT id FROM users)")
        if "site_members" not in tables and "users" in tables:
            _migrate_existing_users(conn)


def _migrate_existing_users(conn) -> None:
    """A site that ran before membership existed: every real account becomes an
    active member (the oldest one the owner), so nobody loses access."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    provider = "provider" if "provider" in cols else "'password'"
    rows = conn.execute(f"SELECT id, email, {provider} AS provider FROM users ORDER BY created, rowid").fetchall()
    t = now_ms()
    first = True
    for r in rows:
        if (r["email"] or "").strip().lower() == _demo_email() or r["provider"] == "guest":
            continue
        conn.execute(
            "INSERT OR IGNORE INTO site_members (user_id, role, status, joined_at, approved_by, updated) "
            "VALUES (?,?,?,?,?,?)",
            (r["id"], "owner" if first else "member", "active", t, "migration", t),
        )
        first = False


def now_ms() -> int:
    """Milliseconds since 1970 (shared.py's clock; the base uses seconds)."""
    return int(time.time() * 1000)


def new_id() -> str:
    """A fresh random document id (32 hex characters)."""
    return uuid.uuid4().hex


@contextmanager
def _use(conn) -> Iterator[Any]:
    """Use the caller's connection, or open one (committed on success)."""
    if conn is not None:
        yield conn
        return
    with db() as own:
        yield own


def _check_col(col: str) -> None:
    if not _COL_RE.match(col) or col in _RESERVED_COLS:
        raise HTTPException(400, "collection name: letters, digits, _ and - only (at most 64)")


def _check_id(doc_id: str) -> None:
    if not _ID_RE.match(doc_id):
        raise HTTPException(400, "id: letters, digits and _ . : - only (at most 128)")


def display_name(user: dict) -> str:
    """The name shown for a user: their name, else the part of the email before @."""
    name = str(user.get("name") or "").strip()
    return name or str(user.get("email") or "").split("@")[0]


def _id_list(raw: Any, field: str) -> list[str] | None:
    """Validate a list of user ids (`_visible_to`, `_editors`), or None."""
    if raw is None or raw is False:
        return None
    if not isinstance(raw, list) or len(raw) > _MAX_VISIBLE:
        raise HTTPException(400, f"{field} must be a list of at most {_MAX_VISIBLE} user ids, or null")
    ids: list[str] = []
    for v in raw:
        if not isinstance(v, str) or not _ID_RE.match(v):
            raise HTTPException(400, f"{field}: every entry must be a user id")
        if v not in ids:
            ids.append(v)
    return ids


def _visible_list(raw: Any) -> list[str] | None:
    """Validate a requested `_visible_to`: a list of user ids, or None (everyone)."""
    return _id_list(raw, "_visible_to")


def _split(body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Drop managed fields; return (fields, access) — access holds only what was sent:
    locked (bool), visible_to (list | None), open_delete (bool), editors (list | None),
    admin_only (bool)."""
    body = dict(body)
    for k in _MANAGED:
        body.pop(k, None)
    access: dict[str, Any] = {}
    locked = body.pop("_locked", None)
    if locked is not None:
        access["locked"] = bool(locked)
    visible = body.pop("_visible_to", _UNSET)
    if visible is not _UNSET:
        access["visible_to"] = _visible_list(visible)
    open_delete = body.pop("_open_delete", None)
    if open_delete is not None:
        access["open_delete"] = bool(open_delete)
    editors = body.pop("_editors", _UNSET)
    if editors is not _UNSET:
        access["editors"] = _id_list(editors, "_editors")
    admin_only = body.pop("_admin_only", None)
    if admin_only is not None:
        access["admin_only"] = bool(admin_only)
    return body, access


def _clean(body: dict[str, Any]) -> tuple[dict[str, Any], bool | None]:
    """Drop managed fields; return (fields, requested _locked or None)."""
    fields, access = _split(body)
    return fields, access.get("locked")


def _vis_text(ids: list[str] | None) -> str:
    return "" if ids is None else json.dumps(ids, separators=(",", ":"))


def _vis_ids(text: str) -> list[str] | None:
    if not text:
        return None
    try:
        ids = json.loads(text)
    except ValueError:
        return []
    return [str(i) for i in ids] if isinstance(ids, list) else []


def _col(row, name: str, default: Any = None) -> Any:
    return row[name] if name in row.keys() else default


def _can_see(row, user_id: str) -> bool:
    ids = _vis_ids(_col(row, "visible_to", "") or "")
    return ids is None or row["author_id"] == user_id or user_id in ids


def can_see(row, user: dict) -> bool:
    """May this user see this shared_docs row (its `_visible_to`)?"""
    return _can_see(row, user["id"])


# SQL twin of _can_see; bind the user id twice: (uid, '"<uid>"').
_SEE_SQL = "(visible_to = '' OR author_id = ? OR instr(visible_to, ?) > 0)"


def _see_args(user_id: str) -> tuple[str, str]:
    return user_id, json.dumps(user_id)


def _dump(fields: dict[str, Any]) -> str:
    s = json.dumps(fields, separators=(",", ":"), default=str)
    if len(s) > _MAX_BODY_CHARS:
        raise HTTPException(413, "document too large (64 KB at most)")
    return s


def _doc(row) -> dict[str, Any]:
    d = json.loads(row["body"])
    d["id"] = row["id"]
    d["_created"] = row["created"]
    d["_updated"] = row["updated"]
    d["_author"] = {"id": row["author_id"], "name": row["author_name"], "email": row["author_email"]}
    d["_editor"] = {"id": row["editor_id"], "name": row["editor_name"]}
    if row["locked"]:
        d["_locked"] = True
    visible = _vis_ids(_col(row, "visible_to", "") or "")
    if visible is not None:
        d["_visible_to"] = visible
    if _col(row, "open_delete", 0):
        d["_open_delete"] = True
    editors = _vis_ids(_col(row, "editors", "") or "")
    if editors is not None:
        d["_editors"] = editors
    if _col(row, "admin_only", 0):
        d["_admin_only"] = True
    if _col(row, "protected", 0):
        d["_protected"] = True
    if _col(row, "permanent", 0):
        d["_permanent"] = True
    return d


def doc_from_row(row) -> dict[str, Any]:
    """A shared_docs row as the document the browser sees (id, _author, _created…)."""
    return _doc(row)


def _get(conn, col: str, doc_id: str, user: dict | None = None):
    """The live document, or 404. With `user`: also 404 when it is private and not theirs."""
    row = conn.execute(
        "SELECT * FROM shared_docs WHERE col = ? AND id = ? AND deleted = 0", (col, doc_id)
    ).fetchone()
    if row is None or (user is not None and not _can_see(row, user["id"])):
        raise HTTPException(404, "not found")
    return row


_AGO_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(ms|s|m|h|d|w)?\s*$")
_AGO_UNIT_MS = {"ms": 1, "s": 1000, "m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(.*)$")


def _ago_ms(doc: dict[str, Any]) -> int | None:
    """A seed doc's age: "_ago_ms": 3600000 or "_ago": "3h" (ms, s, m, h, d, w; no unit = ms)."""
    raw = doc.get("_ago_ms")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw >= 0:
        return int(raw)
    raw = doc.get("_ago")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw >= 0:
        return int(raw)
    m = _AGO_RE.match(raw) if isinstance(raw, str) else None
    return int(float(m.group(1)) * _AGO_UNIT_MS[m.group(2) or "ms"]) if m else None


def _anchor_days(data: dict[str, Any]) -> int:
    """Whole days from the seed's "anchor" date to today (0 without an anchor)."""
    m = _DATE_RE.match(str(data.get("anchor") or "").strip())
    if not m:
        return 0
    try:
        anchor = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return 0
    return (date.today() - anchor).days


def _shift(value: Any, days: int) -> Any:
    """Move a date-like value forward by `days`, keeping its format."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        # ms timestamps only (seconds or small numbers are left alone)
        return value + days * 86_400_000 if value > 100_000_000_000 else value
    if isinstance(value, str):
        m = _DATE_RE.match(value)
        if not m:
            return value
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3))) + timedelta(days=days)
        except ValueError:
            return value
        return d.isoformat() + m.group(4)
    return value


def _shift_fields(node: Any, names: set[str], days: int) -> Any:
    """Shift every field named in `names`, at any depth (a list under such a name: each item)."""
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k in names and isinstance(v, list):
                out[k] = [_shift(x, days) if not isinstance(x, (dict, list)) else _shift_fields(x, names, days) for x in v]
            elif k in names and not isinstance(v, dict):
                out[k] = _shift(v, days)
            else:
                out[k] = _shift_fields(v, names, days)
        return out
    if isinstance(node, list):
        return [_shift_fields(v, names, days) for v in node]
    return node


def _seed_data() -> dict[str, Any]:
    try:
        data = json.loads(_SEED_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _seed_once(conn, col: str) -> None:
    """Insert server/seed.json → shared[col] the first time the collection is read."""
    if conn.execute("SELECT 1 FROM shared_seeded WHERE col = ?", (col,)).fetchone():
        return
    conn.execute("INSERT OR IGNORE INTO shared_seeded (col) VALUES (?)", (col,))
    if conn.execute("SELECT 1 FROM shared_docs WHERE col = ? LIMIT 1", (col,)).fetchone():
        return
    data = _seed_data()
    docs = (data.get("shared") or {}).get(col) if isinstance(data.get("shared"), dict) else None
    if not isinstance(docs, list):
        return
    days = _anchor_days(data)
    names = {str(n) for n in data.get("shift_fields") or [] if isinstance(n, str)} if days else set()
    now = now_ms()
    t = now - len(docs)
    for i, doc in enumerate(docs, start=1):
        if not isinstance(doc, dict):
            continue
        author = doc.get("_author") if isinstance(doc.get("_author"), dict) else {}
        ago = _ago_ms(doc)
        permanent = bool(doc.get("_permanent"))
        try:
            fields, access = _split(doc)
        except HTTPException:
            continue
        fields.pop("_ago", None)
        fields.pop("_ago_ms", None)
        if names:
            fields = _shift_fields(fields, names, days)
        raw_id = str(doc.get("id") or "")
        doc_id = raw_id if _ID_RE.match(raw_id) else f"seed-{i}"
        # Without _ago the docs keep their file order (the first is the oldest).
        stamp = now - ago if ago is not None else t + i
        conn.execute(
            "INSERT OR IGNORE INTO shared_docs (col, id, author_id, author_name, author_email, editor_id, "
            "editor_name, body, locked, deleted, created, updated, visible_to, open_delete, editors, admin_only, "
            "permanent) VALUES (?,?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,?)",
            (col, doc_id, "seed", str(author.get("name") or "Team"), str(author.get("email") or ""), "seed",
             str(author.get("name") or "Team"), json.dumps(fields, default=str), 1 if access.get("locked") else 0,
             stamp, stamp, _vis_text(access.get("visible_to")), 1 if access.get("open_delete") else 0,
             _vis_text(access.get("editors")), 1 if access.get("admin_only") else 0, 1 if permanent else 0),
        )


def seed_once(col: str, conn=None) -> None:
    """Fill collection `col` from server/seed.json → "shared" if it was never seeded.
    Call it before reading a collection in your own route (the /api/s routes do)."""
    with _use(conn) as c:
        _seed_once(c, col)


# ── membership ─────────────────────────────────────────────────────────────


class NotMember(HTTPException):
    """403 for someone who is signed in but not an active member. On routers
    built with `route_class=MemberRoute` the answer also carries "status"."""

    def __init__(self, status: str) -> None:
        super().__init__(403, "not_a_member", headers={"X-Membership-Status": status})
        self.membership = status


class MemberRoute(APIRoute):
    """Route class that answers NotMember as {"detail": "not_a_member", "status": …}.
    Optional for template routers: APIRouter(prefix="/api", route_class=MemberRoute)."""

    def get_route_handler(self) -> Callable:
        handler = super().get_route_handler()

        async def guarded(request: Request) -> Response:
            try:
                return await handler(request)
            except NotMember as exc:
                return JSONResponse({"detail": "not_a_member", "status": exc.membership}, status_code=403,
                                    headers={"X-Membership-Status": exc.membership})

        return guarded


router = APIRouter(prefix="/api", route_class=MemberRoute)


def _outsider(user: dict) -> bool:
    """The base's demo login and guest accounts are never members."""
    return str(user.get("email") or "").strip().lower() == _demo_email() or user.get("provider") == "guest"


def _mode(conn) -> str:
    row = conn.execute("SELECT value FROM site_settings WHERE key = 'membership_mode'").fetchone()
    if row is not None and row["value"] in MODES:
        return row["value"]
    default = _seed_data().get("membership")
    return default if default in MODES else "approval"


def _claim(user: dict) -> dict[str, Any]:
    """First touch: owner if the site has none yet, else pending (active in open
    mode). BEGIN IMMEDIATE takes the write lock before reading, so two first
    users can't both become owner."""
    conn = connect()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM site_members WHERE user_id = ?", (user["id"],)).fetchone()
        if row is None:
            has_owner = conn.execute(
                "SELECT 1 FROM site_members WHERE role = 'owner' AND status = 'active' LIMIT 1").fetchone()
            if has_owner is None:
                role, status = "owner", "active"
            else:
                role, status = "member", "active" if _mode(conn) == "open" else "pending"
            t = now_ms()
            conn.execute(
                "INSERT OR IGNORE INTO site_members (user_id, role, status, joined_at, approved_by, updated) "
                "VALUES (?,?,?,?,?,?)",
                (user["id"], role, status, t, "first-owner" if role == "owner" else ("open" if status == "active" else ""), t),
            )
            row = conn.execute("SELECT * FROM site_members WHERE user_id = ?", (user["id"],)).fetchone()
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    return {"status": row["status"], "role": row["role"]}


def _lookup(conn, user_id: str) -> dict[str, Any]:
    """Read-only: the membership row of `user_id`, or status "none"."""
    row = conn.execute("SELECT status, role FROM site_members WHERE user_id = ?", (user_id,)).fetchone()
    return {"status": row["status"], "role": row["role"]} if row is not None else {"status": "none", "role": None}


def _join_on_first_use(user: dict) -> dict[str, Any]:
    """The signed-in account using the site: its membership, recording it on the
    first call (owner / pending / active in open mode — see the rules above)."""
    if not user or _outsider(user):
        return {"status": "none", "role": None}
    with db() as conn:
        m = _lookup(conn, user["id"])
        known = m["status"] != "none" or conn.execute("SELECT 1 FROM users WHERE id = ?", (user["id"],)).fetchone()
    if m["status"] != "none" or not known:
        return m
    return _claim(user)


def membership(user: dict | None) -> dict[str, Any]:
    """{"status": "active"|"pending"|"removed"|"none", "role": "owner"|"admin"|"member"|None}.
    Read-only: it never creates a membership row (someone who never used the
    site, or an id that is not an account, is "none")."""
    if not user or _outsider(user):
        return {"status": "none", "role": None}
    with db() as conn:
        return _lookup(conn, str(user.get("id") or ""))


def require_member(user: dict = Depends(current_user)) -> dict[str, Any]:
    """FastAPI dependency: the signed-in ACTIVE member, as /api/auth/me plus "role".
    401 when signed out, 403 not_a_member otherwise.
        @router.get("/things")
        def things(user: dict = Depends(require_member)): ...
    """
    m = _join_on_first_use(user)
    if m["status"] != "active":
        raise NotMember(m["status"])
    return {**user, "role": m["role"]}


def is_admin(user: dict | None) -> bool:
    """True for an active owner or admin. Uses user["role"] from require_member when
    present; otherwise reads the membership (no side effects — any {"id": …} works)."""
    if not user:
        return False
    role = user.get("role")
    if role is None:
        m = membership(user)
        role = m["role"] if m["status"] == "active" else None
    return role in ("owner", "admin")


def require_admin(user: dict = Depends(require_member)) -> dict[str, Any]:
    """FastAPI dependency: an active owner or admin (403 "admins_only" otherwise)."""
    if user["role"] not in ("owner", "admin"):
        raise HTTPException(403, "admins_only")
    return user


def _people(conn, roles: tuple[str, ...]) -> list[dict[str, Any]]:
    marks = ",".join("?" * len(roles))
    rows = conn.execute(
        "SELECT u.id, u.email, u.name, m.role FROM site_members m JOIN users u ON u.id = m.user_id "
        f"WHERE m.status = 'active' AND m.role IN ({marks}) ORDER BY m.joined_at, u.rowid LIMIT 5000", roles,
    ).fetchall()
    return [{"id": r["id"], "name": (r["name"] or "").strip() or r["email"].split("@")[0], "email": r["email"],
             "role": r["role"]} for r in rows]


def active_members(conn=None) -> list[dict[str, Any]]:
    """Every ACTIVE member, oldest first: [{id, name, email, role}]. Read-only."""
    with _use(conn) as c:
        return _people(c, ROLES)


def admins(conn=None) -> list[dict[str, Any]]:
    """Active owners and admins, oldest first: [{id, name, email, role}]. Read-only."""
    with _use(conn) as c:
        return _people(c, ("owner", "admin"))


def _active_ids(conn, ids: Iterable[str]) -> set[str]:
    ids = list(dict.fromkeys(ids))
    if not ids:
        return set()
    marks = ",".join("?" * len(ids))
    rows = conn.execute(f"SELECT user_id FROM site_members WHERE status = 'active' AND user_id IN ({marks})", ids).fetchall()
    return {r["user_id"] for r in rows}


# ── who may change what ──────────────────────────────────────────────────────


_PROTECTED_MSG = "this record is kept by the site — it can only be changed through the site's own pages"


def _may_edit(row, user: dict, wants_lock: bool | None, access: dict[str, Any] | None = None) -> None:
    if _col(row, "protected", 0):
        raise HTTPException(403, _PROTECTED_MSG)
    mine = row["author_id"] == user["id"]
    admin = is_admin(user)
    if row["locked"] and not mine:
        raise HTTPException(403, "only the author can change this (it is locked)")
    if _col(row, "admin_only", 0) and not admin:
        raise HTTPException(403, "only an admin can change this")
    editors = _vis_ids(_col(row, "editors", "") or "")
    if editors is not None and not (mine or admin or user["id"] in editors):
        raise HTTPException(403, "only the author and the people they chose can change this")
    if wants_lock is not None and bool(wants_lock) != bool(row["locked"]) and not mine:
        raise HTTPException(403, "only the author can lock or unlock this")
    access = access or {}
    if "visible_to" in access and access["visible_to"] != _vis_ids(_col(row, "visible_to", "") or "") and not mine:
        raise HTTPException(403, "only the author can change who sees this")
    if "open_delete" in access and access["open_delete"] != bool(_col(row, "open_delete", 0)) and not mine:
        raise HTTPException(403, "only the author can change who may delete this")
    if "editors" in access and access["editors"] != editors and not (mine or admin):
        raise HTTPException(403, "only the author or an admin can change who may edit this")
    if "admin_only" in access and access["admin_only"] != bool(_col(row, "admin_only", 0)) and not (mine or admin):
        raise HTTPException(403, "only the author or an admin can change this setting")


def _may_delete(row, user: dict) -> None:
    if _col(row, "protected", 0):
        raise HTTPException(403, _PROTECTED_MSG)
    if _col(row, "permanent", 0):
        raise HTTPException(403, "this record is permanent — it can't be deleted")
    if is_admin(user):
        return
    if _col(row, "admin_only", 0):
        raise HTTPException(403, "only an admin can delete this")
    if row["author_id"] != user["id"] and not row["open_delete"]:
        raise HTTPException(403, "only the author can delete this")


def _revoked_after(row, new_visible: list[str] | None) -> str:
    """Who must get a tombstone because they were taken off `_visible_to`.
    "*" = everyone outside the list (the document used to be public)."""
    if new_visible is None:
        return ""
    old_visible = _vis_ids(row["visible_to"] or "")
    old_revoked = row["revoked"] or ""
    if old_visible is None or old_revoked == "*":
        return "*"
    gone = set(_vis_ids(old_revoked) or []) | set(old_visible)
    gone -= set(new_visible)
    gone.discard(row["author_id"])
    return json.dumps(sorted(gone), separators=(",", ":")) if gone else ""


def _page_cursor(raw: str) -> tuple[int, str] | None:
    """Parse a `next` cursor ("<created ms>:<id>"); 400 when it is malformed."""
    if not raw:
        return None
    created, sep, doc_id = raw.partition(":")
    if not sep or not created.isdigit() or not _ID_RE.match(doc_id):
        raise HTTPException(400, "cursor: pass the `next` value from the previous page")
    return int(created), doc_id


# ── public helpers for a template's own routes ───────────────────────────────


def get_doc(col: str, doc_id: str, user: dict | None = None, conn=None) -> dict[str, Any]:
    """One live document, or HTTPException 404. With `user`, private documents
    (`_visible_to`) they may not see are 404 too; user=None reads as the server."""
    with _use(conn) as c:
        _seed_once(c, col)
        return _doc(_get(c, col, doc_id, user))


def list_docs(col: str, user: dict | None = None, *, limit: int = 5000, authors: Iterable[str] | None = None,
              conn=None) -> list[dict[str, Any]]:
    """Live documents of `col`, newest first (at most `limit`). With `user`: only those
    they may see. `authors` keeps only documents written by those author ids — e.g.
    ("system", "seed") for records only your route writes (members can't fake them)."""
    where, args = "", []
    if user is not None:
        where += f" AND {_SEE_SQL}"
        args += list(_see_args(user["id"]))
    if authors is not None:
        ids = list(authors) or [""]
        where += f" AND author_id IN ({','.join('?' * len(ids))})"
        args += ids
    with _use(conn) as c:
        _seed_once(c, col)
        rows = c.execute(
            f"SELECT * FROM shared_docs WHERE col = ? AND deleted = 0{where} ORDER BY created DESC, id DESC LIMIT ?",
            (col, *args, max(1, min(int(limit), 20000))),
        ).fetchall()
    return [_doc(r) for r in rows]


def _insert_doc(conn, col: str, doc_id: str, fields: dict[str, Any], access: dict[str, Any],
                author: tuple[str, str, str], editor: tuple[str, str]) -> None:
    """Create a document atomically: a tombstone with that id is replaced, a LIVE one → 409."""
    t = now_ms()
    payload = _dump(fields)
    # Writes first: the DELETE takes the write lock, so the INSERT below can't race another create.
    conn.execute("DELETE FROM shared_docs WHERE col = ? AND id = ? AND deleted = 1", (col, doc_id))
    try:
        conn.execute(
            "INSERT INTO shared_docs (col, id, author_id, author_name, author_email, editor_id, editor_name, "
            "body, locked, deleted, created, updated, visible_to, open_delete, editors, admin_only, protected, "
            "permanent) VALUES (?,?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?)",
            (col, doc_id, author[0], author[1], author[2], editor[0], editor[1], payload,
             1 if access.get("locked") else 0, t, t, _vis_text(access.get("visible_to")),
             1 if access.get("open_delete") else 0, _vis_text(access.get("editors")),
             1 if access.get("admin_only") else 0, 1 if access.get("protected") else 0,
             1 if access.get("permanent") else 0),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "a document with that id already exists")


def _is_account(conn, user_id: str) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is not None


def _protect(conn, locked: bool, author_id: str) -> bool:
    """A locked record by no real account (system, portal…) is the server's: /api/s can't touch it."""
    return bool(locked) and author_id != "seed" and not _is_account(conn, author_id)


def create_system_doc(col: str, body: dict[str, Any], author_name: str = "Team", *, doc_id: str | None = None,
                      author_id: str = "system", locked: bool = True, visible_to: list[str] | None = None,
                      open_delete: bool = False, editors: list[str] | None = None, admin_only: bool = False,
                      permanent: bool = False, conn=None) -> dict[str, Any]:
    """A document written by the SERVER (a ticket number, an approved claim, a
    score): authored by `author_id` ("system" by default — not a real person).
    Locked (the default) and by no real account → PROTECTED: nobody, admins
    included, can change or delete it through /api/s — only your routes
    (update_system_doc / delete_system_doc). locked=False: members edit it through
    /api/s like any unlocked document. permanent=True (or "_permanent": true in
    `body`): nobody may delete it through /api/s. 409 when a live document
    already has `doc_id`. Returns the document."""
    _check_col(col)
    doc_id = doc_id or new_id()
    _check_id(doc_id)
    permanent = permanent or bool(body.get("_permanent"))
    fields, _ = _split(body)
    access = {"locked": locked, "visible_to": _visible_list(visible_to), "open_delete": open_delete,
              "editors": _id_list(editors, "_editors"), "admin_only": admin_only, "permanent": permanent}
    with _use(conn) as c:
        _seed_once(c, col)
        access["protected"] = _protect(c, locked, author_id)
        _insert_doc(c, col, doc_id, fields, access, (author_id, author_name, ""), (author_id, author_name))
        return _doc(_get(c, col, doc_id))


def update_system_doc(col: str, doc_id: str, body: dict[str, Any], *, merge: bool = True,
                      editor: dict | None = None, editor_name: str = "Team", visible_to: Any = _UNSET,
                      locked: bool | None = None, permanent: bool | None = None, conn=None) -> dict[str, Any]:
    """Change a document as the SERVER (no permission checks — your route decides).
    merge=True merges `body` into the fields, False replaces them. `editor` (a user)
    is recorded as the last writer, else `editor_name`. `visible_to` (list | None)
    changes who sees it, sending tombstones to people taken off. `locked` (True /
    False; None = leave it) locks or unlocks it — a locked record by no real
    account becomes protected again, an unlocked one editable through /api/s.
    `permanent` (True / False; None = leave it) sets "_permanent". 404 when gone."""
    fields, _ = _split(body)
    with _use(conn) as c:
        row = _get(c, col, doc_id)
        new = {**json.loads(row["body"]), **fields} if merge else fields
        vis_text, revoked = row["visible_to"], row["revoked"]
        if visible_to is not _UNSET:
            ids = _visible_list(visible_to)
            vis_text, revoked = _vis_text(ids), _revoked_after(row, ids)
        lock = row["locked"] if locked is None else (1 if locked else 0)
        protected = _col(row, "protected", 0) if locked is None else (1 if _protect(c, bool(locked), row["author_id"]) else 0)
        perm = _col(row, "permanent", 0) if permanent is None else (1 if permanent else 0)
        eid, ename = (editor["id"], display_name(editor)) if editor else ("system", editor_name)
        c.execute(
            "UPDATE shared_docs SET body = ?, visible_to = ?, revoked = ?, locked = ?, protected = ?, permanent = ?, "
            "editor_id = ?, editor_name = ?, updated = MAX(?, updated + 1) WHERE col = ? AND id = ?",
            (_dump(new), vis_text, revoked, lock, protected, perm, eid, ename, now_ms(), col, doc_id),
        )
        return _doc(_get(c, col, doc_id))


def set_author(col: str, doc_id: str, user_id: str, name: str, email: str = "", conn=None) -> dict[str, Any]:
    """Hand a document to a real person (e.g. sample/seed records to the account
    that adopts them): it is then theirs under the usual rules — their locked
    record, their delete. Handing it to a non-account id keeps a locked record
    protected. No permission checks — your route decides. 404 when gone."""
    _check_id(user_id)
    with _use(conn) as c:
        row = _get(c, col, doc_id)
        protected = 1 if _protect(c, bool(row["locked"]), user_id) else 0
        c.execute(
            "UPDATE shared_docs SET author_id = ?, author_name = ?, author_email = ?, protected = ?, "
            "updated = MAX(?, updated + 1) WHERE col = ? AND id = ?",
            (user_id, str(name or "")[:_MAX_NAME], str(email or ""), protected, now_ms(), col, doc_id),
        )
        return _doc(_get(c, col, doc_id))


def delete_system_doc(col: str, doc_id: str, conn=None) -> None:
    """Delete a document as the SERVER (tombstone, so polling clients drop it)."""
    with _use(conn) as c:
        c.execute(
            "UPDATE shared_docs SET deleted = 1, body = '{}', editor_id = 'system', editor_name = 'Team', "
            "updated = MAX(?, updated + 1) WHERE col = ? AND id = ? AND deleted = 0",
            (now_ms(), col, doc_id),
        )


# Old private names that templates' routes imported — kept as aliases. New
# code uses the public names above.
_now_ms = now_ms
_display_name = display_name


# ── /api/s: shared collections ───────────────────────────────────────────────


class FileIn(BaseModel):
    upload_id: str = Field(max_length=128)
    col: str = Field(max_length=64)
    doc_id: str = Field(max_length=128)


@router.post("/s/_file")
def shared_file(body: FileIn, user: dict = Depends(require_member)) -> dict[str, Any]:
    """A fresh link to an upload a teammate attached to a document you can see."""
    _check_col(body.col)
    _check_id(body.doc_id)
    if not _UPLOAD_ID_RE.match(body.upload_id):
        raise HTTPException(400, "upload_id: the id storeFile returned")
    with db() as conn:
        row = _get(conn, body.col, body.doc_id, user)
        if body.upload_id not in row["body"]:
            raise HTTPException(403, "that file is not attached to this document")
        recs = conn.execute("SELECT owner, body FROM docs WHERE col = '_uploads' AND id = ?", (body.upload_id,)).fetchall()
        active = _active_ids(conn, [r["owner"] for r in recs])
    rec = None
    for r in recs:
        if r["owner"] not in active:
            continue
        data = json.loads(r["body"])
        # The base names every upload's key u/<owner id>/…; a record pointing elsewhere is not trusted.
        if data.get("source") == "ai_image" or str(data.get("key") or "").startswith(f"u/{r['owner']}/"):
            rec = data
            break
    if rec is None or rec.get("status") != "ready":
        raise HTTPException(404, "no such file")
    from orvis import OrvisError, orvis  # the base's platform client (signs like /api/uploads/{id}/url)

    try:
        if rec.get("source") == "ai_image":
            if "ai_image" not in orvis.enabled:
                raise HTTPException(503, "ai_image is not enabled for this app")
            signed = orvis.ai.image_url(rec["key"])
        else:
            if "storage" not in orvis.enabled:
                raise HTTPException(503, "storage is not enabled for this app")
            signed = orvis.storage.sign(rec["key"], filename=rec.get("filename"))
    except OrvisError:
        raise HTTPException(502, "The file link could not be made. Please try again.")
    return {"id": body.upload_id, "url": signed.get("url"), "expires_in": signed.get("expires_in"),
            "filename": rec.get("filename"), "content_type": rec.get("content_type")}


@router.get("/s/{col}")
def list_shared(
    col: str,
    since: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    cursor: str = Query("", max_length=200),
    user: dict = Depends(require_member),
) -> dict[str, Any]:
    _check_col(col)
    stamp = now_ms()
    uid, quoted = _see_args(user["id"])
    with db() as conn:
        _seed_once(conn, col)
        if since:
            # Changes this user may see, plus documents they were taken off (→ tombstone).
            rows = conn.execute(
                f"SELECT * FROM shared_docs WHERE col = ? AND updated > ? AND ({_SEE_SQL} "
                "OR revoked = '*' OR instr(revoked, ?) > 0) ORDER BY updated ASC, rowid ASC LIMIT ?",
                (col, since, uid, quoted, quoted, limit),
            ).fetchall()
            more = len(rows) == limit
            items = [_doc(r) for r in rows if not r["deleted"] and _can_see(r, uid)]
            deleted = [r["id"] for r in rows if r["deleted"] or not _can_see(r, uid)]
            cursor = rows[-1]["updated"] - 1 if more else stamp - _OVERLAP_MS
            return {"items": items, "deleted": deleted, "now": max(cursor, since), "more": more}
        # Newest first, paged by (created, id): `cursor` is the previous page's `next`.
        after = _page_cursor(cursor)
        where, args = "", ()
        if after is not None:
            where, args = " AND (created < ? OR (created = ? AND id < ?))", (after[0], after[0], after[1])
        rows = conn.execute(
            f"SELECT * FROM shared_docs WHERE col = ? AND deleted = 0 AND {_SEE_SQL}{where} "
            "ORDER BY created DESC, id DESC LIMIT ?",
            (col, uid, quoted, *args, limit + 1),
        ).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    out: dict[str, Any] = {"items": [_doc(r) for r in rows], "deleted": [], "now": stamp - _OVERLAP_MS, "more": more}
    if more:
        out["next"] = f"{rows[-1]['created']}:{rows[-1]['id']}"
    return out


@router.get("/s/{col}/{doc_id}")
def get_shared(col: str, doc_id: str, user: dict = Depends(require_member)) -> dict[str, Any]:
    _check_col(col)
    _check_id(doc_id)
    with db() as conn:
        return _doc(_get(conn, col, doc_id, user))


@router.post("/s/{col}", status_code=201)
def create_shared(col: str, body: dict[str, Any], user: dict = Depends(require_member)) -> dict[str, Any]:
    _check_col(col)
    doc_id = str(body.get("id") or new_id())
    _check_id(doc_id)
    fields, access = _split(body)
    name = display_name(user)
    with db() as conn:
        _seed_once(conn, col)
        _insert_doc(conn, col, doc_id, fields, access, (user["id"], name, user["email"]), (user["id"], name))
        return _doc(_get(conn, col, doc_id))


def _write(col: str, doc_id: str, body: dict[str, Any], user: dict, *, merge: bool) -> dict[str, Any]:
    _check_col(col)
    _check_id(doc_id)
    fields, access = _split(body)
    with db() as conn:
        row = _get(conn, col, doc_id, user)
        _may_edit(row, user, access.get("locked"), access)
        new = {**json.loads(row["body"]), **fields} if merge else fields
        locked = row["locked"] if "locked" not in access else (1 if access["locked"] else 0)
        open_delete = row["open_delete"] if "open_delete" not in access else (1 if access["open_delete"] else 0)
        editors = row["editors"] if "editors" not in access else _vis_text(access["editors"])
        admin_only = row["admin_only"] if "admin_only" not in access else (1 if access["admin_only"] else 0)
        visible_to, revoked = row["visible_to"], row["revoked"]
        if "visible_to" in access:
            visible_to = _vis_text(access["visible_to"])
            revoked = _revoked_after(row, access["visible_to"])
        conn.execute(
            "UPDATE shared_docs SET body = ?, locked = ?, open_delete = ?, editors = ?, admin_only = ?, "
            "visible_to = ?, revoked = ?, editor_id = ?, editor_name = ?, updated = MAX(?, updated + 1) "
            "WHERE col = ? AND id = ?",
            (_dump(new), locked, open_delete, editors, admin_only, visible_to, revoked, user["id"],
             display_name(user), now_ms(), col, doc_id),
        )
        return _doc(_get(conn, col, doc_id))


@router.patch("/s/{col}/{doc_id}")
def patch_shared(col: str, doc_id: str, body: dict[str, Any], user: dict = Depends(require_member)) -> dict[str, Any]:
    return _write(col, doc_id, body, user, merge=True)


@router.put("/s/{col}/{doc_id}")
def put_shared(col: str, doc_id: str, body: dict[str, Any], user: dict = Depends(require_member)) -> dict[str, Any]:
    return _write(col, doc_id, body, user, merge=False)


@router.delete("/s/{col}/{doc_id}", status_code=204)
def delete_shared(col: str, doc_id: str, user: dict = Depends(require_member)) -> Response:
    _check_col(col)
    _check_id(doc_id)
    with db() as conn:
        row = _get(conn, col, doc_id, user)
        _may_delete(row, user)
        conn.execute(
            "UPDATE shared_docs SET deleted = 1, body = '{}', editor_id = ?, editor_name = ?, "
            "updated = MAX(?, updated + 1) WHERE col = ? AND id = ?",
            (user["id"], display_name(user), now_ms(), col, doc_id),
        )
    return Response(status_code=204)


# ── /api/members: who is on the team ───────────────────────────────────────


def _member_out(r) -> dict[str, Any]:
    return {"id": r["id"], "name": (r["name"] or "").strip() or r["email"].split("@")[0], "email": r["email"],
            "picture": r["picture"] or "", "role": r["role"], "status": r["status"]}


@router.get("/members")
def members(user: dict = Depends(require_member)) -> list[dict[str, Any]]:
    """Active members, oldest first; owners/admins also get pending requests (status "pending")."""
    statuses = ("active", "pending") if user["role"] in ("owner", "admin") else ("active",)
    with db() as conn:
        rows = conn.execute(
            "SELECT u.id, u.email, u.name, u.picture, m.role, m.status FROM site_members m "
            f"JOIN users u ON u.id = m.user_id WHERE m.status IN ({','.join('?' * len(statuses))}) "
            "ORDER BY m.status = 'pending', m.joined_at, u.rowid LIMIT 1000",
            statuses,
        ).fetchall()
    return [_member_out(r) for r in rows]


def _signed_in(request: Request) -> dict | None:
    try:
        return current_user(request)
    except HTTPException:
        return None


@router.get("/members/me")
def who_am_i(request: Request) -> dict[str, Any]:
    """The signed-in user (same fields as /api/auth/me) or null, and their
    membership — 200 either way, so a page can ask on load without an error."""
    user = _signed_in(request)
    m = _join_on_first_use(user) if user else {"status": "none", "role": None}
    with db() as conn:
        mode = _mode(conn)
    return {"user": user, "membership": {**m, "mode": mode}}


class NameIn(BaseModel):
    name: str


@router.put("/members/me")
def set_my_name(body: NameIn, user: dict = Depends(current_user)) -> dict[str, str]:
    """Any signed-in account (pending too, so admins see who is asking)."""
    name = " ".join(body.name.split())[:_MAX_NAME]
    if not name:
        raise HTTPException(400, "name is required")
    _join_on_first_use(user)
    with db() as conn:
        conn.execute("UPDATE users SET name = ? WHERE id = ?", (name, user["id"]))
    return {"id": user["id"], "name": name, "email": user["email"], "picture": user.get("picture") or ""}


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _norm_code(raw: str) -> str:
    return re.sub(r"[\s-]+", "", raw or "").upper()


class JoinIn(BaseModel):
    code: str = Field(max_length=64)


@router.post("/members/join")
def join(body: JoinIn, user: dict = Depends(current_user)) -> dict[str, Any]:
    """Join the team with an invite code. Errors (detail): invite_not_found,
    invite_expired, invite_used_up, invite_revoked, removed, not_allowed (demo/guest)."""
    if _outsider(user):
        raise HTTPException(403, "not_allowed")
    m = _join_on_first_use(user)
    if m["status"] == "active":
        return {"membership": m}
    if m["status"] == "removed":
        raise HTTPException(403, "removed")
    fails = _join_fails[user["id"]]
    t_mono = time.monotonic()
    while fails and t_mono - fails[0] > _JOIN_WINDOW_S:
        fails.popleft()
    if len(fails) >= _JOIN_FAILS:
        raise HTTPException(429, "too_many_attempts")
    code = _norm_code(body.code)
    conn = connect()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        inv = conn.execute("SELECT * FROM site_invites WHERE code = ?", (_hash_code(code),)).fetchone() if code else None
        t = now_ms()
        problem = ("invite_not_found" if inv is None else "invite_revoked" if inv["revoked"]
                   else "invite_expired" if inv["expires_at"] <= t else "invite_used_up" if inv["uses"] >= inv["max_uses"]
                   else "")
        if problem:
            conn.execute("ROLLBACK")
            if problem == "invite_not_found":
                fails.append(t_mono)
            raise HTTPException(404 if problem == "invite_not_found" else 410, problem)
        conn.execute("UPDATE site_invites SET uses = uses + 1 WHERE id = ?", (inv["id"],))
        conn.execute(
            "UPDATE site_members SET status = 'active', role = ?, approved_by = ?, updated = ? "
            "WHERE user_id = ? AND status = 'pending'",
            (inv["role"], f"invite:{inv['id']}", t, user["id"]),
        )
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    return {"membership": _join_on_first_use(user)}


def _target(conn, uid: str):
    row = conn.execute("SELECT * FROM site_members WHERE user_id = ?", (uid,)).fetchone()
    if row is None:
        raise HTTPException(404, "no such member")
    return row


def _other_owners(conn, uid: str) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM site_members WHERE role = 'owner' AND status = 'active' "
                        "AND user_id <> ?", (uid,)).fetchone()["n"]


def _may_manage(conn, actor: dict, target) -> None:
    """Rank rule: act only on people ranked below you; yourself only while another owner remains."""
    if target["user_id"] == actor["id"]:
        if target["role"] == "owner" and _other_owners(conn, actor["id"]) == 0:
            raise HTTPException(409, "last_owner")
        return
    if target["status"] == "active" and _RANK.get(target["role"], 1) >= _RANK[actor["role"]]:
        raise HTTPException(403, "owner_protected" if target["role"] == "owner" else "not_allowed")


def _set_member(conn, uid: str, **fields: Any) -> None:
    sets = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE site_members SET {sets}, updated = ? WHERE user_id = ?", (*fields.values(), now_ms(), uid))


def _member_by_id(conn, uid: str) -> dict[str, Any]:
    r = conn.execute(
        "SELECT u.id, u.email, u.name, u.picture, m.role, m.status FROM site_members m "
        "JOIN users u ON u.id = m.user_id WHERE m.user_id = ?", (uid,)).fetchone()
    if r is None:
        raise HTTPException(404, "no such member")
    return _member_out(r)


@router.post("/members/{uid}/approve")
def approve(uid: str, user: dict = Depends(require_admin)) -> dict[str, Any]:
    with db() as conn:
        target = _target(conn, uid)
        if target["status"] != "active":
            _set_member(conn, uid, status="active", role="member", approved_by=user["id"])
        return _member_by_id(conn, uid)


@router.post("/members/{uid}/remove")
def remove(uid: str, user: dict = Depends(require_admin)) -> dict[str, Any]:
    with db() as conn:
        target = _target(conn, uid)
        _may_manage(conn, user, target)
        _set_member(conn, uid, status="removed", role="member" if target["role"] == "owner" else target["role"])
        return _member_by_id(conn, uid)


class RoleIn(BaseModel):
    role: str


@router.post("/members/{uid}/role")
def set_role(uid: str, body: RoleIn, user: dict = Depends(require_admin)) -> dict[str, Any]:
    if body.role not in ROLES:
        raise HTTPException(400, "role must be owner, admin or member")
    if _RANK[body.role] > _RANK[user["role"]]:
        raise HTTPException(403, "not_allowed")
    with db() as conn:
        target = _target(conn, uid)
        if target["status"] != "active":
            raise HTTPException(409, "approve them first")
        if body.role != target["role"]:
            if _RANK[body.role] < _RANK.get(target["role"], 1) or target["user_id"] != user["id"]:
                _may_manage(conn, user, target)
            _set_member(conn, uid, role=body.role)
        return _member_by_id(conn, uid)


def _invite_out(r, t: int) -> dict[str, Any]:
    return {"id": r["id"], "hint": r["hint"], "role": r["role"], "created_by": r["created_by"],
            "created_at": r["created_at"], "expires_at": r["expires_at"], "max_uses": r["max_uses"],
            "uses": r["uses"], "revoked": bool(r["revoked"]),
            "active": not r["revoked"] and r["expires_at"] > t and r["uses"] < r["max_uses"]}


@router.get("/members/invites")
def list_invites(user: dict = Depends(require_admin)) -> list[dict[str, Any]]:
    t = now_ms()
    with db() as conn:
        rows = conn.execute("SELECT * FROM site_invites ORDER BY created_at DESC LIMIT 200").fetchall()
    return [_invite_out(r, t) for r in rows]


class InviteIn(BaseModel):
    role: str = "member"
    expires_in_days: int = Field(7, ge=1, le=90)
    max_uses: int = Field(10, ge=1, le=500)


@router.post("/members/invites", status_code=201)
def create_invite(body: InviteIn, user: dict = Depends(require_admin)) -> dict[str, Any]:
    if body.role not in ("member", "admin"):
        raise HTTPException(400, "an invite makes a member or an admin")
    if _RANK[body.role] > _RANK[user["role"]]:
        raise HTTPException(403, "not_allowed")
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LEN))
    code = "-".join(raw[i:i + 4] for i in range(0, _CODE_LEN, 4))
    t = now_ms()
    iid = new_id()
    with db() as conn:
        conn.execute(
            "INSERT INTO site_invites (id, code, hint, role, created_by, created_at, expires_at, max_uses, uses, revoked) "
            "VALUES (?,?,?,?,?,?,?,?,0,0)",
            (iid, _hash_code(raw), raw[:4], body.role, user["id"], t, t + body.expires_in_days * 86_400_000, body.max_uses),
        )
        row = conn.execute("SELECT * FROM site_invites WHERE id = ?", (iid,)).fetchone()
    return {**_invite_out(row, t), "code": code}


@router.delete("/members/invites/{iid}", status_code=204)
def revoke_invite(iid: str, user: dict = Depends(require_admin)) -> Response:
    with db() as conn:
        cur = conn.execute("UPDATE site_invites SET revoked = 1 WHERE id = ?", (iid,))
        if cur.rowcount == 0:
            raise HTTPException(404, "no such invite")
    return Response(status_code=204)


@router.get("/members/settings")
def get_settings(user: dict = Depends(require_member)) -> dict[str, str]:
    with db() as conn:
        return {"mode": _mode(conn)}


class SettingsIn(BaseModel):
    mode: str


@router.put("/members/settings")
def put_settings(body: SettingsIn, user: dict = Depends(require_admin)) -> dict[str, str]:
    if body.mode not in MODES:
        raise HTTPException(400, "mode must be approval, invite_only or open")
    with db() as conn:
        conn.execute("INSERT INTO site_settings (key, value) VALUES ('membership_mode', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (body.mode,))
    return {"mode": body.mode}


_init()
