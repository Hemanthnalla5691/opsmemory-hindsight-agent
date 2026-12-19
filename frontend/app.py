from __future__ import annotations

import html
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from dotenv import load_dotenv

from backend.seed_data import SAMPLE_INVOICES, TEACH_PRESET_APEX
from frontend.api_client import APIError, OpsMemoryClient
from frontend.components import (
    render_empty_audit_preview,
    render_ledger_body,
    render_memory_pill,
    render_memory_vault_table,
    render_opsmemory_card,
    render_setup_banner,
    render_stateless_card,
    render_step_card,
    render_system_architecture,
    render_top_brand,
    render_vendor_playbook,
)

STYLE_PATH = Path(__file__).resolve().parent / "assets" / "style.css"


def _init_state() -> None:
    # Each visitor session receives an isolated Hindsight demo bank ID in st.session_state
    # so concurrent judges on Streamlit Community Cloud never overwrite each other's state.
    default_bank = f"opsmemory-demo-{uuid.uuid4().hex[:6]}"
    defaults: Dict[str, Any] = {
        "active_bank_id": default_bank,
        "selected_invoice_id": "apex-0841",
        "custom_mode": False,
        "demo_step": 1,
        "teach_drawer_open": False,
        "analysis_result": None,
        "teach_text": "",
        "teach_vendor": "Apex Cloud Services",
        "teach_category": "waiver_precedent",
        "teach_amount": 420.0,
        "last_retain_msg": "",
        "last_error": "",
        "playbook_result": None,
        "vault_cache": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _fetch_status_and_invoices(
    client: OpsMemoryClient,
) -> tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], Optional[str]]:
    backend_error: Optional[str] = None
    status: Optional[Dict[str, Any]] = None
    invoices: List[Dict[str, Any]] = []

    try:
        status = client.get_bank_status(bank_id=st.session_state["active_bank_id"])
        st.session_state["active_bank_id"] = status["bank_id"]
    except APIError as exc:
        backend_error = exc.message

    try:
        invoices = client.get_invoices()
    except APIError:
        invoices = [inv.model_dump() for inv in SAMPLE_INVOICES]

    return status, invoices, backend_error


def _build_custom_preview(
    vendor_name: str,
    invoice_number: str,
    po_number: str,
    payment_terms: str,
    po_amount: float,
    invoice_amount: float,
    lines_text: str,
    notes: str,
) -> Dict[str, Any]:
    raw_lines = [ln.strip() for ln in lines_text.splitlines() if ln.strip()] or ["Line item"]
    preview_lines = []
    variance_total = round(float(invoice_amount) - float(po_amount), 2)
    for idx, ln in enumerate(raw_lines):
        is_last = idx == len(raw_lines) - 1
        m_amt = re.search(r"\$\s*([\d,]+(?:\.\d{1,2})?)\s*$", ln)
        if m_amt:
            ltot = round(float(m_amt.group(1).replace(",", "")), 2)
        elif len(raw_lines) == 1:
            ltot = float(invoice_amount)
        elif is_last and variance_total > 0:
            ltot = variance_total
        elif idx == 0:
            ltot = float(po_amount)
        else:
            ltot = 0.0
        lvar = variance_total if (is_last and variance_total > 0) else 0.0
        po_exp = float(po_amount) if len(raw_lines) == 1 else (0.0 if (is_last and variance_total > 0) else ltot)
        preview_lines.append(
            {
                "description": ln,
                "po_expected": po_exp,
                "total": ltot,
                "variance": lvar,
                "is_anomalous": is_last and variance_total > 0,
            }
        )

    return {
        "vendor_name": vendor_name,
        "invoice_number": invoice_number,
        "po_number": po_number,
        "payment_terms": payment_terms,
        "billing_date": "2026-03-15",
        "due_date": "2026-04-14",
        "po_amount": float(po_amount),
        "invoice_amount": float(invoice_amount),
        "variance_amount": variance_total,
        "act_label": "Custom Live Invoice",
        "line_items": preview_lines,
        "notes": notes,
    }


