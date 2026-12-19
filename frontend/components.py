from __future__ import annotations

import html
import textwrap
from typing import Any, Dict, List, Optional


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _clean_html(raw: str) -> str:
    """Strip leading indentation and blank lines so Streamlit renders HTML/SVG cleanly."""
    lines = [line.lstrip() for line in textwrap.dedent(raw).splitlines() if line.strip()]
    return "\n".join(lines)


def _format_decision_label(decision: str) -> str:
    mapping = {
        "APPROVE": "APPROVE",
        "HOLD_PAYMENT": "HOLD PAYMENT",
        "ESCALATE": "ESCALATE",
    }
    return mapping.get(str(decision or "").upper(), "HOLD PAYMENT")


def _decision_tag_class(decision: str) -> str:
    norm = str(decision or "").upper()
    if norm == "APPROVE":
        return "om-tag-emerald"
    if norm == "ESCALATE":
        return "om-tag-rose"
    return "om-tag-amber"


def _risk_tag_class(risk: str) -> str:
    norm = str(risk or "").strip().title()
    if norm in {"High", "Critical"}:
        return "om-tag-rose"
    if norm == "Low":
        return "om-tag-emerald"
    return "om-tag-amber"


def render_top_brand() -> str:
    return _clean_html(
        """
        <div class="om-topnav">
          <div class="om-brand-group">
            <svg width="28" height="28" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="OpsMemory">
              <rect width="28" height="28" rx="7" fill="#4F46E5"/>
              <path d="M8.5 14C8.5 10.9624 10.9624 8.5 14 8.5C17.0376 8.5 19.5 10.9624 19.5 14C19.5 17.0376 17.0376 19.5 14 19.5" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round"/>
              <circle cx="14" cy="14" r="2.6" fill="#FFFFFF"/>
              <path d="M8.5 19.5L11.8 16.2" stroke="#C7D2FE" stroke-width="2" stroke-linecap="round"/>
            </svg>
            <span class="om-brand-name">OpsMemory</span>
            <span class="om-brand-sep"></span>
            <span class="om-brand-sub">Self-Learning Accounts Payable Agent</span>
          </div>
        </div>
        """
    )


def render_memory_pill(status: Optional[Dict[str, Any]], fallback_bank: str) -> str:
    bank_id = (status or {}).get("bank_id") or fallback_bank
    mem_count = int((status or {}).get("memory_count", 0) or 0)
    connected = bool((status or {}).get("hindsight_connected"))
    configured = bool((status or {}).get("hindsight_configured"))

    if connected:
        dot_cls = "om-dot-ok"
    elif configured:
        dot_cls = "om-dot-warn"
    else:
        dot_cls = "om-dot-err"

    mem_label = "1 Memory" if mem_count == 1 else f"{mem_count} Memories"
    return _clean_html(
        f"""
        <div style="display:flex;justify-content:flex-end;">
          <div class="om-mem-pill">
            <span class="om-dot {dot_cls}"></span>
            <span>Hindsight</span>
            <span style="color:#94A3B8;">&middot;</span>
            <span class="mono">{_esc(bank_id)}</span>
            <span style="color:#94A3B8;">&middot;</span>
            <span class="mono" style="color:#0F172A;font-weight:600;">{_esc(mem_label)}</span>
          </div>
        </div>
        """
    )


def render_setup_banner(status: Optional[Dict[str, Any]], backend_error: Optional[str] = None) -> str:
    issues: List[str] = []
    if backend_error:
        issues.append(f"<strong>Backend unreachable:</strong> {_esc(backend_error)}")
    if status is not None:
        if not status.get("hindsight_configured"):
            issues.append("<strong>Missing HINDSIGHT_API_KEY:</strong> Add your Hindsight Cloud key to <code>.env</code> or Streamlit Secrets.")
        elif not status.get("hindsight_connected"):
            issues.append(f"<strong>Hindsight connection issue:</strong> {_esc(status.get('message', 'Check HINDSIGHT_API_URL and key.'))}")
        if not status.get("groq_configured"):
            issues.append("<strong>Missing GROQ_API_KEY:</strong> Add your Groq API key to <code>.env</code> or Streamlit Secrets to run dual audits.")

    if not issues:
        return ""

    return _clean_html(
        f"""
        <div class="om-banner-warn">
          {'<br/>'.join(issues)}
        </div>
        """
    )


