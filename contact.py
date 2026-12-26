"""Contact / booking / enquiry forms that reach the site OWNER by email.

    POST /api/contact {form: "contact", fields: {name, email, message, ...}}  → {sent: true}

* No sign-in needed (visitors fill these in). Each visitor (IP) may send 5 per
  hour; more answers 429.
* The recipient is always the owner: OWNER_EMAIL in server/.env. The browser
  never chooses where mail goes. A valid `fields.email` becomes the Reply-To,
  so the owner can answer with one click.
* `src/lib/live.ts` → `sendToOwner(form, fields)` calls this route.
* Needs the `email` service (ORVIS_SERVICES contains "email"); otherwise 503.

Mounted by server/main.py (see the ROUTES: line in template.json notes_md):
    from routes.contact import router as contact_router
    app.include_router(contact_router)
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import time
from collections import defaultdict, deque
from typing import Any, Union

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from orvis import OrvisError
from services.email import _friendly, send

router = APIRouter(prefix="/api")

_FORM_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_ -]{0,39}$")
_EMAIL_RE = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")
_MAX_FIELDS = 30
_MAX_VALUE = 5000
_PER_HOUR = 5
_sent: dict[str, deque] = defaultdict(deque)


class ContactIn(BaseModel):
    form: str
    fields: dict[str, Union[str, int, float, bool]]


def _throttle(ip: str) -> None:
    q = _sent[ip]
    t = time.monotonic()
    while q and t - q[0] > 3600:
        q.popleft()
    if len(q) >= _PER_HOUR:
        raise HTTPException(429, "Too many messages from you in the last hour — please try again later.")
    q.append(t)


@router.post("/contact")
def contact(body: ContactIn, request: Request) -> dict[str, Any]:
    owner = os.environ.get("OWNER_EMAIL", "").strip()
    if not owner or not _EMAIL_RE.match(owner):
        raise HTTPException(503, "This form is not connected yet (OWNER_EMAIL is not set).")
    form = body.form.strip().lower()
    if not _FORM_RE.match(form):
        raise HTTPException(400, "form: a short lowercase name such as contact or booking")
    if not body.fields or len(body.fields) > _MAX_FIELDS:
        raise HTTPException(400, f"send between 1 and {_MAX_FIELDS} fields")
    rows: list[tuple[str, str]] = []
    for key, value in body.fields.items():
        if not _KEY_RE.match(key):
            raise HTTPException(400, f"field name not allowed: {key[:40]}")
        text = str(value).strip()
        if len(text) > _MAX_VALUE:
            raise HTTPException(413, f"{key} is too long ({_MAX_VALUE} characters at most)")
        rows.append((key, text))
    ip = request.client.host if request.client else "?"
    _throttle(ip)

    visitor = str(body.fields.get("email") or "").strip()
    reply_to = visitor if _EMAIL_RE.match(visitor) and len(visitor) <= 254 else None
    who = str(body.fields.get("name") or "").strip()[:80]
    subject = f"New {form} form" + (f" from {who}" if who else "")
    table = "".join(
        f"<tr><td style='padding:4px 12px 4px 0;color:#666;vertical-align:top'>{html.escape(k)}</td>"
        f"<td style='padding:4px 0;white-space:pre-wrap'>{html.escape(v)}</td></tr>"
        for k, v in rows
    )
    html_body = f"<p>Someone filled in the <b>{html.escape(form)}</b> form on your website.</p><table>{table}</table>"
    text_body = f"Someone filled in the {form} form on your website.\n\n" + "\n".join(f"{k}: {v}" for k, v in rows)
    digest = hashlib.sha256(f"{ip}|{form}|{sorted(rows)}|{int(time.time() // 600)}".encode()).hexdigest()[:32]
    try:
        out = send(owner, subject, html=html_body, text=text_body, reply_to=reply_to,
                   idempotency_key=f"contact:{digest}")
    except OrvisError as exc:
        raise HTTPException(502 if exc.status >= 500 or exc.status == 0 else exc.status, _friendly(exc))
    return {"sent": not out.get("deduped"), "id": out.get("id")}
