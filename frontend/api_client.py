from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import os
from typing import Any, Callable, Coroutine, Dict, List, Optional, TypeVar
from urllib.parse import quote

import httpx

from backend.agent_service import AgentService
from backend.memory_service import MemoryService
from backend.models import (
    CustomInvoiceRequest,
    DualAnalyzeResponse,
    InvoiceData,
    ReflectResponse,
    build_custom_invoice,
)
from backend.seed_data import INVOICE_BY_ID, SAMPLE_INVOICES

T = TypeVar("T")


class APIError(Exception):
    """Human-friendly API error for clean UI banners."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _run_in_worker_loop(coro_factory: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Execute an async backend coroutine in a dedicated worker thread with its own event loop.

    Avoids asyncio.run() on the Streamlit main thread (which can conflict with Tornado/cloud runtimes).
    """

    def _runner() -> T:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(coro_factory())
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            asyncio.set_event_loop(None)
            loop.close()

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(_runner).result()


class OpsMemoryClient:
    """Standalone-first client for OpsMemory.

    Defaults to Direct In-Process Mode (calling backend services directly in Python) so
    Streamlit Community Cloud works with zero external FastAPI process. When
    USE_FASTAPI_BACKEND=true is set, calls FastAPI over HTTPX and automatically falls
    back to Direct In-Process Mode if BACKEND_URL is unreachable.
    """

    def __init__(self, base_url: Optional[str] = None, timeout: float = 90.0) -> None:
        self.base_url = (base_url or os.getenv("BACKEND_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.timeout = timeout

    def _use_fastapi_backend(self) -> bool:
        return os.getenv("USE_FASTAPI_BACKEND", "").strip().lower() in {"1", "true", "yes"}

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.request(method, url, **kwargs)
        except httpx.ConnectError as exc:
            raise APIError(
                f"Cannot reach OpsMemory backend at {self.base_url}.",
                status_code=None,
            ) from exc
        except httpx.TimeoutException as exc:
            raise APIError(
                "Request to OpsMemory backend timed out while waiting for Hindsight/Groq.",
                status_code=504,
            ) from exc
        except Exception as exc:
            raise APIError(f"Network error contacting backend: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text
            try:
                body = resp.json()
                if isinstance(body, dict) and body.get("detail"):
                    detail = str(body["detail"])
            except Exception:
                pass
            raise APIError(detail, status_code=resp.status_code)

        return resp.json()

    def _call_with_fallback(
        self,
        http_fn: Callable[[], T],
        direct_fn: Callable[[], T],
    ) -> T:
        if not self._use_fastapi_backend():
            return direct_fn()
        try:
            return http_fn()
        except APIError as exc:
            if exc.status_code is None:
                # BACKEND_URL unreachable — fall back seamlessly to Direct In-Process Mode
                return direct_fn()
            raise

    # ------------------------------------------------------------------
    # Direct In-Process Implementations (Session-safe & Thread-safe)
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_target_bank(mem: MemoryService, bank_id: Optional[str]) -> str:
        return mem.resolve_bank_id(bank_id)

    def _direct_get_bank_status(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        async def _task() -> Dict[str, Any]:
            mem = MemoryService()
            agent = AgentService(memory_service=mem)
            try:
                target_bank = self._resolve_target_bank(mem, bank_id)
                conn = await mem.check_connection(target_bank)
                return {
                    "bank_id": target_bank,
                    "hindsight_connected": bool(conn["connected"]),
                    "hindsight_configured": bool(conn["configured"]),
                    "groq_configured": agent.is_configured(),
                    "memory_count": int(conn["memory_count"]),
                    "api_url": mem.api_url,
                    "primary_model": agent.primary_model,
                    "fallback_model": agent.fallback_model,
                    "message": str(conn.get("message", "")),
                }
            finally:
                await mem.aclose()

        return _run_in_worker_loop(_task)

    def _direct_new_demo_bank(self) -> Dict[str, Any]:
        async def _task() -> Dict[str, Any]:
            mem = MemoryService()
            agent = AgentService(memory_service=mem)
            try:
                new_bank = await mem.create_new_demo_bank()
                conn = await mem.check_connection(new_bank)
                return {
                    "bank_id": new_bank,
                    "hindsight_connected": bool(conn["connected"]),
                    "hindsight_configured": bool(conn["configured"]),
                    "groq_configured": agent.is_configured(),
                    "memory_count": 0,
                    "api_url": mem.api_url,
                    "primary_model": agent.primary_model,
                    "fallback_model": agent.fallback_model,
                    "message": f"Fresh isolated Cold Start demo bank created: {new_bank}",
                }
            finally:
                await mem.aclose()

        return _run_in_worker_loop(_task)

    def _direct_switch_bank(self, bank_id: str) -> Dict[str, Any]:
        cleaned = (bank_id or "").strip()
        if not cleaned:
            raise APIError("bank_id cannot be empty", status_code=400)
        res = self._direct_get_bank_status(bank_id=cleaned)
        res["message"] = f"Switched active bank to {cleaned}"
        return res

    def _direct_seed_memories(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        mem_check = MemoryService()
        if not mem_check.is_configured():
            raise APIError(
                "HINDSIGHT_API_KEY is not configured. Add it to .env or Streamlit Secrets to seed Hindsight Cloud.",
                status_code=503,
            )

        async def _task() -> Dict[str, Any]:
            mem = MemoryService()
            try:
                target_bank = self._resolve_target_bank(mem, bank_id)
                seeded = await mem.seed_historical_lessons(bank_id=target_bank)
                count = await mem.get_memory_count(bank_id=target_bank)
                return {
                    "success": True,
                    "bank_id": target_bank,
                    "seeded_count": seeded,
                    "memory_count": max(count, seeded),
                    "message": f"Seeded {seeded} historical AP vendor & CFO lessons into bank '{target_bank}'.",
                }
            finally:
                await mem.aclose()

        try:
            return _run_in_worker_loop(_task)
        except APIError:
            raise
        except Exception as exc:
            raise APIError(f"Hindsight seed error: {exc}", status_code=502) from exc

    def _direct_get_invoices(self) -> List[Dict[str, Any]]:
        return [inv.model_dump() for inv in SAMPLE_INVOICES]

    def _direct_analyze_invoice(
        self,
        invoice_id: Optional[str] = None,
        custom_invoice: Optional[Dict[str, Any]] = None,
        bank_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        agent_check = AgentService(memory_service=MemoryService())
        if not agent_check.is_configured():
            raise APIError(
                "GROQ_API_KEY is not configured. Add it to .env or Streamlit Secrets.",
                status_code=503,
            )

        if custom_invoice is not None:
            invoice: InvoiceData = build_custom_invoice(CustomInvoiceRequest(**custom_invoice))
        elif invoice_id:
            found = INVOICE_BY_ID.get(invoice_id)
            if found is None:
                raise APIError(f"Unknown invoice_id: {invoice_id}", status_code=404)
            invoice = found
        else:
            raise APIError("Provide either invoice_id or custom_invoice.", status_code=400)

        target_bank = MemoryService().resolve_bank_id(bank_id)
        hindsight_configured = MemoryService().is_configured()

        def _run_stateless_worker():
            async def _task():
                mem = MemoryService()
                agent = AgentService(memory_service=mem)
                try:
                    return await agent._run_stateless(invoice)
                finally:
                    await agent.aclose()
                    await mem.aclose()

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(_task())
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                except Exception:
                    pass
                asyncio.set_event_loop(None)
                loop.close()

        def _run_opsmemory_worker():
            async def _task():
                mem = MemoryService()
                agent = AgentService(memory_service=mem)
                try:
                    return await agent._run_opsmemory(invoice, target_bank)
                finally:
                    await agent.aclose()
                    await mem.aclose()

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(_task())
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                except Exception:
                    pass
                asyncio.set_event_loop(None)
                loop.close()

        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                stateless_fut = executor.submit(_run_stateless_worker)
                opsmemory_fut = executor.submit(_run_opsmemory_worker)
                stateless_res = stateless_fut.result()
                opsmemory_res = opsmemory_fut.result()
        except APIError:
            raise
        except Exception as exc:
            raise APIError(f"Analysis failed: {exc}", status_code=502) from exc

        hindsight_status = (
            "connected_with_memories"
            if opsmemory_res.recalled_memories
            else ("connected_cold_start" if hindsight_configured else "unconfigured")
        )

        return DualAnalyzeResponse(
            bank_id=target_bank,
            invoice=invoice,
            stateless=stateless_res,
            opsmemory=opsmemory_res,
            confidence_delta=opsmemory_res.confidence_score - stateless_res.confidence_score,
            hindsight_status=hindsight_status,
        ).model_dump()

    def _direct_retain_memory(
        self,
        content: str,
        vendor: Optional[str] = None,
        category: str = "dispute_resolution",
        amount_saved: Optional[float] = None,
        source: str = "human_feedback",
        context: Optional[str] = None,
        bank_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not MemoryService().is_configured():
            raise APIError(
                "HINDSIGHT_API_KEY is not configured. Add it to .env or Streamlit Secrets to retain memories.",
                status_code=503,
            )

        async def _task() -> Dict[str, Any]:
            mem = MemoryService()
            try:
                target_bank = self._resolve_target_bank(mem, bank_id)
                result = await mem.retain(
                    content=content,
                    vendor=vendor,
                    category=category,
                    amount_saved=amount_saved,
                    source=source,
                    context=context,
                    bank_id=target_bank,
                )
                resolved_bank = result["bank_id"]
                count = await mem.get_memory_count(bank_id=resolved_bank)
                return {
                    "success": True,
                    "bank_id": resolved_bank,
                    "message": f"Memory retained synchronously to Hindsight bank '{resolved_bank}'.",
                    "memory_count": count,
                }
            finally:
                await mem.aclose()

        try:
            return _run_in_worker_loop(_task)
        except APIError:
            raise
        except Exception as exc:
            raise APIError(f"Hindsight retain error: {exc}", status_code=502) from exc

    def _direct_list_memories(
        self,
        bank_id: Optional[str] = None,
        search_query: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        async def _task() -> Dict[str, Any]:
            mem = MemoryService()
            try:
                target_bank = self._resolve_target_bank(mem, bank_id)
                return await mem.list_memories(
                    bank_id=target_bank,
                    limit=limit,
                    offset=0,
                    search_query=search_query,
                    memory_type=memory_type,
                )
            finally:
                await mem.aclose()

        return _run_in_worker_loop(_task)

    def _direct_reflect_vendor(
        self,
        vendor_name: str,
        bank_id: Optional[str] = None,
        query: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not MemoryService().is_configured():
            raise APIError(
                "HINDSIGHT_API_KEY is not configured. Add it to .env or Streamlit Secrets to run Hindsight Reflect.",
                status_code=503,
            )

        async def _task() -> Dict[str, Any]:
            mem = MemoryService()
            agent = AgentService(memory_service=mem)
            try:
                target_bank = self._resolve_target_bank(mem, bank_id)
                raw = await mem.reflect(
                    vendor_name=vendor_name,
                    bank_id=target_bank,
                    custom_query=query,
                )
                structured = await agent.structure_reflect_playbook(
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
                ).model_dump()
            finally:
                await agent.aclose()
                await mem.aclose()

        try:
            return _run_in_worker_loop(_task)
        except APIError:
            raise
        except Exception as exc:
            raise APIError(f"Hindsight reflect error: {exc}", status_code=502) from exc

    # ------------------------------------------------------------------
    # Public Client Methods
    # ------------------------------------------------------------------

    def get_bank_status(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        params = {"bank_id": bank_id} if bank_id else None
        return self._call_with_fallback(
            lambda: self._request("GET", "/api/bank/status", params=params),
            lambda: self._direct_get_bank_status(bank_id=bank_id),
        )

    def new_demo_bank(self) -> Dict[str, Any]:
        return self._call_with_fallback(
            lambda: self._request("POST", "/api/bank/new-demo"),
            self._direct_new_demo_bank,
        )

    def switch_bank(self, bank_id: str) -> Dict[str, Any]:
        return self._call_with_fallback(
            lambda: self._request("POST", "/api/bank/switch", json={"bank_id": bank_id}),
            lambda: self._direct_switch_bank(bank_id=bank_id),
        )

    def seed_memories(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        params = {"bank_id": bank_id} if bank_id else None
        return self._call_with_fallback(
            lambda: self._request("POST", "/api/seed", params=params),
            lambda: self._direct_seed_memories(bank_id=bank_id),
        )

    def get_invoices(self) -> List[Dict[str, Any]]:
        return self._call_with_fallback(
            lambda: self._request("GET", "/api/invoices"),
            self._direct_get_invoices,
        )

    def analyze_invoice(
        self,
        invoice_id: Optional[str] = None,
        custom_invoice: Optional[Dict[str, Any]] = None,
        bank_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"bank_id": bank_id}
        if custom_invoice is not None:
            payload["custom_invoice"] = custom_invoice
        else:
            payload["invoice_id"] = invoice_id

        return self._call_with_fallback(
            lambda: self._request("POST", "/api/analyze", json=payload),
            lambda: self._direct_analyze_invoice(
                invoice_id=invoice_id,
                custom_invoice=custom_invoice,
                bank_id=bank_id,
            ),
        )

    def retain_memory(
        self,
        content: str,
        vendor: Optional[str] = None,
        category: str = "dispute_resolution",
        amount_saved: Optional[float] = None,
        source: str = "human_feedback",
        context: Optional[str] = None,
        bank_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "content": content,
            "vendor": vendor,
            "category": category,
            "amount_saved": amount_saved,
            "source": source,
            "context": context,
            "bank_id": bank_id,
        }
        return self._call_with_fallback(
            lambda: self._request("POST", "/api/retain", json=payload),
            lambda: self._direct_retain_memory(
                content=content,
                vendor=vendor,
                category=category,
                amount_saved=amount_saved,
                source=source,
                context=context,
                bank_id=bank_id,
            ),
        )

    def list_memories(
        self,
        bank_id: Optional[str] = None,
        search_query: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {"limit": limit}
        if bank_id:
            params["bank_id"] = bank_id
        if search_query:
            params["search_query"] = search_query
        if memory_type and memory_type != "ALL":
            params["memory_type"] = memory_type

        return self._call_with_fallback(
            lambda: self._request("GET", "/api/memories", params=params),
            lambda: self._direct_list_memories(
                bank_id=bank_id,
                search_query=search_query,
                memory_type=memory_type,
                limit=limit,
            ),
        )

    def reflect_vendor(
        self,
        vendor_name: str,
        bank_id: Optional[str] = None,
        query: Optional[str] = None,
    ) -> Dict[str, Any]:
        encoded = quote(vendor_name, safe="")
        payload: Dict[str, Any] = {"bank_id": bank_id}
        if query:
            payload["query"] = query

        return self._call_with_fallback(
            lambda: self._request("POST", f"/api/vendors/{encoded}/reflect", json=payload),
            lambda: self._direct_reflect_vendor(
                vendor_name=vendor_name,
                bank_id=bank_id,
                query=query,
            ),
        )