def render_step_card(step_label: str, title: str, subtitle: str, is_active: bool) -> str:
    active_cls = " active" if is_active else ""
    return _clean_html(
        f"""
        <div class="om-step-card{active_cls}">
          <div class="om-step-kicker">{_esc(step_label)}</div>
          <div class="om-step-title">{_esc(title)}</div>
          <div class="om-step-desc">{_esc(subtitle)}</div>
        </div>
        """
    )


def render_ledger_body(invoice: Dict[str, Any]) -> str:
    po_amt = float(invoice.get("po_amount", 0.0) or 0.0)
    inv_amt = float(invoice.get("invoice_amount", 0.0) or 0.0)
    variance = float(invoice.get("variance_amount", inv_amt - po_amt) or 0.0)
    terms = str(invoice.get("payment_terms") or "Net-30")
    var_cls = "variance" if variance > 0 else "clean"
    var_sign = "+" if variance > 0 else ""

    rows_html: List[str] = []
    for item in invoice.get("line_items", []):
        is_anom = bool(item.get("is_anomalous"))
        row_cls = "variance-row" if is_anom else ""
        item_var = float(item.get("variance", 0.0) or 0.0)
        po_exp = item.get("po_expected")
        po_txt = f"${float(po_exp):,.2f}" if po_exp is not None else "--"
        total_val = float(item.get("total", 0.0) or 0.0)
        if item_var > 0:
            delta_html = f'<span class="om-tag om-tag-rose mono">+${item_var:,.2f}</span>'
        else:
            delta_html = '<span class="mono" style="color:#64748B;">$0.00</span>'
        desc_text = str(item.get("description", ""))
        rows_html.append(
            f'<tr class="{row_cls}">'
            f'<td title="{_esc(desc_text)}">{_esc(desc_text)}</td>'
            f'<td class="num mono">{po_txt}</td>'
            f'<td class="num mono">${total_val:,.2f}</td>'
            f'<td class="num">{delta_html}</td>'
            f"</tr>"
        )

    notes = str(invoice.get("notes") or "").strip()
    delta_badge = (
        f'<span class="om-tag om-tag-rose mono">+${variance:,.2f} Variance</span>'
        if variance > 0
        else '<span class="om-tag om-tag-emerald mono">$0.00 Matched</span>'
    )

    return _clean_html(
        f"""
        <div class="om-ledger-grid">
          <div class="om-table-wrap">
            <table class="om-table">
              <colgroup>
                <col style="width:52%;"/>
                <col style="width:16%;"/>
                <col style="width:16%;"/>
                <col style="width:16%;"/>
              </colgroup>
              <thead>
                <tr>
                  <th>Description</th>
                  <th class="num">PO Amount</th>
                  <th class="num">Billed</th>
                  <th class="num">Variance</th>
                </tr>
              </thead>
              <tbody>
                {''.join(rows_html)}
              </tbody>
            </table>
          </div>

          <div class="om-summary-panel">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem;flex-wrap:wrap;">
                <div class="om-summary-vendor">{_esc(invoice.get("vendor_name", ""))}</div>
                <span class="om-tag om-tag-slate mono">{_esc(terms)}</span>
              </div>
              <div class="om-summary-meta">
                Invoice <span class="mono" style="color:#0F172A;">{_esc(invoice.get("invoice_number", ""))}</span>
                &middot; PO <span class="mono" style="color:#0F172A;">{_esc(invoice.get("po_number", ""))}</span><br/>
                Billed {_esc(invoice.get("billing_date", ""))} &middot; Due {_esc(invoice.get("due_date", ""))}
              </div>
            </div>

            <div class="om-summary-metrics">
              <div class="om-metric-box">
                <div class="om-metric-lbl">PO Total</div>
                <div class="om-metric-val">${po_amt:,.2f}</div>
              </div>
              <div class="om-metric-box">
                <div class="om-metric-lbl">Billed</div>
                <div class="om-metric-val">${inv_amt:,.2f}</div>
              </div>
              <div class="om-metric-box {var_cls}">
                <div class="om-metric-lbl">Delta</div>
                <div class="om-metric-val">{var_sign}${variance:,.2f}</div>
              </div>
            </div>

            <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;flex-wrap:wrap;">
              {delta_badge}
              <span style="font-size:0.74rem;color:#64748B;">{_esc(invoice.get("act_label") or "AP Audit Item")}</span>
            </div>

            {f'<div class="om-ledger-notes">{_esc(notes)}</div>' if notes else ''}
          </div>
        </div>
        """
    )


