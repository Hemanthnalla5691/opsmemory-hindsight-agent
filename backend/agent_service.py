from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from groq import AsyncGroq

from backend.memory_service import MemoryService, PLACEHOLDER_KEYS
from backend.models import (
    DetectedIssue,
    DraftEmail,
    DualAnalyzeResponse,
    InvoiceData,
    OpsMemoryAnalysisResult,
    RecalledMemoryItem,
    StatelessAnalysisResult,
)

logger = logging.getLogger(__name__)


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Robustly extract a JSON object from LLM output, stripping thinking tags and markdown fences."""
    if not raw_text:
        raise ValueError("Empty LLM response")

    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()

    # Strip ```json ... ``` fences if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Brace-balanced scan for the first valid JSON object
    start = cleaned.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escape = False
        for idx in range(start, len(cleaned)):
            ch = cleaned[idx]
            if escape:
                escape = False
                continue
            if ch == "\\" and in_str:
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        candidate = cleaned[start : idx + 1]
                        try:
                            parsed = json.loads(candidate)
                            if isinstance(parsed, dict):
                                return parsed
                        except json.JSONDecodeError:
                            break
        start = cleaned.find("{", start + 1)

    raise ValueError(f"Could not extract valid JSON object from response: {raw_text[:240]}")


def _normalize_risk_level(value: Any, variance: float) -> str:
    allowed = {"Low", "Medium", "High", "Critical"}
    if isinstance(value, str):
        title = value.strip().title()
        if title in allowed:
            return title
    if variance <= 0:
        return "Low"
    if variance >= 750:
        return "Critical"
    if variance >= 300:
        return "High"
    return "Medium"


def _normalize_payment_decision(value: Any, variance: float) -> str:
    if variance <= 0:
        return "APPROVE"
    if isinstance(value, str):
        norm = value.strip().upper().replace(" ", "_").replace("-", "_")
        if norm in {"HOLD_PAYMENT", "ESCALATE"}:
            return norm
        if "ESCALAT" in norm:
            return "ESCALATE"
        if "HOLD" in norm:
            return "HOLD_PAYMENT"
    return "HOLD_PAYMENT"


def _clamp_confidence(value: Any, default: int) -> int:
    try:
        num = int(round(float(value)))
        return max(0, min(100, num))
    except (TypeError, ValueError):
        return default


def _format_invoice_prompt_block(invoice: InvoiceData) -> str:
    lines_str = "\n".join(
        f"  - {item.description} | Qty: {item.quantity} | Unit: ${item.unit_price:,.2f} | "
        f"Invoiced: ${item.total:,.2f} | PO Expected: ${item.po_expected if item.po_expected is not None else 0.0:,.2f} | "
        f"Variance: ${item.variance:+,.2f}"
        for item in invoice.line_items
    )
    return (
        f"Vendor: {invoice.vendor_name}\n"
        f"Invoice Number: {invoice.invoice_number}\n"
        f"Purchase Order (PO) Number: {invoice.po_number}\n"
        f"Payment Terms: {invoice.payment_terms}\n"
        f"Billing Date: {invoice.billing_date} | Due Date: {invoice.due_date}\n"
        f"PO Authorized Total: ${invoice.po_amount:,.2f}\n"
        f"Invoiced Total: ${invoice.invoice_amount:,.2f}\n"
        f"Total Dollar Variance: ${invoice.variance_amount:+,.2f}\n"
        f"Line Items:\n{lines_str}\n"
        f"Invoice Notes: {invoice.notes or 'None'}"
    )


def _generic_vendor_email(vendor_name: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", (vendor_name or "vendor").lower())
    slug = tokens[0] if tokens else "vendor"
    return f"billing@{slug}.com"


class AgentService:
    """Dual-engine AP invoice analyzer powered by Groq + Hindsight persistent memory."""

    def __init__(self, memory_service: MemoryService) -> None:
        self.memory_service = memory_service
        self.api_key: str = os.getenv("GROQ_API_KEY", "").strip()
        self.primary_model: str = os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-120b").strip() or "openai/gpt-oss-120b"
        self.fallback_model: str = os.getenv("GROQ_FALLBACK_MODEL", "qwen/qwen3-32b").strip() or "qwen/qwen3-32b"
        self._client: Optional[AsyncGroq] = None

    def is_configured(self) -> bool:
        return self.api_key not in PLACEHOLDER_KEYS

    def _get_client(self) -> AsyncGroq:
        if not self.is_configured():
            raise RuntimeError("GROQ_API_KEY is not configured in .env")
        if self._client is None:
            self._client = AsyncGroq(api_key=self.api_key, timeout=45.0)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            try:
                await self._client.close()
            except Exception:
                pass
            self._client = None

    async def _call_groq_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.15,
    ) -> Tuple[Dict[str, Any], str]:
        """Call Groq with primary model, JSON parsing retries, and automatic fallback model."""
        client = self._get_client()
        models_to_try = [self.primary_model]
        if self.fallback_model and self.fallback_model != self.primary_model:
            models_to_try.append(self.fallback_model)

        last_error: Optional[Exception] = None
        for model_name in models_to_try:
            for use_json_mode in (True, False):
                try:
                    kwargs: Dict[str, Any] = {
                        "model": model_name,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": 1600,
                    }
                    if use_json_mode:
                        kwargs["response_format"] = {"type": "json_object"}

                    completion = await client.chat.completions.create(**kwargs)
                    raw_content = completion.choices[0].message.content or ""
                    parsed = _extract_json_object(raw_content)
                    return parsed, model_name
                except Exception as exc:
                    last_error = exc
                    logger.warning(
                        "Groq call failed (model=%s, json_mode=%s): %s",
                        model_name,
                        use_json_mode,
                        exc,
                    )
                    await asyncio.sleep(0.15)

        raise RuntimeError(f"All Groq inference attempts failed: {last_error}")

    async def _run_stateless(self, invoice: InvoiceData) -> StatelessAnalysisResult:
        """Path A: Baseline LLM with zero organizational memory."""
        t0 = time.perf_counter()
        invoice_block = _format_invoice_prompt_block(invoice)
        generic_to = _generic_vendor_email(invoice.vendor_name)

        system_prompt = (
            "You are a stateless Accounts Payable assistant with NO company history, NO vendor contract "
            "records, NO escalation contact directory, and NO internal approval policy thresholds. "
            "Analyze ONLY the raw invoice and PO data provided. "
            "You are STRICTLY FORBIDDEN from inventing or citing any contract rider, addendum ID, "
            "account manager email, or internal escalation rule not present in the invoice text. "
            "Return strictly valid JSON with keys:\n"
            '  "risk_level": "Low" | "Medium" | "High" | "Critical",\n'
            '  "payment_decision": "APPROVE" | "HOLD_PAYMENT" | "ESCALATE",\n'
            '  "variance_amount": number,\n'
            '  "detected_issues": [{"title": str, "detail": str, "severity": "Low"|"Medium"|"High"|"Critical"}],\n'
            '  "recommended_action": str,\n'
            '  "draft_email": {"to": str, "cc": str, "subject": str, "body": str},\n'
            '  "confidence_score": integer 0-100,\n'
            '  "estimated_savings": number\n'
            "Because you lack historical vendor precedent and contract waivers, set confidence_score <= 50 "
            "when variance > 0 (and ~55 when variance == 0), leave draft_email.cc as an empty string, "
            "and use a generic vendor billing email in draft_email.to."
        )

        user_prompt = (
            f"Analyze this invoice against its PO strictly without external context:\n\n{invoice_block}\n\n"
            "Return only JSON."
        )

        data, model_used = await self._call_groq_json(system_prompt, user_prompt, temperature=0.15)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        variance = float(invoice.variance_amount)
        raw_issues = data.get("detected_issues") or []
        issues: List[DetectedIssue] = []
        for iss in raw_issues:
            if isinstance(iss, dict):
                issues.append(
                    DetectedIssue(
                        title=str(iss.get("title", "Invoice Variance Detected")),
                        detail=str(iss.get("detail", "")),
                        severity=_normalize_risk_level(iss.get("severity"), variance),
                        memory_backed=False,
                    )
                )

        if not issues and variance > 0:
            issues.append(
                DetectedIssue(
                    title="Unexplained PO Variance",
                    detail=f"Invoice exceeds PO by ${variance:,.2f}, with no vendor precedent available.",
                    severity=_normalize_risk_level(None, variance),
                    memory_backed=False,
                )
            )

        raw_email = data.get("draft_email") if isinstance(data.get("draft_email"), dict) else {}
        draft_email = DraftEmail(
            to=generic_to,
            cc="",
            subject=str(raw_email.get("subject") or f"Inquiry regarding Invoice {invoice.invoice_number}"),
            body=str(
                raw_email.get("body")
                or (
                    f"Hello Billing Team,\n\nWe noticed a variance of ${variance:,.2f} on "
                    f"Invoice {invoice.invoice_number} compared to {invoice.po_number}. Please clarify.\n\nRegards,\nAccounts Payable"
                )
            ),
        )

        default_conf = 50 if variance == 0 else 44
        conf = _clamp_confidence(data.get("confidence_score"), default_conf)
        if variance > 0:
            conf = min(conf, 50)
        else:
            conf = min(conf, 60)

        return StatelessAnalysisResult(
            risk_level="Low" if variance <= 0 else _normalize_risk_level(data.get("risk_level"), variance),
            payment_decision=_normalize_payment_decision(data.get("payment_decision"), variance),
            approval_workflow="No policy applied",
            vendor_pattern="No historical vendor pattern available (0 memories)",
            variance_amount=round(variance, 2),
            detected_issues=issues,
            recommended_action=str(
                data.get("recommended_action")
                or (
                    f"Approve standard {invoice.payment_terms} payment if PO match is verified."
                    if variance <= 0
                    else "Manually check contract terms with procurement before releasing payment."
                )
            ),
            draft_email=draft_email,
            confidence_score=conf,
            estimated_savings=0.0 if variance <= 0 else round(float(data.get("estimated_savings", variance) or variance), 2),
            model_used=model_used,
            latency_ms=latency_ms,
            memory_count=0,
        )

    async def _run_opsmemory(
        self,
        invoice: InvoiceData,
        bank_id: str,
    ) -> OpsMemoryAnalysisResult:
        """Path B: Hindsight-powered agent recalling vendor quirks & approval policies before reasoning."""
        t0 = time.perf_counter()
        line_descriptions = [item.description for item in invoice.line_items]

        recalled_memories = await self.memory_service.recall_for_invoice(
            vendor_name=invoice.vendor_name,
            line_descriptions=line_descriptions,
            notes=invoice.notes,
            bank_id=bank_id,
        )

        invoice_block = _format_invoice_prompt_block(invoice)
        has_memories = len(recalled_memories) > 0
        generic_to = _generic_vendor_email(invoice.vendor_name)
        variance = float(invoice.variance_amount)

        if has_memories:
            memory_block = "\n".join(
                f"  {idx + 1}. [{m.memory_type}] {m.text}"
                + (f" (Context: {m.context})" if m.context else "")
                for idx, m in enumerate(recalled_memories)
            )
            system_prompt = (
                "You are OpsMemory, an autonomous Self-Learning Accounts Payable & Finance Operations Agent "
                "powered by Hindsight persistent memory.\n"
                "You MUST rely ONLY on the provided INVOICE & PO DATA and RECALLED HINDSIGHT MEMORIES:\n"
                "- Match semantically related or renamed line-item surcharges against any recalled vendor waivers or rules.\n"
                "- Apply ONLY the exact contact emails, CC addresses, contract clauses, carrier codes, payment-term rules, "
                "and approval thresholds explicitly present in the recalled memories.\n"
                "- Cover all 5 AP pillars in your JSON response: vendor_pattern, payment_decision, detected_issues, "
                "approval_workflow, and applied_rules.\n"
                "- If the invoice has $0 variance and no anomalies exist, approve cleanly with Low risk, payment_decision='APPROVE', "
                "and $0 estimated_savings.\n\n"
                "Return strictly valid JSON with keys:\n"
                '  "risk_level": "Low" | "Medium" | "High" | "Critical",\n'
                '  "payment_decision": "APPROVE" | "HOLD_PAYMENT" | "ESCALATE",\n'
                '  "approval_workflow": str (concise routing badge grounded in recalled memories, e.g. policy + CC target, or "Standard AP Review"),\n'
                '  "vendor_pattern": str (1-sentence summary of the learned vendor billing pattern from recalled memories),\n'
                '  "variance_amount": number,\n'
                '  "detected_issues": [{"title": str, "detail": str, "severity": "Low"|"Medium"|"High"|"Critical", "memory_backed": boolean}],\n'
                '  "applied_rules": [str],\n'
                '  "recommended_action": str,\n'
                '  "draft_email": {"to": str, "cc": str, "subject": str, "body": str},\n'
                '  "confidence_score": integer 88-98,\n'
                '  "estimated_savings": number'
            )
            user_prompt = (
                f"=== INVOICE & PO DATA ===\n{invoice_block}\n\n"
                f"=== RECALLED HINDSIGHT MEMORIES (Bank: {bank_id}) ===\n{memory_block}\n\n"
                "Instructions:\n"
                "1. Compare every line item against the PO AND the recalled Hindsight memories.\n"
                "2. Populate `applied_rules` with the exact precedent/policy names, clause identifiers, or thresholds found in recalled memories.\n"
                "3. Populate `approval_workflow` with the exact escalation/routing rule triggered from recalled memories.\n"
                "4. In `draft_email`, copy the exact `to` and `cc` email addresses found in the recalled Hindsight memories.\n"
                "5. If variance_amount == 0, set risk_level='Low', payment_decision='APPROVE', estimated_savings=0.\n"
                "6. Set `confidence_score` between 88 and 98 because Hindsight recalled relevant memories.\n"
                "Return only JSON."
            )
        else:
            # Strict Cold Start prompt: zero mentions of any rules, riders, account managers, or CC policies
            system_prompt = (
                "You are OpsMemory operating in COLD START mode (0 recalled memories exist in Hindsight).\n"
                "Analyze ONLY the raw INVOICE & PO DATA provided below.\n"
                "STRICT PROHIBITIONS:\n"
                "- You MUST NOT invent, guess, or cite any contract rider, addendum, clause number, carrier code, "
                "account manager name, specific contact email, or internal company escalation/CC policy not explicitly "
                "present in the raw invoice text.\n"
                "- `applied_rules` MUST be an empty list [].\n"
                "- Every item in `detected_issues` MUST have `memory_backed: false`.\n"
                "- `draft_email.cc` MUST be an empty string \"\".\n"
                "- `draft_email.to` MUST be a generic placeholder billing address.\n"
                "- `confidence_score` MUST be <= 50.\n\n"
                "Return strictly valid JSON with keys:\n"
                '  "risk_level": "Low" | "Medium" | "High" | "Critical",\n'
                '  "payment_decision": "APPROVE" | "HOLD_PAYMENT" | "ESCALATE",\n'
                '  "approval_workflow": "Standard AP Review",\n'
                '  "vendor_pattern": "No vendor pattern recalled yet (Cold Start)",\n'
                '  "variance_amount": number,\n'
                '  "detected_issues": [{"title": str, "detail": str, "severity": "Low"|"Medium"|"High"|"Critical", "memory_backed": false}],\n'
                '  "applied_rules": [],\n'
                '  "recommended_action": str,\n'
                '  "draft_email": {"to": str, "cc": "", "subject": str, "body": str},\n'
                '  "confidence_score": integer 35-50,\n'
                '  "estimated_savings": number'
            )
            user_prompt = (
                f"=== INVOICE & PO DATA ===\n{invoice_block}\n\n"
                "=== RECALLED HINDSIGHT MEMORIES ===\n"
                "0 memories recalled (Cold Start baseline).\n\n"
                "Analyze strictly from the invoice and PO numbers above. Return only JSON."
            )

        data, model_used = await self._call_groq_json(system_prompt, user_prompt, temperature=0.1)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        issues: List[DetectedIssue] = []
        for iss in data.get("detected_issues") or []:
            if isinstance(iss, dict):
                issues.append(
                    DetectedIssue(
                        title=str(iss.get("title", "Invoice Finding")),
                        detail=str(iss.get("detail", "")),
                        severity=_normalize_risk_level(iss.get("severity"), variance),
                        memory_backed=bool(iss.get("memory_backed", True)) if has_memories else False,
                    )
                )

        if not issues and variance > 0:
            issues.append(
                DetectedIssue(
                    title="PO Variance Detected",
                    detail=f"Invoice exceeds PO by ${variance:,.2f}.",
                    severity=_normalize_risk_level(None, variance),
                    memory_backed=has_memories,
                )
            )

        raw_email = data.get("draft_email") if isinstance(data.get("draft_email"), dict) else {}

        if not has_memories:
            # Hard Python enforcement for Cold Start: zero hallucinations allowed
            applied_rules: List[str] = []
            for iss in issues:
                iss.memory_backed = False

            raw_to = str(raw_email.get("to") or "").strip()
            invoice_text_lower = invoice_block.lower()
            safe_to = raw_to if (raw_to and raw_to.lower() in invoice_text_lower) else generic_to

            draft_email = DraftEmail(
                to=safe_to,
                cc="",
                subject=str(raw_email.get("subject") or f"Variance Inquiry: Invoice {invoice.invoice_number}"),
                body=str(
                    raw_email.get("body")
                    or (
                        f"Hello Billing Team,\n\nWe are reviewing Invoice {invoice.invoice_number} against "
                        f"{invoice.po_number} ({invoice.payment_terms}) and noted a variance of ${variance:,.2f}. "
                        f"Please share supporting documentation before we process payment.\n\nRegards,\nAccounts Payable"
                    )
                ),
            )

            conf = min(_clamp_confidence(data.get("confidence_score"), 44), 50)
            conf = max(35, conf)
            approval_workflow = "Standard AP Review (No Policy Applied)"
            vendor_pattern = "No vendor pattern recalled yet (0 Hindsight memories)"
            payment_decision = "APPROVE" if variance <= 0 else "HOLD_PAYMENT"
            rec_action = str(
                data.get("recommended_action")
                or (
                    f"Approve {invoice.payment_terms} payment pending standard verification."
                    if variance <= 0
                    else f"Hold payment ({invoice.payment_terms}) and teach OpsMemory once vendor resolution is confirmed."
                )
            )
        else:
            applied_rules = [str(r).strip() for r in (data.get("applied_rules") or []) if str(r).strip()]
            if not applied_rules and variance > 0:
                applied_rules = [
                    (m.context or m.text[:72]).strip()
                    for m in recalled_memories[:3]
                    if (m.context or m.text).strip()
                ]

            draft_email = DraftEmail(
                to=str(raw_email.get("to") or generic_to),
                cc=str(raw_email.get("cc") or ""),
                subject=str(raw_email.get("subject") or f"Invoice {invoice.invoice_number} Review"),
                body=str(raw_email.get("body") or ""),
            )

            conf = _clamp_confidence(data.get("confidence_score"), 94)
            conf = max(88, min(98, conf))
            approval_workflow = str(data.get("approval_workflow") or "").strip() or (
                "Standard AP Review" if variance <= 0 else "Policy-Backed AP Hold"
            )
            vendor_pattern = str(data.get("vendor_pattern") or "").strip() or (
                recalled_memories[0].text.split(" | Involving:")[0]
            )
            payment_decision = _normalize_payment_decision(data.get("payment_decision"), variance)
            rec_action = str(data.get("recommended_action") or "")

        est_savings = 0.0 if variance <= 0 else float(data.get("estimated_savings", variance) or variance)

        return OpsMemoryAnalysisResult(
            risk_level="Low" if variance <= 0 else _normalize_risk_level(data.get("risk_level"), variance),
            payment_decision=payment_decision,
            approval_workflow=approval_workflow,
            vendor_pattern=vendor_pattern,
            variance_amount=round(variance, 2),
            detected_issues=issues,
            applied_rules=applied_rules,
            recommended_action=rec_action,
            draft_email=draft_email,
            confidence_score=conf,
            estimated_savings=round(max(0.0, est_savings), 2),
            recalled_memories=recalled_memories,
            model_used=model_used,
            latency_ms=latency_ms,
        )

    async def analyze_dual(
        self,
        invoice: InvoiceData,
        bank_id: Optional[str] = None,
    ) -> DualAnalyzeResponse:
        target_bank = self.memory_service.resolve_bank_id(bank_id)
        stateless_res, opsmemory_res = await asyncio.gather(
            self._run_stateless(invoice),
            self._run_opsmemory(invoice, target_bank),
        )

        hindsight_status = (
            "connected_with_memories"
            if opsmemory_res.recalled_memories
            else ("connected_cold_start" if self.memory_service.is_configured() else "unconfigured")
        )

        return DualAnalyzeResponse(
            bank_id=target_bank,
            invoice=invoice,
            stateless=stateless_res,
            opsmemory=opsmemory_res,
            confidence_delta=opsmemory_res.confidence_score - stateless_res.confidence_score,
            hindsight_status=hindsight_status,
        )

    async def structure_reflect_playbook(
        self,
        vendor_name: str,
        raw_text: str,
        structured_output: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Ensure Hindsight Reflect output always renders cleanly into structured playbook sections."""
        if isinstance(structured_output, dict) and structured_output.get("playbook_summary"):
            return {
                "playbook_summary": str(structured_output.get("playbook_summary", "")),
                "recurring_traps": [str(x) for x in (structured_output.get("recurring_traps") or [])],
                "escalation_contacts": [str(x) for x in (structured_output.get("escalation_contacts") or [])],
                "negotiation_leverage": [str(x) for x in (structured_output.get("negotiation_leverage") or [])],
                "approval_rules": [str(x) for x in (structured_output.get("approval_rules") or [])],
            }

        if self.is_configured() and raw_text:
            try:
                system_prompt = (
                    "Convert the following Hindsight Reflect intelligence synthesis into a crisp JSON dossier with keys: "
                    '"playbook_summary" (str), "recurring_traps" (list[str]), "escalation_contacts" (list[str]), '
                    '"negotiation_leverage" (list[str]), "approval_rules" (list[str]). '
                    "Use ONLY facts present in the synthesis. Return strictly JSON."
                )
                parsed, _ = await self._call_groq_json(
                    system_prompt,
                    f"Vendor: {vendor_name}\n\nHindsight Reflect Synthesis:\n{raw_text}",
                    temperature=0.05,
                )
                return {
                    "playbook_summary": str(parsed.get("playbook_summary") or raw_text[:400]),
                    "recurring_traps": [str(x) for x in (parsed.get("recurring_traps") or [])],
                    "escalation_contacts": [str(x) for x in (parsed.get("escalation_contacts") or [])],
                    "negotiation_leverage": [str(x) for x in (parsed.get("negotiation_leverage") or [])],
                    "approval_rules": [str(x) for x in (parsed.get("approval_rules") or [])],
                }
            except Exception as exc:
                logger.warning("Playbook structuring fallback: %s", exc)

        return {
            "playbook_summary": raw_text or f"No synthesized memories found yet for {vendor_name}.",
            "recurring_traps": [],
            "escalation_contacts": [],
            "negotiation_leverage": [],
            "approval_rules": [],
        }
