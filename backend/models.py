from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class InvoiceLineItem(BaseModel):
    description: str
    quantity: float = 1.0
    unit_price: float
    total: float
    po_expected: Optional[float] = None
    variance: float = 0.0
    is_anomalous: bool = False


class InvoiceData(BaseModel):
    id: str
    vendor_name: str
    invoice_number: str
    po_number: str
    billing_date: str
    due_date: str
    payment_terms: str = "Net-30"
    po_amount: float
    invoice_amount: float
    variance_amount: float
    currency: str = "USD"
    act_label: Optional[str] = None
    summary_tag: Optional[str] = None
    line_items: List[InvoiceLineItem] = Field(default_factory=list)
    notes: Optional[str] = None


class CustomInvoiceRequest(BaseModel):
    vendor_name: str = Field(..., min_length=1)
    invoice_number: str = "INV-CUSTOM-001"
    po_number: str = "PO-CUSTOM-001"
    payment_terms: str = "Net-30"
    po_amount: float = Field(..., ge=0)
    invoice_amount: float = Field(..., ge=0)
    line_items_text: str = Field(..., min_length=1)
    notes: Optional[str] = ""


class AnalyzeRequest(BaseModel):
    invoice_id: Optional[str] = None
    custom_invoice: Optional[CustomInvoiceRequest] = None
    bank_id: Optional[str] = None


class DetectedIssue(BaseModel):
    title: str
    detail: str
    severity: str = "Medium"
    memory_backed: bool = False


class DraftEmail(BaseModel):
    to: str
    cc: str = ""
    subject: str
    body: str


class RecalledMemoryItem(BaseModel):
    text: str
    memory_type: str = "EXPERIENCE"
    context: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    score: Optional[float] = None


class StatelessAnalysisResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    risk_level: str
    payment_decision: str = "HOLD_PAYMENT"
    approval_workflow: str = "No policy applied"
    vendor_pattern: str = "No historical vendor pattern available"
    variance_amount: float
    detected_issues: List[DetectedIssue] = Field(default_factory=list)
    recommended_action: str
    draft_email: DraftEmail
    confidence_score: int = Field(ge=0, le=100)
    estimated_savings: float = 0.0
    model_used: str = ""
    latency_ms: int = 0
    memory_count: int = 0


class OpsMemoryAnalysisResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    risk_level: str
    payment_decision: str = "HOLD_PAYMENT"
    approval_workflow: str = "Standard AP Review"
    vendor_pattern: str = "No vendor pattern recalled yet"
    variance_amount: float
    detected_issues: List[DetectedIssue] = Field(default_factory=list)
    applied_rules: List[str] = Field(default_factory=list)
    recommended_action: str
    draft_email: DraftEmail
    confidence_score: int = Field(ge=0, le=100)
    estimated_savings: float = 0.0
    recalled_memories: List[RecalledMemoryItem] = Field(default_factory=list)
    model_used: str = ""
    latency_ms: int = 0


class DualAnalyzeResponse(BaseModel):
    bank_id: str
    invoice: InvoiceData
    stateless: StatelessAnalysisResult
    opsmemory: OpsMemoryAnalysisResult
    confidence_delta: int
    hindsight_status: str = "connected"


class RetainMemoryRequest(BaseModel):
    content: str = Field(..., min_length=3)
    vendor: Optional[str] = None
    category: str = "dispute_resolution"
    amount_saved: Optional[float] = None
    source: str = "human_feedback"
    context: Optional[str] = None
    bank_id: Optional[str] = None


class RetainMemoryResponse(BaseModel):
    success: bool
    bank_id: str
    message: str
    memory_count: Optional[int] = None


class BankSwitchRequest(BaseModel):
    bank_id: str = Field(..., min_length=2)


class BankStatusResponse(BaseModel):
    bank_id: str
    hindsight_connected: bool
    hindsight_configured: bool
    groq_configured: bool
    memory_count: int = 0
    api_url: str
    primary_model: str
    fallback_model: str
    message: Optional[str] = None


class SeedResponse(BaseModel):
    success: bool
    bank_id: str
    seeded_count: int
    memory_count: int
    message: str


class ReflectRequest(BaseModel):
    bank_id: Optional[str] = None
    query: Optional[str] = None


class ReflectResponse(BaseModel):
    vendor_name: str
    bank_id: str
    playbook_summary: str
    recurring_traps: List[str] = Field(default_factory=list)
    escalation_contacts: List[str] = Field(default_factory=list)
    negotiation_leverage: List[str] = Field(default_factory=list)
    approval_rules: List[str] = Field(default_factory=list)
    based_on: List[Dict[str, Any]] = Field(default_factory=list)
    raw_text: str = ""
    latency_ms: int = 0


class MemoryListResponse(BaseModel):
    bank_id: str
    total: int
    items: List[Dict[str, Any]] = Field(default_factory=list)