def render_empty_audit_preview() -> str:
    return _clean_html(
        """
        <div class="om-preview-card">
          <div class="om-preview-head">
            <div>
              <div class="om-arena-title">Ready to Benchmark Stateless AI vs. OpsMemory</div>
              <div class="om-arena-sub">Click <strong>Run Dual Audit</strong> above or launch <strong>Step 01 &middot; Cold Start</strong> to evaluate all 5 Accounts Payable pillars side-by-side.</div>
            </div>
            <span class="om-tag om-tag-indigo">5 AP Pillars Covered</span>
          </div>
          <div class="om-pillar-grid">
            <div class="om-pillar-item">
              <div class="om-pillar-title">1. Vendor Patterns</div>
              <div class="om-pillar-desc">Detects recurring billing quirks and renamed surcharges across monthly invoices.</div>
            </div>
            <div class="om-pillar-item">
              <div class="om-pillar-title">2. Payment Terms</div>
              <div class="om-pillar-desc">Enforces Net-15 / Net-30 / Net-45 terms with clear APPROVE, HOLD, or ESCALATE decisions.</div>
            </div>
            <div class="om-pillar-item">
              <div class="om-pillar-title">3. Common Discrepancies</div>
              <div class="om-pillar-desc">Flags uncontracted fees, fuel adjustments, silent auto-renewal hikes, and rush fees.</div>
            </div>
            <div class="om-pillar-item">
              <div class="om-pillar-title">4. Approval Workflows</div>
              <div class="om-pillar-desc">Triggers CFO &amp; Legal CC routing thresholds only when backed by verified company rules.</div>
            </div>
            <div class="om-pillar-item">
              <div class="om-pillar-title">5. Past Exceptions</div>
              <div class="om-pillar-desc">Cites exact Hindsight recalled waivers, contacts, and vendor playbooks via reflect().</div>
            </div>
          </div>
        </div>
        """
    )


def render_stateless_card(stateless: Dict[str, Any], payment_terms: str = "Net-30") -> str:
    conf = int(stateless.get("confidence_score", 0) or 0)
    risk = str(stateless.get("risk_level", "Medium"))
    decision = str(stateless.get("payment_decision", "HOLD_PAYMENT"))
    workflow = str(stateless.get("approval_workflow") or "No policy applied")
    email = stateless.get("draft_email", {}) or {}

    issues_html = "".join(
        f'<li><strong>{_esc(iss.get("title", ""))}:</strong> {_esc(iss.get("detail", ""))}</li>'
        for iss in stateless.get("detected_issues", [])
    )

    return _clean_html(
        f"""
        <div class="om-arena-card stateless">
          <div class="om-arena-head">
            <div>
              <h3 class="om-arena-title">Standard AI (Stateless &middot; 0 Memories)</h3>
              <div class="om-arena-sub">Raw invoice &amp; PO only &middot; No vendor history</div>
            </div>
            <div class="om-pill-row">
              <span class="om-tag {_risk_tag_class(risk)}">{_esc(risk)} Risk</span>
              <span class="om-tag {_decision_tag_class(decision)}">{_esc(_format_decision_label(decision))} &middot; {_esc(payment_terms)}</span>
            </div>
          </div>

          <div class="om-conf-wrap">
            <div class="om-conf-top">
              <span style="color:#64748B;font-weight:500;">Decision Confidence</span>
              <span class="mono" style="color:#0F172A;font-weight:700;">{conf}%</span>
            </div>
            <div class="om-conf-track">
              <div class="om-conf-fill-slate" style="width:{conf}%;"></div>
            </div>
          </div>

          <div class="om-subblock">
            <div class="om-section-label">Discrepancy Summary</div>
            <ul class="om-list">
              {issues_html or '<li>No discrepancies flagged.</li>'}
            </ul>
          </div>

          <div class="om-subblock">
            <div class="om-section-label">Workflow Routing</div>
            <div class="om-policy-box">
              <span class="om-tag om-tag-slate">{_esc(workflow)}</span>
              <div style="margin-top:0.35rem;font-size:0.78rem;color:#64748B;">
                {_esc(stateless.get("recommended_action", ""))}
              </div>
            </div>
          </div>

          <div class="om-subblock">
            <div class="om-section-label">Draft Email Preview</div>
            <div class="om-email-box">
              <div class="om-email-meta">
                <div><strong>To:</strong> <span class="mono">{_esc(email.get("to", ""))}</span></div>
                <div><strong>CC:</strong> <span class="mono">{_esc(email.get("cc") or "(none)")}</span></div>
                <div><strong>Subject:</strong> {_esc(email.get("subject", ""))}</div>
              </div>
              <div class="om-email-body">{_esc(email.get("body", ""))}</div>
            </div>
          </div>
        </div>
        """
    )


