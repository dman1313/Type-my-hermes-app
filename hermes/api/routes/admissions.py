"""Admin API routes for the admissions module.

Endpoints
---------
GET  /api/admissions/leads               — paginated lead list
GET  /api/admissions/leads/{id}          — lead + full conversation
PATCH /api/admissions/leads/{id}/status  — update status
POST  /api/admissions/leads/{id}/notes   — append staff notes
GET  /api/admissions/stats               — quick dashboard stats
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from hermes.admissions.database import (
    get_lead,
    get_lead_with_conversation,
    list_leads,
    update_lead,
)
from hermes.admissions.models import LeadStatus

router = APIRouter(prefix="/api/admissions", tags=["admissions"])


class StatusUpdate(BaseModel):
    status: LeadStatus


class NotesUpdate(BaseModel):
    notes: str


@router.get("/leads")
async def get_leads(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None),
):
    leads = await list_leads(limit=limit, offset=offset, status=status)
    return {"leads": [l.model_dump() for l in leads], "count": len(leads)}


@router.get("/leads/{lead_id}")
async def get_lead_detail(lead_id: str):
    result = await get_lead_with_conversation(lead_id)
    if not result:
        raise HTTPException(status_code=404, detail="Lead not found")
    return result


@router.patch("/leads/{lead_id}/status")
async def update_lead_status(lead_id: str, body: StatusUpdate):
    lead = await get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    await update_lead(lead_id, {"status": body.status.value})
    return {"ok": True, "status": body.status.value}


@router.post("/leads/{lead_id}/notes")
async def add_staff_notes(lead_id: str, body: NotesUpdate):
    lead = await get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    existing = lead.notes or ""
    separator = "\n---\n" if existing else ""
    new_notes = f"{existing}{separator}{body.notes}"
    await update_lead(lead_id, {"notes": new_notes})
    return {"ok": True}


@router.get("/stats")
async def get_stats():
    from hermes.core.database import get_db
    async with get_db() as conn:
        async with conn.execute(
            "SELECT status, COUNT(*) as cnt FROM admissions_leads GROUP BY status"
        ) as cur:
            rows = await cur.fetchall()
    by_status = {r["status"]: r["cnt"] for r in rows}
    total = sum(by_status.values())
    tour_count = by_status.get("tour_requested", 0) + by_status.get("tour_completed", 0)
    return {
        "total_leads": total,
        "by_status": by_status,
        "tours_requested": tour_count,
        "conversion_rate": round(tour_count / total * 100, 1) if total else 0,
    }
