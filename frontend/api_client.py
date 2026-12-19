from __future__ import annotations

import os
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx


class APIError(Exception):
    """Human-friendly API error for clean UI banners."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class OpsMemoryClient:
    """Thin synchronous HTTPX client for the OpsMemory FastAPI backend."""

    def __init__(self, base_url: Optional[str] = None, timeout: float = 90.0) -> None:
        self.base_url = (base_url or os.getenv("BACKEND_URL", "http://127.0.0.1:8000")).rstrip("/")
        self.timeout = timeout

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.request(method, url, **kwargs)
        except httpx.ConnectError as exc:
            raise APIError(
                f"Cannot reach OpsMemory backend at {self.base_url}. Make sure FastAPI is running on port 8000.",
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

    def get_bank_status(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        params = {"bank_id": bank_id} if bank_id else None
        return self._request("GET", "/api/bank/status", params=params)

    def new_demo_bank(self) -> Dict[str, Any]:
        return self._request("POST", "/api/bank/new-demo")

    def switch_bank(self, bank_id: str) -> Dict[str, Any]:
        return self._request("POST", "/api/bank/switch", json={"bank_id": bank_id})

    def seed_memories(self, bank_id: Optional[str] = None) -> Dict[str, Any]:
        params = {"bank_id": bank_id} if bank_id else None
        return self._request("POST", "/api/seed", params=params)

    def get_invoices(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/invoices")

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
        return self._request("POST", "/api/analyze", json=payload)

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
        return self._request("POST", "/api/retain", json=payload)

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
        return self._request("GET", "/api/memories", params=params)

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
        return self._request("POST", f"/api/vendors/{encoded}/reflect", json=payload)