def render_opsmemory_card(
    opsmemory: Dict[str, Any],
    bank_id: str,
    payment_terms: str = "Net-30",
    stateless_conf: Optional[int] = None,
) -> str:
    conf = int(opsmemory.get("confidence_score", 0) or 0)
    risk = str(opsmemory.get("risk_level", "Medium"))
    decision = str(opsmemory.get("payment_decision", "HOLD_PAYMENT"))
    savings = float(opsmemory.get("estimated_savings", 0.0) or 0.0)
    recalled = opsmemory.get("recalled_memories", []) or []
    applied_rules = opsmemory.get("applied_rules", []) or []
    workflow = str(opsmemory.get("approval_workflow") or "Standard AP Review")
    vendor_pattern = str(opsmemory.get("vendor_pattern") or "")
    email = opsmemory.get("draft_email", {}) or {}

    if savings > 0:
        savings_badge = f'<span class="om-tag om-tag-emerald mono">+${savings:,.2f} Protected</span>'
    else:
        savings_badge = '<span class="om-tag om-tag-emerald">Approved &middot; $0 Variance</span>'

    if stateless_conf is not None and len(recalled) > 0:
        conf_label = f"{stateless_conf}% &rarr; {conf}%"
    else:
        conf_label = f"{conf}%"

    if recalled:
        trace_cards = "".join(
            f'<div class="om-trace-card">'
            f'<span class="om-tag om-tag-indigo" style="margin-right:0.4rem;">{_esc(m.get("memory_type", "EXPERIENCE"))}</span>'
            f'{_esc(str(m.get("text", "")).split(" | Involving:")[0])}'
            f"</div>"
            for m in recalled
        )
    else:
        trace_cards = (
            f'<div class="om-trace-muted">'
            f'0 memories recalled &mdash; Day 1 baseline (<span class="mono">{_esc(bank_id)}</span>). '
            f'Use <strong>+ Teach Exception</strong> to save a vendor waiver or approval rule.'
            f"</div>"
        )

    if recalled:
        rules_pills = "".join(
            f'<span class="om-tag om-tag-emerald" style="margin:0.15rem 0.3rem 0.1rem 0;">{_esc(rule)}</span>'
            for rule in applied_rules
        )
        policy_block = (
            f'<div class="om-policy-box">'
            f'<div style="display:flex;flex-wrap:wrap;gap:0.35rem;align-items:center;margin-bottom:0.35rem;">'
            f'<span class="om-tag om-tag-indigo">{_esc(workflow)}</span>'
            f"</div>"
            f'{f"<div style=margin-bottom:0.35rem;>{rules_pills}</div>" if rules_pills else ""}'
            f'{f"<div style=font-size:0.78rem;color:#334155;margin-bottom:0.25rem;><strong>Vendor Pattern:</strong> {_esc(vendor_pattern)}</div>" if vendor_pattern else ""}'
            f'<div style="font-size:0.78rem;color:#475569;">{_esc(opsmemory.get("recommended_action", ""))}</div>'
            f"</div>"
        )
    else:
        policy_block = (
            f'<div class="om-trace-muted">'
            f'<span class="om-tag om-tag-slate" style="margin-bottom:0.3rem;">{_esc(workflow)}</span><br/>'
            f'No memory-backed waivers or CFO routing rules triggered on Cold Start.'
            f"</div>"
        )

    issues_html = "".join(
        f'<li><strong>{_esc(iss.get("title", ""))}:</strong> {_esc(iss.get("detail", ""))}</li>'
        for iss in opsmemory.get("detected_issues", [])
    )

    return _clean_html(
        f"""
        <div class="om-arena-card hindsight">
          <div class="om-arena-head">
            <div>
              <h3 class="om-arena-title">OpsMemory Agent (Powered by Hindsight)</h3>
              <div class="om-arena-sub">{len(recalled)} recalled memories &middot; Persistent AP intelligence</div>
            </div>
            <div class="om-pill-row">
              {savings_badge}
              <span class="om-tag {_risk_tag_class(risk)}">{_esc(risk)} Risk</span>
              <span class="om-tag {_decision_tag_class(decision)}">{_esc(_format_decision_label(decision))} &middot; {_esc(payment_terms)}</span>
            </div>
          </div>

          <div class="om-conf-wrap">
            <div class="om-conf-top">
              <span style="color:#4F46E5;font-weight:600;">Decision Confidence</span>
              <span class="mono" style="color:#0F172A;font-weight:700;">{conf_label}</span>
            </div>
            <div class="om-conf-track">
              <div class="om-conf-fill-indigo" style="width:{conf}%;"></div>
            </div>
          </div>

          <div class="om-subblock">
            <div class="om-section-label">1. Hindsight Memory Trace</div>
            {trace_cards}
          </div>

          <div class="om-subblock">
            <div class="om-section-label">2. Triggered AP Policies &amp; Approval Workflow</div>
            {policy_block}
          </div>

          <div class="om-subblock">
            <div class="om-section-label">Detected Discrepancies</div>
            <ul class="om-list">
              {issues_html or '<li>No discrepancies flagged.</li>'}
            </ul>
          </div>

          <div class="om-subblock">
            <div class="om-section-label">3. Ready-to-Send Dispute Email</div>
            <div class="om-email-box">
              <div class="om-email-meta">
                <div><strong>To:</strong> <span class="mono">{_esc(email.get("to", ""))}</span></div>
                <div><strong>CC:</strong> <span class="mono">{_esc(email.get("cc") or "(none)")}</span></div>
                <div><strong>Subject:</strong> {_esc(email.get("subject", ""))}</div>
              </div>
              <div class="om-email-body">{_esc(email.get("body", ""))}</div>
            </div>
          </div>
        </div>
        """
    )