def run_app() -> None:
    if STYLE_PATH.exists():
        st.markdown(f"<style>{STYLE_PATH.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

    _init_state()
    client = OpsMemoryClient()

    status, invoices, backend_error = _fetch_status_and_invoices(client)
    invoice_map = {inv["id"]: inv for inv in invoices}
    active_bank_id = (status or {}).get("bank_id") or st.session_state["active_bank_id"]

    # ------------------------------------------------------------------
    # Top Navigation Bar (Single Aligned Row)
    # ------------------------------------------------------------------
    nav_brand, nav_pill, nav_seed, nav_reset = st.columns(
        [4.6, 3.0, 1.2, 1.2], gap="small", vertical_alignment="center"
    )
    with nav_brand:
        st.markdown(render_top_brand(), unsafe_allow_html=True)

    with nav_pill:
        st.markdown(render_memory_pill(status, active_bank_id), unsafe_allow_html=True)

    with nav_seed:
        if st.button("Seed History", key="btn_seed_history", use_container_width=True):
            try:
                seed_res = client.seed_memories(bank_id=active_bank_id)
                st.session_state["vault_cache"] = None
                st.session_state["last_error"] = ""
                st.toast(seed_res.get("message", "Historical lessons seeded."))
                st.rerun()
            except APIError as exc:
                st.session_state["last_error"] = exc.message
                st.rerun()

    with nav_reset:
        if st.button("Reset Bank", key="btn_reset_bank", use_container_width=True):
            try:
                new_status = client.new_demo_bank()
                st.session_state["active_bank_id"] = new_status["bank_id"]
                st.session_state["analysis_result"] = None
                st.session_state["playbook_result"] = None
                st.session_state["vault_cache"] = None
                st.session_state["teach_drawer_open"] = False
                st.session_state["demo_step"] = 1
                st.session_state["last_retain_msg"] = ""
                st.session_state["last_error"] = ""
                st.toast(f"Fresh bank created: {new_status['bank_id']}")
                st.rerun()
            except APIError as exc:
                st.session_state["last_error"] = exc.message
                st.rerun()

    st.markdown('<div style="height:0.55rem;"></div>', unsafe_allow_html=True)

    # ------------------------------------------------------------------
    # Guided 3-Step Demo Stepper
    # ------------------------------------------------------------------
    active_step = int(st.session_state.get("demo_step", 1))
    s1_col, s2_col, s3_col = st.columns(3, gap="medium")

    with s1_col:
        st.markdown(
            render_step_card(
                "Step 01 · Cold Start (Day 1)",
                "Fresh bank · Zero memory baseline",
                "Create isolated bank and audit Apex #INV-2026-0841 with 0 memories.",
                is_active=(active_step == 1),
            ),
            unsafe_allow_html=True,
        )
        if st.button("Run Step 01 · Cold Start", key="btn_step_1", use_container_width=True):
            try:
                new_status = client.new_demo_bank()
                fresh_bank = new_status["bank_id"]
                st.session_state["active_bank_id"] = fresh_bank
                st.session_state["selected_invoice_id"] = "apex-0841"
                st.session_state["custom_mode"] = False
                st.session_state["teach_drawer_open"] = False
                st.session_state["demo_step"] = 1
                st.session_state["last_retain_msg"] = ""
                st.session_state["vault_cache"] = None
                st.session_state["last_error"] = ""
                with st.spinner("Running Cold Start audit on Apex #INV-2026-0841..."):
                    res = client.analyze_invoice(invoice_id="apex-0841", bank_id=fresh_bank)
                st.session_state["analysis_result"] = res
                st.toast("Step 01 complete: 0 memories recalled.")
                st.rerun()
            except APIError as exc:
                st.session_state["last_error"] = exc.message
                st.rerun()

    with s2_col:
        st.markdown(
            render_step_card(
                "Step 02 · Teach Exception",
                "Save vendor waiver & CFO workflow to Hindsight",
                "Pre-fill Sarah Chen Rider §4.2 waiver & CFO >$300 CC rule in inline drawer.",
                is_active=(active_step == 2),
            ),
            unsafe_allow_html=True,
        )
        if st.button("Open Step 02 · Teach Exception", key="btn_step_2", use_container_width=True):
            st.session_state["demo_step"] = 2
            st.session_state["teach_drawer_open"] = True
            st.session_state["teach_text"] = TEACH_PRESET_APEX
            st.session_state["teach_vendor"] = "Apex Cloud Services"
            st.session_state["teach_category"] = "waiver_precedent"
            st.session_state["teach_amount"] = 420.0
            st.session_state["last_error"] = ""
            st.toast("Teach Exception drawer opened below.")
            st.rerun()

    with s3_col:
        st.markdown(
            render_step_card(
                "Step 03 · Day 30 Proof",
                "New invoice · Automatic recall & routing",
                "Audit Apex #INV-2026-0912 to verify renamed fee catch, To/CC, and confidence jump.",
                is_active=(active_step == 3),
            ),
            unsafe_allow_html=True,
        )
        if st.button("Run Step 03 · Day 30 Proof", key="btn_step_3", use_container_width=True):
            try:
                st.session_state["selected_invoice_id"] = "apex-0912"
                st.session_state["custom_mode"] = False
                st.session_state["teach_drawer_open"] = False
                st.session_state["demo_step"] = 3
                st.session_state["last_error"] = ""
                with st.spinner("Auditing Apex #INV-2026-0912 with Hindsight recall..."):
                    res = client.analyze_invoice(invoice_id="apex-0912", bank_id=active_bank_id)
                st.session_state["analysis_result"] = res
                st.toast("Step 03 complete: Day 30 recall applied.")
                st.rerun()
            except APIError as exc:
                st.session_state["last_error"] = exc.message
                st.rerun()

    setup_html = render_setup_banner(status, backend_error)
    if setup_html:
        st.markdown(setup_html, unsafe_allow_html=True)

    if st.session_state.get("last_error"):
        st.error(st.session_state["last_error"])

    # ------------------------------------------------------------------
    # 3 Clean Tabs
    # ------------------------------------------------------------------
    tab_workbench, tab_vault, tab_arch = st.tabs(
        ["Invoice Audit Workbench", "Memory Vault & Vendor Playbooks", "System Architecture"]
    )

    # ==================================================================
    # TAB 1: Invoice Audit Workbench (2-Row Horizontal Master-Detail)
    # ==================================================================
    with tab_workbench:
        # ROW 1: FULL-WIDTH COMPACT INVOICE & PO LEDGER CARD
        with st.container(border=True):
            ctrl_sel, ctrl_tog, ctrl_run, ctrl_teach = st.columns(
                [4.3, 1.35, 1.65, 1.7], gap="small", vertical_alignment="center"
            )

            with ctrl_tog:
                custom_toggle = st.toggle(
                    "Custom Invoice",
                    value=bool(st.session_state.get("custom_mode", False)),
                    key="toggle_custom_inv",
                )
                st.session_state["custom_mode"] = custom_toggle

            custom_payload: Optional[Dict[str, Any]] = None
            active_invoice_doc: Dict[str, Any] = {}

            with ctrl_sel:
                if not custom_toggle:
                    inv_ids = [inv["id"] for inv in invoices]
                    if st.session_state["selected_invoice_id"] not in inv_ids and inv_ids:
                        st.session_state["selected_invoice_id"] = inv_ids[0]

                    def _fmt_inv(iid: str) -> str:
                        d = invoice_map[iid]
                        terms = d.get("payment_terms", "Net-30")
                        return f"{d['vendor_name']} — #{d['invoice_number']} ({terms} · {d.get('summary_tag', '')})"

                    chosen_id = st.selectbox(
                        "Select Invoice",
                        options=inv_ids,
                        index=inv_ids.index(st.session_state["selected_invoice_id"]) if inv_ids else 0,
                        format_func=_fmt_inv,
                        label_visibility="collapsed",
                        key="select_invoice_id",
                    )
                    st.session_state["selected_invoice_id"] = chosen_id
                    active_invoice_doc = invoice_map[chosen_id]
                else:
                    st.markdown(
                        '<div style="font-size:0.86rem;font-weight:600;color:#0F172A;padding:0.35rem 0;">'
                        "Custom Invoice Entry Mode</div>",
                        unsafe_allow_html=True,
                    )

            with ctrl_run:
                run_audit_clicked = st.button(
                    "Run Dual Audit", type="primary", key="btn_run_dual_audit", use_container_width=True
                )

            with ctrl_teach:
                drawer_label = "Close Drawer" if st.session_state.get("teach_drawer_open") else "+ Teach Exception"
                if st.button(drawer_label, key="btn_toggle_teach_drawer", use_container_width=True):
                    st.session_state["teach_drawer_open"] = not bool(st.session_state.get("teach_drawer_open"))
                    if st.session_state["teach_drawer_open"]:
                        st.session_state["demo_step"] = 2
                    st.rerun()

            # Inline Custom Invoice Form (only when toggled)
            if custom_toggle:
                cf1, cf2, cf3, cf4, cf5, cf6 = st.columns([1.8, 1.2, 1.1, 0.9, 1.0, 1.0], gap="small")
                c_vendor = cf1.text_input("Vendor", value="Apex Cloud Services")
                c_inv_no = cf2.text_input("Invoice #", value="INV-2026-0999")
                c_po_no = cf3.text_input("PO #", value="PO-2026-500")
                c_terms = cf4.selectbox("Terms", options=["Net-30", "Net-45", "Net-15"], index=0)
                c_po_amt = cf5.number_input("PO ($)", min_value=0.0, value=4000.0, step=100.0)
                c_inv_amt = cf6.number_input("Invoiced ($)", min_value=0.0, value=4450.0, step=50.0)

                cl1, cl2 = st.columns([1.6, 1.0], gap="small")
                c_lines = cl1.text_area(
                    "Line Items (one per line)",
                    value="Managed Cloud Compute — $4,000\nCross-AZ Legacy Data Egress Fee — $450",
                    height=68,
                )
                c_notes = cl2.text_area(
                    "Notes",
                    value="Uncontracted egress surcharge added to monthly cloud infrastructure invoice.",
                    height=68,
                )
                custom_payload = {
                    "vendor_name": c_vendor,
                    "invoice_number": c_inv_no,
                    "po_number": c_po_no,
                    "payment_terms": c_terms,
                    "po_amount": float(c_po_amt),
                    "invoice_amount": float(c_inv_amt),
                    "line_items_text": c_lines,
                    "notes": c_notes,
                }
                active_invoice_doc = _build_custom_preview(
                    c_vendor, c_inv_no, c_po_no, c_terms, float(c_po_amt), float(c_inv_amt), c_lines, c_notes
                )

            # Handle Run Dual Audit click now that custom_payload / selected_invoice_id are resolved
            if run_audit_clicked:
                try:
                    with st.spinner("Running Dual Audit (Stateless AI vs. OpsMemory)..."):
                        if custom_toggle and custom_payload is not None:
                            res = client.analyze_invoice(custom_invoice=custom_payload, bank_id=active_bank_id)
                        else:
                            res = client.analyze_invoice(
                                invoice_id=st.session_state["selected_invoice_id"],
                                bank_id=active_bank_id,
                            )
                    st.session_state["analysis_result"] = res
                    st.session_state["last_error"] = ""
                    st.rerun()
                except APIError as exc:
                    st.session_state["last_error"] = exc.message
                    st.rerun()

            # Inline Teach Exception Drawer (right inside Row 1 — never buried at bottom)
            if st.session_state.get("teach_drawer_open"):
                st.markdown(
                    """
                    <div class="om-drawer-head">
                      <span class="om-drawer-title">Inline Teach Exception Drawer &mdash; Retain Rule to Hindsight</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                td_left, td_right = st.columns([2.35, 1.0], gap="medium")
                with td_left:
                    teach_input = st.text_area(
                        "Vendor Waiver, Escalation Contact, or Approval Rule",
                        key="teach_text",
                        height=96,
                        placeholder="Enter a vendor waiver, contract rider, escalation email, or CFO approval threshold...",
                    )
                with td_right:
                    teach_vendor = st.text_input("Vendor / Scope", key="teach_vendor")
                    tc1, tc2 = st.columns(2, gap="small")
                    teach_cat = tc1.selectbox(
                        "Category",
                        options=["waiver_precedent", "approval_rule", "vendor_quirk", "contract_addendum", "dispute_resolution"],
                        key="teach_category",
                    )
                    teach_amt = tc2.number_input("Saved ($)", min_value=0.0, step=50.0, key="teach_amount")

                tb1, tb2, tb3, _sp = st.columns([1.4, 1.3, 0.9, 2.4], gap="small")
                with tb1:
                    if st.button("Load Apex Rider §4.2 Preset", key="btn_load_preset", use_container_width=True):
                        st.session_state["teach_text"] = TEACH_PRESET_APEX
                        st.session_state["teach_vendor"] = "Apex Cloud Services"
                        st.session_state["teach_category"] = "waiver_precedent"
                        st.session_state["teach_amount"] = 420.0
                        st.rerun()
                with tb2:
                    if st.button("Save to Hindsight", type="primary", key="btn_save_hindsight", use_container_width=True):
                        if not teach_input.strip():
                            st.warning("Enter a rule before saving to Hindsight.")
                        else:
                            try:
                                with st.spinner("Retaining rule synchronously to Hindsight..."):
                                    retain_res = client.retain_memory(
                                        content=teach_input.strip(),
                                        vendor=teach_vendor.strip() or None,
                                        category=teach_cat,
                                        amount_saved=float(teach_amt),
                                        source="human_feedback",
                                        bank_id=active_bank_id,
                                    )
                                st.session_state["vault_cache"] = None
                                st.session_state["last_error"] = ""
                                st.session_state["demo_step"] = 3
                                st.session_state["last_retain_msg"] = (
                                    f"Saved to Hindsight bank {retain_res['bank_id']} "
                                    f"({retain_res.get('memory_count', 0)} memories stored). Ready for Step 03 · Day 30 Proof."
                                )
                                st.toast("Saved synchronously to Hindsight.")
                                st.rerun()
                            except APIError as exc:
                                st.session_state["last_error"] = exc.message
                                st.rerun()
                with tb3:
                    if st.button("Hide Drawer", key="btn_hide_drawer", use_container_width=True):
                        st.session_state["teach_drawer_open"] = False
                        st.rerun()

            if st.session_state.get("last_retain_msg"):
                st.markdown(
                    f'<div class="om-banner-ok">{html.escape(str(st.session_state["last_retain_msg"]))}</div>',
                    unsafe_allow_html=True,
                )

            # Row 1 Body: 68% Line-Item Table / 32% Financial Summary Panel
            if active_invoice_doc:
                st.markdown(render_ledger_body(active_invoice_doc), unsafe_allow_html=True)

        st.markdown('<div style="height:0.65rem;"></div>', unsafe_allow_html=True)

        # ROW 2: BALANCED 50% / 50% SIDE-BY-SIDE COMPARISON ARENA
        res_data = st.session_state.get("analysis_result")
        if res_data:
            inv_meta = res_data.get("invoice", {}) or {}
            inv_terms = str(inv_meta.get("payment_terms") or active_invoice_doc.get("payment_terms") or "Net-30")
            stateless_res = res_data["stateless"]
            opsmemory_res = res_data["opsmemory"]

            arena_left, arena_right = st.columns(2, gap="medium")
            with arena_left:
                st.markdown(
                    render_stateless_card(stateless_res, payment_terms=inv_terms),
                    unsafe_allow_html=True,
                )

            with arena_right:
                st.markdown(
                    render_opsmemory_card(
                        opsmemory_res,
                        bank_id=res_data.get("bank_id", active_bank_id),
                        payment_terms=inv_terms,
                        stateless_conf=int(stateless_res.get("confidence_score", 0) or 0),
                    ),
                    unsafe_allow_html=True,
                )
                em = opsmemory_res.get("draft_email", {}) or {}
                copy_block = (
                    f"To: {em.get('to', '')}\n"
                    f"CC: {em.get('cc', '')}\n"
                    f"Subject: {em.get('subject', '')}\n\n"
                    f"{em.get('body', '')}"
                )
                with st.expander("One-Click Copy Dispute Email", expanded=False):
                    st.code(copy_block, language="text")
        else:
            st.markdown(render_empty_audit_preview(), unsafe_allow_html=True)

    # ==================================================================
    # TAB 2: Memory Vault & Vendor Playbooks (55% / 45%)
    # ==================================================================
    with tab_vault:
        vault_col, playbook_col = st.columns([0.55, 0.45], gap="large")

        with vault_col:
            st.markdown(
                '<div style="font-size:0.96rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">'
                "Searchable Memory Ledger</div>",
                unsafe_allow_html=True,
            )
            vf1, vf2 = st.columns([2.4, 0.7], gap="small", vertical_alignment="center")
            search_q = vf1.text_input(
                "Search Memories",
                placeholder="Search vendor, rider, email, or rule...",
                label_visibility="collapsed",
            )
            refresh_clicked = vf2.button("Refresh", key="btn_refresh_vault", use_container_width=True)

            if st.session_state.get("vault_cache") is None or refresh_clicked or search_q:
                try:
                    vault_res = client.list_memories(
                        bank_id=active_bank_id,
                        search_query=search_q.strip() or None,
                        memory_type=None,
                        limit=100,
                    )
                    st.session_state["vault_cache"] = vault_res
                except APIError as exc:
                    st.warning(exc.message)
                    vault_res = {"bank_id": active_bank_id, "total": 0, "items": []}
            else:
                vault_res = st.session_state["vault_cache"]

            raw_items = vault_res.get("items", [])

            # Vendor & Category filter pills
            vendor_options = sorted(
                {
                    str((it.get("metadata") or {}).get("vendor") or "General")
                    for it in raw_items
                    if isinstance(it.get("metadata"), dict)
                }
            )
            cat_options = sorted(
                {
                    str((it.get("metadata") or {}).get("category") or "policy")
                    for it in raw_items
                    if isinstance(it.get("metadata"), dict)
                }
            )

            pf1, pf2 = st.columns(2, gap="small")
            selected_vendor_pills = pf1.pills(
                "Vendor Filter (leave empty for all)",
                options=vendor_options,
                selection_mode="multi",
                key="vault_vendor_pills",
            ) if vendor_options else []
            selected_cat_pills = pf2.pills(
                "Category Filter (leave empty for all)",
                options=cat_options,
                selection_mode="multi",
                key="vault_cat_pills",
            ) if cat_options else []

            filtered_items = []
            for it in raw_items:
                meta = it.get("metadata") if isinstance(it.get("metadata"), dict) else {}
                v_val = str(meta.get("vendor") or "General")
                c_val = str(meta.get("category") or "policy")
                if selected_vendor_pills and v_val not in selected_vendor_pills:
                    continue
                if selected_cat_pills and c_val not in selected_cat_pills:
                    continue
                filtered_items.append(it)

            st.caption(
                f"Showing {len(filtered_items)} of {vault_res.get('total', len(raw_items))} memories in {active_bank_id}"
            )
            st.markdown(render_memory_vault_table(filtered_items), unsafe_allow_html=True)

        with playbook_col:
            st.markdown(
                '<div style="font-size:0.96rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">'
                "Vendor Playbook Synthesizer</div>",
                unsafe_allow_html=True,
            )
            vendors = [
                "Apex Cloud Services",
                "SwiftFreight Logistics",
                "NovaSec Cyber",
                "PixelCraft Studio",
                "GlobalHost Infra",
            ]
            pv1, pv2 = st.columns([1.5, 1.1], gap="small", vertical_alignment="center")
            chosen_vendor = pv1.selectbox(
                "Choose Vendor", options=vendors, label_visibility="collapsed", key="select_playbook_vendor"
            )
            if pv2.button("Reflect Playbook", type="primary", key="btn_reflect_playbook", use_container_width=True):
                try:
                    with st.spinner(f"Running Hindsight reflect() for {chosen_vendor}..."):
                        pb = client.reflect_vendor(vendor_name=chosen_vendor, bank_id=active_bank_id)
                    st.session_state["playbook_result"] = pb
                except APIError as exc:
                    st.error(exc.message)

            if st.session_state.get("playbook_result"):
                st.markdown(render_vendor_playbook(st.session_state["playbook_result"]), unsafe_allow_html=True)
            else:
                st.markdown(
                    """
                    <div class="om-empty">
                      Select a vendor and click <strong>Reflect Playbook</strong> to synthesize Recurring Traps,
                      Payment Terms Leverage, and Escalation Contacts from Hindsight.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # ==================================================================
    # TAB 3: System Architecture
    # ==================================================================
    with tab_arch:
        st.markdown(render_system_architecture(), unsafe_allow_html=True)


if __name__ == "__main__":
    st.set_page_config(
        page_title="OpsMemory | Self-Learning AP Agent",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    load_dotenv(ROOT_DIR / ".env")
    try:
        secrets_obj = st.secrets
        for _k in (
            "HINDSIGHT_API_KEY",
            "HINDSIGHT_API_URL",
            "HINDSIGHT_BANK_ID",
            "GROQ_API_KEY",
            "GROQ_PRIMARY_MODEL",
            "GROQ_FALLBACK_MODEL",
            "USE_FASTAPI_BACKEND",
            "BACKEND_URL",
        ):
            if _k in secrets_obj and secrets_obj[_k]:
                os.environ[_k] = str(secrets_obj[_k]).strip()
    except Exception:
        pass
    run_app()
