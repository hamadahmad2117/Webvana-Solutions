"""Scheduled report claims — makes the owner's scheduled email go exactly once.

When a scheduled report is due, every open workspace notices. Each one asks
this route to claim the slot first; the UNIQUE (schedule_id, slot) key lets
exactly one request win, even when several members' browsers ask in the same
millisecond. Only the winner then sends the summary to the site owner through
sendToOwner (server/routes/contact.py → OWNER_EMAIL). Nobody else is emailed.

    POST /api/report-claims {schedule_id, slot}  → {claimed: true | false}

* Needs an active team member (401 signed out, 403 not_a_member otherwise).
* `slot` is the due time as YYYYMMDDHH (local time of the browser that saw it).
* Times are seconds (db.now()).

Mounted by server/main.py (see the ROUTES: line in template.json notes_md):
    from routes.reports import router as reports_router
    app.include_router(reports_router)
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from db import db, now
from routes.shared import require_member

router = APIRouter(prefix="/api")

_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_SLOT_RE = re.compile(r"^\d{10}$")

with db() as conn:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS report_claims (
          schedule_id TEXT NOT NULL,
          slot TEXT NOT NULL,
          user_id TEXT NOT NULL,
          created REAL NOT NULL,
          PRIMARY KEY (schedule_id, slot)
        );
        """
    )


class ClaimIn(BaseModel):
    schedule_id: str = Field(..., max_length=64)
    slot: str = Field(..., max_length=10)


@router.post("/report-claims")
def claim(body: ClaimIn, user: dict = Depends(require_member)) -> dict:
    if not _ID_RE.match(body.schedule_id):
        raise HTTPException(400, "schedule_id: letters, digits, _ . : - only")
    if not _SLOT_RE.match(body.slot):
        raise HTTPException(400, "slot must look like 2026101209 (YYYYMMDDHH)")
    with db() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO report_claims (schedule_id, slot, user_id, created) VALUES (?,?,?,?)",
            (body.schedule_id, body.slot, user["id"], now()),
        )
        return {"claimed": cur.rowcount == 1}