def render_memory_vault_table(items: List[Dict[str, Any]]) -> str:
    if not items:
        return _clean_html(
            """
            <div class="om-empty">
              No matching memories found in this bank. Click <strong>Seed History</strong> in the top bar or open <strong>+ Teach Exception</strong> in the Workbench.
            </div>
            """
        )

    rows: List[str] = []
    for item in items:
        m_type = str(item.get("type") or item.get("fact_type") or "EXPERIENCE").upper()
        if m_type not in {"WORLD", "EXPERIENCE", "OBSERVATION", "OPINION"}:
            m_type = "EXPERIENCE"
        text = str(item.get("text", "")).split(" | Involving:")[0].strip()
        meta = item.get("metadata") or {}
        vendor = meta.get("vendor", "General") if isinstance(meta, dict) else "General"
        category = meta.get("category", "policy") if isinstance(meta, dict) else "policy"
        created = str(item.get("created_at") or item.get("updated_at") or item.get("mentioned_at") or "")[:10]

        rows.append(
            f"<tr>"
            f'<td><span class="om-tag om-tag-indigo">{_esc(m_type)}</span></td>'
            f"<td>{_esc(text)}</td>"
            f'<td style="white-space:nowrap;color:#0F172A;font-weight:500;">{_esc(vendor)}</td>'
            f'<td><span class="om-tag om-tag-slate">{_esc(category)}</span></td>'
            f'<td class="mono" style="white-space:nowrap;color:#64748B;">{_esc(created or "--")}</td>'
            f"</tr>"
        )

    return _clean_html(
        f"""
        <table class="om-vault-table">
          <thead>
            <tr>
              <th>Type</th>
              <th>Memory</th>
              <th>Vendor Scope</th>
              <th>Category</th>
              <th>Date</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows)}
          </tbody>
        </table>
        """
    )


