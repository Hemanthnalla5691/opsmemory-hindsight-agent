from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from backend.agent_service import AgentService
from backend.memory_service import MemoryService
from backend.models import (
    AnalyzeRequest,
    BankStatusResponse,
    BankSwitchRequest,
    CustomInvoiceRequest,
    DualAnalyzeResponse,
    InvoiceData,
    InvoiceLineItem,
    MemoryListResponse,
    ReflectRequest,
    ReflectResponse,
    RetainMemoryRequest,
    RetainMemoryResponse,
    SeedResponse,
)
from backend.seed_data import INVOICE_BY_ID, SAMPLE_INVOICES

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("opsmemory.api")

memory_service = MemoryService()
agent_service = AgentService(memory_service=memory_service)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("OpsMemory API starting (active bank: %s)", memory_service.active_bank_id)
    yield
    memory_service.close()
    logger.info("OpsMemory API shut down cleanly")


app = FastAPI(
    title="OpsMemory API",
    description="Self-Learning Vendor & Invoice Dispute Intelligence powered by Hindsight & Groq",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _extract_line_amount(line: str) -> Optional[float]:
    import re

    match = re.search(r"\$\s*([\d,]+(?:\.\d{1,2})?)\s*$", line)
    if not match:
        return None
    try:
        return round(float(match.group(1).replace(",", "")), 2)
    except ValueError:
        return None


def _build_custom_invoice(custom: CustomInvoiceRequest) -> InvoiceData:
    variance = round(float(custom.invoice_amount) - float(custom.po_amount), 2)
    lines: List[InvoiceLineItem] = []
    raw_lines = [ln.strip() for ln in custom.line_items_text.splitlines() if ln.strip()]
    if not raw_lines:
        raw_lines = [custom.line_items_text.strip()]

    for idx, line in enumerate(raw_lines):
        is_last = idx == len(raw_lines) - 1
        parsed_amt = _extract_line_amount(line)
        if parsed_amt is not None:
            line_total = parsed_amt
        elif len(raw_lines) == 1:
            line_total = float(custom.invoice_amount)
        elif is_last and variance > 0:
            line_total = variance
        elif idx == 0:
            line_total = float(custom.po_amount)
        else:
            line_total = 0.0

        line_var = variance if (is_last and variance > 0) else 0.0
        po_exp = float(custom.po_amount) if len(raw_lines) == 1 else (0.0 if (is_last and variance > 0) else line_total)
        lines.append(
            InvoiceLineItem(
                description=line,
                quantity=1,
                unit_price=line_total,
                total=line_total,
                po_expected=po_exp,
                variance=line_var,
                is_anomalous=(is_last and variance > 0),
            )
        )

    return InvoiceData(
        id=f"custom-{uuid.uuid4().hex[:6]}",
        vendor_name=custom.vendor_name.strip(),
        invoice_number=custom.invoice_number.strip() or "INV-CUSTOM-001",
        po_number=custom.po_number.strip() or "PO-CUSTOM-001",
        billing_date="2026-03-15",
        due_date="2026-04-14",
        payment_terms=(custom.payment_terms or "Net-30").strip() or "Net-30",
        po_amount=round(float(custom.po_amount), 2),
        invoice_amount=round(float(custom.invoice_amount), 2),
        variance_amount=variance,
        act_label="Custom Live Invoice",
        summary_tag=f"Variance ${variance:+,.2f}" if variance != 0 else "PO Matched ($0)",
        line_items=lines,
        notes=custom.notes or "Custom invoice submitted live in Dispute Review.",
    )


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "active_bank_id": memory_service.active_bank_id,
        "hindsight_configured": memory_service.is_configured(),
        "groq_configured": agent_service.is_configured(),
    }


@app.get("/api/invoices", response_model=List[InvoiceData])
async def get_invoices():
    return SAMPLE_INVOICES


@app.get("/api/bank/status", response_model=BankStatusResponse)
async def bank_status(bank_id: Optional[str] = Query(default=None)):
    target_bank = memory_service.resolve_bank_id(bank_id)
    conn = await memory_service.check_connection(target_bank)
    return BankStatusResponse(
        bank_id=target_bank,
        hindsight_connected=bool(conn["connected"]),
        hindsight_configured=bool(conn["configured"]),
        groq_configured=agent_service.is_configured(),
        memory_count=int(conn["memory_count"]),
        api_url=memory_service.api_url,
        primary_model=agent_service.primary_model,
        fallback_model=agent_service.fallback_model,
        message=str(conn.get("message", "")),
    )


@app.post("/api/bank/new-demo", response_model=BankStatusResponse)
async def new_demo_bank():
    new_bank = await memory_service.create_new_demo_bank()
    conn = await memory_service.check_connection(new_bank)
    return BankStatusResponse(
        bank_id=new_bank,
        hindsight_connected=bool(conn["connected"]),
        hindsight_configured=bool(conn["configured"]),
        groq_configured=agent_service.is_configured(),
        memory_count=0,
        api_url=memory_service.api_url,
        primary_model=agent_service.primary_model,
        fallback_model=agent_service.fallback_model,
        message=f"Fresh isolated Cold Start demo bank created: {new_bank}",
    )


