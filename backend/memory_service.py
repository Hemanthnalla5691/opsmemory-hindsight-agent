from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from hindsight_client import Hindsight

from backend.models import RecalledMemoryItem
from backend.seed_data import HISTORICAL_LESSONS

logger = logging.getLogger(__name__)

PLACEHOLDER_KEYS = {
    "",
    "your_hindsight_api_key_here",
    "your_groq_api_key_here",
    "changeme",
}


class MemoryService:
    """Wrapper around Hindsight Cloud SDK for Retain, Recall, Reflect, and Bank Isolation."""

    def __init__(self) -> None:
        self.api_url: str = os.getenv("HINDSIGHT_API_URL", "https://api.hindsight.ai").strip() or "https://api.hindsight.ai"
        self.api_key: str = os.getenv("HINDSIGHT_API_KEY", "").strip()
        self.active_bank_id: str = os.getenv("HINDSIGHT_BANK_ID", "opsmemory-demo-bank").strip() or "opsmemory-demo-bank"
        self._client: Optional[Hindsight] = None

    def is_configured(self) -> bool:
        return self.api_key not in PLACEHOLDER_KEYS

    def _get_client(self) -> Hindsight:
        if not self.is_configured():
            raise RuntimeError("HINDSIGHT_API_KEY is not configured in .env")
        if self._client is None:
            self._client = Hindsight(
                base_url=self.api_url,
                api_key=self.api_key,
                timeout=60.0,
            )
        return self._client

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None

    async def aclose(self) -> None:
        if self._client is not None:
            try:
                if hasattr(self._client, "aclose"):
                    await self._client.aclose()
                else:
                    self._client.close()
            except Exception:
                pass
            self._client = None

    def resolve_bank_id(self, bank_id: Optional[str] = None) -> str:
        if bank_id and bank_id.strip():
            return bank_id.strip()
        return self.active_bank_id

    def set_active_bank(self, bank_id: str) -> str:
        cleaned = bank_id.strip()
        if not cleaned:
            raise ValueError("bank_id cannot be empty")
        self.active_bank_id = cleaned
        return self.active_bank_id

    async def create_new_demo_bank(self) -> str:
        short_id = uuid.uuid4().hex[:6]
        new_bank_id = f"opsmemory-demo-{short_id}"
        self.active_bank_id = new_bank_id

        if self.is_configured():
            try:
                client = self._get_client()
                mission = (
                    "Autonomous Accounts Payable & Finance Operations memory bank storing "
                    "vendor billing quirks, contract riders, fee waivers, escalation contacts, "
                    "and CFO approval thresholds."
                )
                retain_mission = (
                    "Extract and preserve every vendor name, exact email address (To and CC), "
                    "contract rider or addendum ID, carrier code, and dollar threshold verbatim."
                )
                if hasattr(client, "acreate_bank"):
                    await client.acreate_bank(
                        bank_id=new_bank_id,
                        name=f"OpsMemory Demo ({short_id})",
                        mission=mission,
                        retain_mission=retain_mission,
                    )
                else:
                    await asyncio.to_thread(
                        client.create_bank,
                        bank_id=new_bank_id,
                        name=f"OpsMemory Demo ({short_id})",
                        mission=mission,
                        retain_mission=retain_mission,
                    )
            except Exception as exc:
                # Bank will still auto-initialize on first retain()
                logger.warning("create_bank non-fatal warning for %s: %s", new_bank_id, exc)

        return new_bank_id

    async def ensure_bank_exists(self, bank_id: str) -> None:
        if not self.is_configured():
            return
        try:
            client = self._get_client()
            mission = (
                "Autonomous Accounts Payable & Finance Operations memory bank storing "
                "vendor billing quirks, contract riders, fee waivers, escalation contacts, "
                "and CFO approval thresholds."
            )
            retain_mission = (
                "Extract and preserve every vendor name, exact email address (To and CC), "
                "contract rider or addendum ID, carrier code, and dollar threshold verbatim."
            )
            if hasattr(client, "acreate_bank"):
                await client.acreate_bank(
                    bank_id=bank_id,
                    name=bank_id,
                    mission=mission,
                    retain_mission=retain_mission,
                )
            else:
                await asyncio.to_thread(
                    client.create_bank,
                    bank_id=bank_id,
                    name=bank_id,
                    mission=mission,
                    retain_mission=retain_mission,
                )
        except Exception as exc:
            logger.debug("ensure_bank_exists info for %s: %s", bank_id, exc)

    async def retain(
        self,
        content: str,
        vendor: Optional[str] = None,
        category: str = "dispute_resolution",
        amount_saved: Optional[float] = None,
        source: str = "human_feedback",
        context: Optional[str] = None,
        bank_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        target_bank = self.resolve_bank_id(bank_id)
        client = self._get_client()
        await self.ensure_bank_exists(target_bank)

        metadata: Dict[str, str] = {
            "category": str(category or "dispute_resolution"),
            "source": str(source or "human_feedback"),
        }
        if vendor:
            metadata["vendor"] = str(vendor)
        if amount_saved is not None:
            metadata["amount_saved"] = str(round(float(amount_saved), 2))

        computed_tags = list(tags or [])
        if vendor:
            slug = vendor.lower().replace(" ", "-")
            if slug not in computed_tags:
                computed_tags.append(slug)
        if category and category not in computed_tags:
            computed_tags.append(category)

        ctx = context or (f"AP dispute rule for {vendor}" if vendor else "Accounts Payable Operations Memory")

        await client.aretain(
            bank_id=target_bank,
            content=content,
            context=ctx,
            metadata=metadata,
            tags=computed_tags or None,
            retain_async=False,
        )
        return {"success": True, "bank_id": target_bank}

    async def seed_historical_lessons(self, bank_id: Optional[str] = None) -> int:
        target_bank = self.resolve_bank_id(bank_id)
        client = self._get_client()
        await self.ensure_bank_exists(target_bank)

        batch_items: List[Dict[str, Any]] = []
        for lesson in HISTORICAL_LESSONS:
            meta_raw = lesson.get("metadata", {})
            meta_str = {str(k): str(v) for k, v in meta_raw.items()} if isinstance(meta_raw, dict) else {}
            batch_items.append(
                {
                    "content": str(lesson["content"]),
                    "context": str(lesson.get("context", "AP Historical Lesson")),
                    "metadata": meta_str,
                    "tags": list(lesson.get("tags", [])),
                }
            )

        if hasattr(client, "aretain_batch"):
            await client.aretain_batch(
                bank_id=target_bank,
                items=batch_items,
                retain_async=False,
            )
        else:
            await asyncio.to_thread(
                client.retain_batch,
                bank_id=target_bank,
                items=batch_items,
                retain_async=False,
            )
        return len(batch_items)

    async def recall(
        self,
        query: str,
        bank_id: Optional[str] = None,
        max_tokens: int = 2048,
        budget: str = "mid",
    ) -> List[RecalledMemoryItem]:
        if not self.is_configured():
            return []
        target_bank = self.resolve_bank_id(bank_id)
        client = self._get_client()
        try:
            response = await client.arecall(
                bank_id=target_bank,
                query=query,
                max_tokens=max_tokens,
                budget=budget,
            )
        except Exception as exc:
            err_lower = str(exc).lower()
            if "404" in err_lower or "not found" in err_lower or "empty" in err_lower:
                return []
            logger.warning("Hindsight recall warning for bank %s: %s", target_bank, exc)
            return []

        items: List[RecalledMemoryItem] = []
        for res in getattr(response, "results", []) or []:
            raw_type = getattr(res, "type", None) or getattr(res, "fact_type", None) or "EXPERIENCE"
            mem_type = str(raw_type).upper()
            if mem_type not in {"WORLD", "EXPERIENCE", "OBSERVATION", "OPINION"}:
                mem_type = "EXPERIENCE"

            scores = getattr(res, "scores", None)
            score_val: Optional[float] = None
            if scores is not None:
                if hasattr(scores, "model_dump"):
                    scores_dict = scores.model_dump()
                elif isinstance(scores, dict):
                    scores_dict = scores
                else:
                    scores_dict = {}
                numeric_scores = [float(v) for v in scores_dict.values() if isinstance(v, (int, float))]
                if numeric_scores:
                    score_val = round(max(numeric_scores), 3)

            metadata = getattr(res, "metadata", None) or {}
            if not isinstance(metadata, dict):
                metadata = {}

            items.append(
                RecalledMemoryItem(
                    text=str(getattr(res, "text", "")).strip(),
                    memory_type=mem_type,
                    context=getattr(res, "context", None),
                    metadata={str(k): v for k, v in metadata.items()},
                    score=score_val,
                )
            )
        return items

    async def recall_for_invoice(
        self,
        vendor_name: str,
        line_descriptions: List[str],
        notes: Optional[str] = None,
        bank_id: Optional[str] = None,
    ) -> List[RecalledMemoryItem]:
        """Run targeted Hindsight recall for both vendor precedents and company AP policies."""
        if not self.is_configured():
            return []
        target_bank = self.resolve_bank_id(bank_id)
        joined_lines = "; ".join(line_descriptions[:6])
        vendor_query = (
            f"Vendor billing quirks, fee waivers, contract riders, escalation contacts, and past disputes "
            f"for {vendor_name}. Invoice line items: {joined_lines}. {notes or ''}"
        )
        policy_query = (
            f"Company Accounts Payable CFO escalation thresholds, payment hold policies, CC rules, "
            f"and approval thresholds applicable to {vendor_name} invoice variances."
        )

        vendor_memories, policy_memories = await asyncio.gather(
            self.recall(query=vendor_query, bank_id=target_bank, max_tokens=2048, budget="mid"),
            self.recall(query=policy_query, bank_id=target_bank, max_tokens=1536, budget="low"),
        )

        target_vendor_norm = vendor_name.strip().lower()
        target_vendor_root = target_vendor_norm.split()[0] if target_vendor_norm else ""
        policy_markers = {"company policy", "general", "cfo policy", "ap policy", ""}

        def _is_relevant_to_vendor(item: RecalledMemoryItem) -> bool:
            meta_vendor = str(item.metadata.get("vendor", "") or "").strip().lower()
            if meta_vendor in policy_markers:
                return True
            if target_vendor_norm and (
                meta_vendor == target_vendor_norm
                or (target_vendor_root and target_vendor_root in meta_vendor)
            ):
                return True
            # If metadata explicitly names another vendor, exclude it unless text mentions target vendor or CFO policy
            txt_lower = item.text.lower()
            if target_vendor_root and target_vendor_root in txt_lower:
                return True
            if "cfo" in txt_lower or "finance-approvals@acme.io" in txt_lower:
                return True
            return False

        # Prioritize WORLD / EXPERIENCE facts first, then OBSERVATION, deduplicated by core statement
        combined = vendor_memories + policy_memories
        combined.sort(key=lambda m: 0 if m.memory_type in {"WORLD", "EXPERIENCE"} else 1)

        deduped: List[RecalledMemoryItem] = []
        seen_cores = set()
        for item in combined:
            if not _is_relevant_to_vendor(item):
                continue
            core = item.text.split(" | Involving:")[0].strip().lower()
            if core and core not in seen_cores:
                seen_cores.add(core)
                deduped.append(item)
            if len(deduped) >= 6:
                break
        return deduped

    async def reflect(
        self,
        vendor_name: str,
        bank_id: Optional[str] = None,
        custom_query: Optional[str] = None,
    ) -> Dict[str, Any]:
        target_bank = self.resolve_bank_id(bank_id)
        client = self._get_client()
        t0 = time.perf_counter()

        query = custom_query or (
            f"Synthesize an executive Accounts Payable Intelligence Playbook for vendor '{vendor_name}'. "
            f"Include: (1) recurring billing traps or hidden fees, (2) preferred escalation contacts and CC rules "
            f"including any company-wide CFO thresholds, (3) contract riders or negotiation leverage, and "
            f"(4) recommended AP approval/hold actions."
        )

        schema = {
            "type": "object",
            "properties": {
                "playbook_summary": {"type": "string"},
                "recurring_traps": {"type": "array", "items": {"type": "string"}},
                "escalation_contacts": {"type": "array", "items": {"type": "string"}},
                "negotiation_leverage": {"type": "array", "items": {"type": "string"}},
                "approval_rules": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "playbook_summary",
                "recurring_traps",
                "escalation_contacts",
                "negotiation_leverage",
                "approval_rules",
            ],
        }

        response = None
        try:
            response = await client.areflect(
                bank_id=target_bank,
                query=query,
                budget="mid",
                context=f"Synthesizing AP vendor intelligence playbook for {vendor_name}",
                response_schema=schema,
                include_facts=True,
            )
        except Exception as exc:
            logger.info("Reflect with response_schema fallback for %s: %s", vendor_name, exc)
            response = await client.areflect(
                bank_id=target_bank,
                query=query,
                budget="mid",
                context=f"Synthesizing AP vendor intelligence playbook for {vendor_name}",
                include_facts=True,
            )

        latency_ms = int((time.perf_counter() - t0) * 1000)
        raw_text = str(getattr(response, "text", "") or "").strip()
        structured = getattr(response, "structured_output", None)
        based_on_raw = getattr(response, "based_on", None)
        if hasattr(based_on_raw, "model_dump"):
            based_on_raw = based_on_raw.model_dump()

        based_on: List[Dict[str, Any]] = []
        if isinstance(based_on_raw, dict):
            for section, entries in based_on_raw.items():
                if isinstance(entries, list):
                    for entry in entries:
                        if hasattr(entry, "model_dump"):
                            d = entry.model_dump()
                        elif isinstance(entry, dict):
                            d = dict(entry)
                        else:
                            d = {"text": str(entry)}
                        d["source_group"] = str(section)
                        based_on.append(d)
        elif isinstance(based_on_raw, list):
            for entry in based_on_raw:
                if hasattr(entry, "model_dump"):
                    based_on.append(entry.model_dump())
                elif isinstance(entry, dict):
                    based_on.append(entry)
                else:
                    based_on.append({"text": str(entry)})

        return {
            "bank_id": target_bank,
            "raw_text": raw_text,
            "structured_output": structured if isinstance(structured, dict) else None,
            "based_on": based_on,
            "latency_ms": latency_ms,
        }

    async def list_memories(
        self,
        bank_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        search_query: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        target_bank = self.resolve_bank_id(bank_id)
        if not self.is_configured():
            return {"bank_id": target_bank, "total": 0, "items": []}

        client = self._get_client()
        normalized_type = memory_type.strip().lower() if memory_type and memory_type.strip().upper() != "ALL" else None
        try:
            res = await client.alist_memories(
                bank_id=target_bank,
                limit=limit,
                offset=offset,
                search_query=search_query or None,
                type=normalized_type,
            )
        except Exception as exc:
            err_lower = str(exc).lower()
            if "404" in err_lower or "not found" in err_lower:
                return {"bank_id": target_bank, "total": 0, "items": []}
            logger.warning("list_memories warning for %s: %s", target_bank, exc)
            return {"bank_id": target_bank, "total": 0, "items": []}

        serialized_items: List[Dict[str, Any]] = []
        for item in getattr(res, "items", []) or []:
            if hasattr(item, "model_dump"):
                d = item.model_dump()
            elif isinstance(item, dict):
                d = dict(item)
            else:
                d = {
                    "id": getattr(item, "id", ""),
                    "text": getattr(item, "text", str(item)),
                    "type": getattr(item, "type", None) or getattr(item, "fact_type", "EXPERIENCE"),
                    "context": getattr(item, "context", ""),
                    "metadata": getattr(item, "metadata", {}) or {},
                    "created_at": str(getattr(item, "created_at", "") or getattr(item, "updated_at", "") or ""),
                }
            # Ensure datetime values are JSON-safe strings and normalize Hindsight MemoryUnitListItem keys
            for k, v in list(d.items()):
                if hasattr(v, "isoformat"):
                    d[k] = v.isoformat()
            d["type"] = str(d.get("type") or d.get("fact_type") or "EXPERIENCE").upper()
            d["created_at"] = str(
                d.get("created_at") or d.get("updated_at") or d.get("mentioned_at") or d.get("var_date") or ""
            )
            serialized_items.append(d)

        total = getattr(res, "total", len(serialized_items))
        return {
            "bank_id": target_bank,
            "total": int(total) if total is not None else len(serialized_items),
            "items": serialized_items,
        }

    async def get_memory_count(self, bank_id: Optional[str] = None) -> int:
        res = await self.list_memories(bank_id=bank_id, limit=1, offset=0)
        return int(res.get("total", 0))

    async def check_connection(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        target_bank = self.resolve_bank_id(bank_id)
        if not self.is_configured():
            return {
                "connected": False,
                "configured": False,
                "memory_count": 0,
                "message": "HINDSIGHT_API_KEY is missing in .env",
            }
        try:
            client = self._get_client()
            res = await client.alist_memories(bank_id=target_bank, limit=1, offset=0)
            total = int(getattr(res, "total", 0) or 0)
            return {
                "connected": True,
                "configured": True,
                "memory_count": total,
                "message": "Hindsight Cloud Connected",
            }
        except Exception as exc:
            err_lower = str(exc).lower()
            if "404" in err_lower or "not found" in err_lower:
                # Fresh demo bank that hasn't had its first retain yet — API credentials still valid
                return {
                    "connected": True,
                    "configured": True,
                    "memory_count": 0,
                    "message": "Hindsight Cloud Connected (Fresh Bank)",
                }
            return {
                "connected": False,
                "configured": True,
                "memory_count": 0,
                "message": f"Hindsight connection error: {exc}",
            }