def render_vendor_playbook(reflect_data: Dict[str, Any]) -> str:
    vendor = reflect_data.get("vendor_name", "Vendor")
    summary = reflect_data.get("playbook_summary", "")

    def _bullets(entries: List[str], empty_text: str) -> str:
        if not entries:
            return f'<ul class="om-list"><li style="color:#64748B;">{_esc(empty_text)}</li></ul>'
        lis = "".join(f"<li>{_esc(x)}</li>" for x in entries)
        return f'<ul class="om-list">{lis}</ul>'

    traps = _bullets(reflect_data.get("recurring_traps", []), "None recorded yet.")
    leverage = _bullets(reflect_data.get("negotiation_leverage", []), "No contract leverage recorded yet.")
    contacts = _bullets(reflect_data.get("escalation_contacts", []), "No escalation contacts recorded yet.")
    rules = _bullets(reflect_data.get("approval_rules", []), "Standard AP policy applies.")

    return _clean_html(
        f"""
        <div class="om-arena-card hindsight" style="margin-top:0.5rem;">
          <div class="om-arena-head">
            <div>
              <h3 class="om-arena-title">{_esc(vendor)} &mdash; Executive Brief</h3>
              <div class="om-arena-sub">Synthesized live via Hindsight <code>reflect()</code></div>
            </div>
            <span class="om-tag om-tag-indigo">Hindsight Reflect</span>
          </div>
          <div style="font-size:0.84rem;line-height:1.55;color:#334155;">
            {_esc(summary)}
          </div>
          <div class="om-playbook-grid">
            <div class="om-playbook-box">
              <h4>Recurring Traps</h4>
              {traps}
            </div>
            <div class="om-playbook-box">
              <h4>Payment Terms Leverage</h4>
              {leverage}
            </div>
            <div class="om-playbook-box">
              <h4>Escalation Contacts</h4>
              {contacts}
            </div>
            <div class="om-playbook-box">
              <h4>Approval Workflows</h4>
              {rules}
            </div>
          </div>
        </div>
        """
    )