@app.post("/api/bank/switch", response_model=BankStatusResponse)
async def switch_bank(payload: BankSwitchRequest):
    active = memory_service.set_active_bank(payload.bank_id)
    conn = await memory_service.check_connection(active)
    return BankStatusResponse(
        bank_id=active,
        hindsight_connected=bool(conn["connected"]),
        hindsight_configured=bool(conn["configured"]),
        groq_configured=agent_service.is_configured(),
        memory_count=int(conn["memory_count"]),
        api_url=memory_service.api_url,
        primary_model=agent_service.primary_model,
        fallback_model=agent_service.fallback_model,
        message=f"Switched active bank to {active}",
    )


@app.post("/api/seed", response_model=SeedResponse)
async def seed_memories(bank_id: Optional[str] = Query(default=None)):
    if not memory_service.is_configured():
        raise HTTPException(
            status_code=503,
            detail="HINDSIGHT_API_KEY is not configured. Add it to .env to seed Hindsight Cloud.",
        )
    target_bank = memory_service.resolve_bank_id(bank_id)
    try:
        seeded = await memory_service.seed_historical_lessons(target_bank)
        count = await memory_service.get_memory_count(target_bank)
        return SeedResponse(
            success=True,
            bank_id=target_bank,
            seeded_count=seeded,
            memory_count=max(count, seeded),
            message=f"Seeded {seeded} historical AP vendor & CFO lessons into bank '{target_bank}'.",
        )
    except Exception as exc:
        logger.exception("Failed seeding memories")
        raise HTTPException(status_code=502, detail=f"Hindsight seed error: {exc}") from exc


@app.post("/api/retain", response_model=RetainMemoryResponse)
async def retain_memory(payload: RetainMemoryRequest):
    if not memory_service.is_configured():
        raise HTTPException(
            status_code=503,
            detail="HINDSIGHT_API_KEY is not configured. Add it to .env to retain memories.",
        )
    try:
        result = await memory_service.retain(
            content=payload.content,
            vendor=payload.vendor,
            category=payload.category,
            amount_saved=payload.amount_saved,
            source=payload.source,
            context=payload.context,
            bank_id=payload.bank_id,
        )
        target_bank = result["bank_id"]
        count = await memory_service.get_memory_count(target_bank)
        return RetainMemoryResponse(
            success=True,
            bank_id=target_bank,
            message=f"Memory retained synchronously to Hindsight bank '{target_bank}'.",
            memory_count=count,
        )
    except Exception as exc:
        logger.exception("Failed retaining memory")
        raise HTTPException(status_code=502, detail=f"Hindsight retain error: {exc}") from exc


@app.get("/api/memories", response_model=MemoryListResponse)
async def list_memories(
    bank_id: Optional[str] = Query(default=None),
    search_query: Optional[str] = Query(default=None),
    memory_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    data = await memory_service.list_memories(
        bank_id=bank_id,
        limit=limit,
        offset=offset,
        search_query=search_query,
        memory_type=memory_type,
    )
    return MemoryListResponse(**data)


@app.post("/api/analyze", response_model=DualAnalyzeResponse)
async def analyze_invoice(payload: AnalyzeRequest):
    if not agent_service.is_configured():
        raise HTTPException(
            status_code=503,
            detail="GROQ_API_KEY is not configured. Copy .env.example to .env and add your Groq API key.",
        )

    if payload.custom_invoice is not None:
        invoice = _build_custom_invoice(payload.custom_invoice)
    elif payload.invoice_id:
        invoice = INVOICE_BY_ID.get(payload.invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail=f"Unknown invoice_id: {payload.invoice_id}")
    else:
        raise HTTPException(status_code=400, detail="Provide either invoice_id or custom_invoice.")

    try:
        return await agent_service.analyze_dual(invoice=invoice, bank_id=payload.bank_id)
    except Exception as exc:
        logger.exception("Dual analysis failed")
        raise HTTPException(status_code=502, detail=f"Analysis failed: {exc}") from exc


@app.post("/api/vendors/{vendor_name}/reflect", response_model=ReflectResponse)
async def reflect_vendor(vendor_name: str, payload: Optional[ReflectRequest] = None):
    if not memory_service.is_configured():
        raise HTTPException(
            status_code=503,
            detail="HINDSIGHT_API_KEY is not configured. Add it to .env to run Hindsight Reflect.",
        )

    req = payload or ReflectRequest()
    try:
        raw = await memory_service.reflect(
            vendor_name=vendor_name,
            bank_id=req.bank_id,
            custom_query=req.query,
        )
        structured = await agent_service.structure_reflect_playbook(
            vendor_name=vendor_name,
            raw_text=raw["raw_text"],
            structured_output=raw["structured_output"],
        )
        return ReflectResponse(
            vendor_name=vendor_name,
            bank_id=raw["bank_id"],
            playbook_summary=structured["playbook_summary"],
            recurring_traps=structured["recurring_traps"],
            escalation_contacts=structured["escalation_contacts"],
            negotiation_leverage=structured["negotiation_leverage"],
            approval_rules=structured["approval_rules"],
            based_on=raw["based_on"],
            raw_text=raw["raw_text"],
            latency_ms=raw["latency_ms"],
        )
    except Exception as exc:
        logger.exception("Vendor reflect failed")
        raise HTTPException(status_code=502, detail=f"Hindsight reflect error: {exc}") from exc