def render_system_architecture() -> str:
    return _clean_html(
        """
        <div class="om-arch-card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1rem;flex-wrap:wrap;gap:0.5rem;">
            <div>
              <h3 class="om-arena-title">OpsMemory Learning Architecture</h3>
              <div class="om-arena-sub">Closed-loop Accounts Payable intelligence powered by Hindsight Cloud &amp; Groq</div>
            </div>
            <span class="om-tag om-tag-indigo">Recall &rarr; Audit &rarr; Retain &rarr; Reflect</span>
          </div>
          <svg viewBox="0 0 1120 260" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="OpsMemory System Architecture">
            <defs>
              <marker id="arrowSlate" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
                <path d="M0,1 L7,4 L0,7 Z" fill="#64748B"/>
              </marker>
              <marker id="arrowIndigo" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
                <path d="M0,1 L7,4 L0,7 Z" fill="#4F46E5"/>
              </marker>
            </defs>
            <rect x="16" y="42" width="152" height="92" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
            <text x="92" y="72" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="#64748B">01 INPUT</text>
            <text x="92" y="96" text-anchor="middle" font-family="Inter, sans-serif" font-size="14" font-weight="700" fill="#0F172A">Invoice</text>
            <text x="92" y="116" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#64748B">PO + Line Items + Terms</text>
            <line x1="168" y1="88" x2="202" y2="88" stroke="#64748B" stroke-width="1.8" marker-end="url(#arrowSlate)"/>
            <rect x="204" y="42" width="160" height="92" rx="12" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.8"/>
            <text x="284" y="72" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="#4F46E5">02 MEMORY</text>
            <text x="284" y="96" text-anchor="middle" font-family="Inter, sans-serif" font-size="14" font-weight="700" fill="#0F172A">Hindsight Recall</text>
            <text x="284" y="116" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#4338CA">Waivers &amp; CFO Policies</text>
            <line x1="364" y1="88" x2="398" y2="88" stroke="#4F46E5" stroke-width="1.8" marker-end="url(#arrowIndigo)"/>
            <rect x="400" y="42" width="152" height="92" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
            <text x="476" y="72" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="#64748B">03 INFERENCE</text>
            <text x="476" y="96" text-anchor="middle" font-family="Inter, sans-serif" font-size="14" font-weight="700" fill="#0F172A">Groq Audit</text>
            <text x="476" y="116" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#64748B">gpt-oss-120b + fallback</text>
            <line x1="552" y1="88" x2="586" y2="88" stroke="#64748B" stroke-width="1.8" marker-end="url(#arrowSlate)"/>
            <rect x="588" y="42" width="160" height="92" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
            <text x="668" y="72" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="#059669">04 ACTION</text>
            <text x="668" y="96" text-anchor="middle" font-family="Inter, sans-serif" font-size="14" font-weight="700" fill="#0F172A">Human Resolution</text>
            <text x="668" y="116" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#64748B">Hold, Dispute, Teach</text>
            <line x1="748" y1="88" x2="782" y2="88" stroke="#4F46E5" stroke-width="1.8" marker-end="url(#arrowIndigo)"/>
            <rect x="784" y="42" width="154" height="92" rx="12" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.8"/>
            <text x="861" y="72" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="#4F46E5">05 LEARN</text>
            <text x="861" y="96" text-anchor="middle" font-family="Inter, sans-serif" font-size="14" font-weight="700" fill="#0F172A">Hindsight Retain</text>
            <text x="861" y="116" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#4338CA">Sync Fact Extraction</text>
            <line x1="938" y1="88" x2="964" y2="88" stroke="#4F46E5" stroke-width="1.8" marker-end="url(#arrowIndigo)"/>
            <rect x="966" y="42" width="138" height="92" rx="12" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.8"/>
            <text x="1035" y="72" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="600" fill="#4F46E5">06 SYNTHESIZE</text>
            <text x="1035" y="96" text-anchor="middle" font-family="Inter, sans-serif" font-size="14" font-weight="700" fill="#0F172A">Hindsight Reflect</text>
            <text x="1035" y="116" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" fill="#4338CA">Vendor Playbooks</text>
            <path d="M 861 134 L 861 206 L 284 206 L 284 140" fill="none" stroke="#4F46E5" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#arrowIndigo)"/>
            <rect x="458" y="191" width="230" height="28" rx="6" fill="#FFFFFF" stroke="#C7D2FE" stroke-width="1.2"/>
            <text x="573" y="209" text-anchor="middle" font-family="Inter, sans-serif" font-size="11.5" font-weight="600" fill="#4F46E5">Next Invoice Automatically Improves</text>
          </svg>
        </div>
        <div class="om-flow-grid">
          <div class="om-flow-step">
            <span class="om-flow-num">01 &middot; Recall</span>
            <h3 class="om-flow-title">Retrieve Precedents</h3>
            <p class="om-flow-desc">Before auditing, OpsMemory runs parallel Hindsight <code>arecall</code> queries for vendor waivers and company-wide CFO policies.</p>
          </div>
          <div class="om-flow-step">
            <span class="om-flow-num">02 &middot; Audit</span>
            <h3 class="om-flow-title">Dual-Engine Groq</h3>
            <p class="om-flow-desc">Groq benchmarks a stateless baseline against OpsMemory side-by-side, enforcing strict zero-hallucination Cold Start guards.</p>
          </div>
          <div class="om-flow-step">
            <span class="om-flow-num">03 &middot; Retain</span>
            <h3 class="om-flow-title">Synchronous Learning</h3>
            <p class="om-flow-desc">Analyst feedback saves via <code>aretain(..., retain_async=False)</code> so exact emails, riders, and thresholds apply immediately.</p>
          </div>
          <div class="om-flow-step">
            <span class="om-flow-num">04 &middot; Reflect</span>
            <h3 class="om-flow-title">Vendor Playbooks</h3>
            <p class="om-flow-desc">On demand, Hindsight <code>areflect</code> consolidates vendor history into recurring traps, payment-term leverage, and contacts.</p>
          </div>
        </div>
        """
    )
