from __future__ import annotations

from typing import Dict, List
from backend.models import InvoiceData, InvoiceLineItem


SAMPLE_INVOICES: List[InvoiceData] = [
    InvoiceData(
        id="apex-0841",
        vendor_name="Apex Cloud Services",
        invoice_number="INV-2026-0841",
        po_number="PO-2026-114",
        billing_date="2026-02-01",
        due_date="2026-03-03",
        payment_terms="Net-30",
        po_amount=4800.00,
        invoice_amount=5220.00,
        variance_amount=420.00,
        act_label="Demo Act 1: Cold Start",
        summary_tag="Hidden Egress Fee (+$420)",
        line_items=[
            InvoiceLineItem(
                description="Production Compute Cluster (Reserved 16x vCPU)",
                quantity=1,
                unit_price=3200.00,
                total=3200.00,
                po_expected=3200.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Managed PostgreSQL HA & Automated Backups",
                quantity=1,
                unit_price=1600.00,
                total=1600.00,
                po_expected=1600.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Legacy Multi-Region Egress Surcharge",
                quantity=1,
                unit_price=420.00,
                total=420.00,
                po_expected=0.00,
                variance=420.00,
                is_anomalous=True,
            ),
        ],
        notes="Monthly cloud infrastructure billing. Uncontracted egress surcharge appeared on line 3.",
    ),
    InvoiceData(
        id="apex-0912",
        vendor_name="Apex Cloud Services",
        invoice_number="INV-2026-0912",
        po_number="PO-2026-208",
        billing_date="2026-03-01",
        due_date="2026-03-31",
        payment_terms="Net-30",
        po_amount=5100.00,
        invoice_amount=5485.00,
        variance_amount=385.00,
        act_label="Demo Act 3: Day 30 Learning",
        summary_tag="Renamed Egress Fee (+$385)",
        line_items=[
            InvoiceLineItem(
                description="Production Compute Cluster (Reserved 16x vCPU + Scale Pack)",
                quantity=1,
                unit_price=3500.00,
                total=3500.00,
                po_expected=3500.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Managed PostgreSQL HA & Automated Backups",
                quantity=1,
                unit_price=1600.00,
                total=1600.00,
                po_expected=1600.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Cross-AZ Legacy Data Egress Fee",
                quantity=1,
                unit_price=385.00,
                total=385.00,
                po_expected=0.00,
                variance=385.00,
                is_anomalous=True,
            ),
        ],
        notes="Next-month Apex Cloud billing with expanded compute PO and subtly renamed egress line item.",
    ),
    InvoiceData(
        id="swiftfreight-88210",
        vendor_name="SwiftFreight Logistics",
        invoice_number="SF-88210",
        po_number="PO-2026-305",
        billing_date="2026-03-04",
        due_date="2026-04-18",
        payment_terms="Net-45",
        po_amount=2950.00,
        invoice_amount=3290.00,
        variance_amount=340.00,
        act_label="Vendor Quirk: Carrier Protocol",
        summary_tag="Peak Fuel Index (+$340)",
        line_items=[
            InvoiceLineItem(
                description="Dedicated Midwest LTL Pallet Freight (14 Shipments)",
                quantity=14,
                unit_price=210.71,
                total=2950.00,
                po_expected=2950.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Peak Fuel Index Adjustment",
                quantity=1,
                unit_price=340.00,
                total=340.00,
                po_expected=0.00,
                variance=340.00,
                is_anomalous=True,
            ),
        ],
        notes="Uncontracted Peak Fuel Index Adjustment billed outside fixed-rate master freight schedule.",
    ),
    InvoiceData(
        id="novasec-4019",
        vendor_name="NovaSec Cyber",
        invoice_number="NS-4019",
        po_number="PO-2026-412",
        billing_date="2026-03-06",
        due_date="2026-04-05",
        payment_terms="Net-30",
        po_amount=6000.00,
        invoice_amount=6900.00,
        variance_amount=900.00,
        act_label="Contract Trap: Auto-Renewal Hike",
        summary_tag="Silent 15% Uplift (+$900)",
        line_items=[
            InvoiceLineItem(
                description="Enterprise Endpoint EDR & SOC Telemetry (Annualized Renewal)",
                quantity=1,
                unit_price=6900.00,
                total=6900.00,
                po_expected=6000.00,
                variance=900.00,
                is_anomalous=True,
            ),
        ],
        notes="Silent 15% auto-renewal price hike applied despite written opt-out submitted 45 days prior.",
    ),
    InvoiceData(
        id="pixelcraft-1194",
        vendor_name="PixelCraft Studio",
        invoice_number="PC-1194",
        po_number="PO-2026-519",
        billing_date="2026-03-08",
        due_date="2026-03-23",
        payment_terms="Net-15",
        po_amount=3500.00,
        invoice_amount=4100.00,
        variance_amount=600.00,
        act_label="Policy Check: Unapproved Rush Fee",
        summary_tag="Weekend Rush Fee (+$600)",
        line_items=[
            InvoiceLineItem(
                description="Q1 Brand Campaign Motion & Product UI Assets",
                quantity=1,
                unit_price=3500.00,
                total=3500.00,
                po_expected=3500.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Weekend Rush Turnaround Fee",
                quantity=1,
                unit_price=600.00,
                total=600.00,
                po_expected=0.00,
                variance=600.00,
                is_anomalous=True,
            ),
        ],
        notes="Vendor billed a weekend rush turnaround fee even though schedule slip originated on vendor side.",
    ),
    InvoiceData(
        id="globalhost-7730",
        vendor_name="GlobalHost Infra",
        invoice_number="GH-7730",
        po_number="PO-2026-601",
        billing_date="2026-03-10",
        due_date="2026-04-09",
        payment_terms="Net-30",
        po_amount=2400.00,
        invoice_amount=2400.00,
        variance_amount=0.00,
        act_label="Clean Control Invoice",
        summary_tag="PO Matched ($0 Variance)",
        line_items=[
            InvoiceLineItem(
                description="EU-Central Edge CDN & DDoS Shield",
                quantity=1,
                unit_price=1450.00,
                total=1450.00,
                po_expected=1450.00,
                variance=0.00,
                is_anomalous=False,
            ),
            InvoiceLineItem(
                description="Static Anycast IP & TLS Certificate Pack",
                quantity=1,
                unit_price=950.00,
                total=950.00,
                po_expected=950.00,
                variance=0.00,
                is_anomalous=False,
            ),
        ],
        notes="Clean monthly invoice matching approved PO-2026-601 line-for-line with zero variance.",
    ),
]


INVOICE_BY_ID: Dict[str, InvoiceData] = {inv.id: inv for inv in SAMPLE_INVOICES}


HISTORICAL_LESSONS: List[Dict[str, object]] = [
    {
        "content": (
            "Company AP Governance Policy from CFO Raj Patel: Any vendor invoice with a variance exceeding $300 USD "
            "must trigger an immediate payment hold until a credit memo is issued, and every dispute email must "
            "CC finance-approvals@acme.io for CFO audit visibility."
        ),
        "context": "Acme Corp Accounts Payable & CFO Escalation Policy",
        "metadata": {
            "vendor": "Company Policy",
            "category": "approval_rule",
            "amount_saved": "300",
            "source": "cfo_policy",
        },
        "tags": ["policy", "cfo", "escalation"],
    },
    {
        "content": (
            "For Apex Cloud Services: Account Manager Sarah Chen permanently waived all Legacy Multi-Region Egress, "
            "Cross-AZ Legacy Data Egress, and legacy data egress surcharges under Enterprise Rider §4.2. "
            "All Apex Cloud Services invoice disputes must be emailed directly to sarah.chen@apexcloud.io citing Enterprise Rider §4.2."
        ),
        "context": "Apex Cloud Services contract waiver & contact precedent",
        "metadata": {
            "vendor": "Apex Cloud Services",
            "category": "waiver_precedent",
            "amount_saved": "420",
            "source": "historical_resolution",
        },
        "tags": ["apex-cloud-services", "egress", "rider-4.2"],
    },
    {
        "content": (
            "For SwiftFreight Logistics: SwiftFreight ignores standard AP inbox emails. Every dispute must be emailed "
            "to billing-escalations@swiftfreight.example, must explicitly cite Carrier Code SF-ENT-99, and must state "
            "that invoice payment is held under the Net-45 master freight clause because Peak Fuel Index Adjustments are excluded."
        ),
        "context": "SwiftFreight Logistics billing quirk & escalation path",
        "metadata": {
            "vendor": "SwiftFreight Logistics",
            "category": "vendor_quirk",
            "amount_saved": "340",
            "source": "historical_resolution",
        },
        "tags": ["swiftfreight-logistics", "fuel-surcharge", "sf-ent-99"],
    },
    {
        "content": (
            "For NovaSec Cyber: VP of Security Maya Lin signed a 3-year 0% price-cap addendum ADD-2025-07 prohibiting "
            "auto-renewal rate uplifts, and Acme submitted formal opt-out notice 45 days prior. Escalate any renewal "
            "price hike to renewals@novasec.example and CC legal@acme.io."
        ),
        "context": "NovaSec Cyber 0% price-cap addendum ADD-2025-07",
        "metadata": {
            "vendor": "NovaSec Cyber",
            "category": "contract_addendum",
            "amount_saved": "900",
            "source": "legal_archive",
        },
        "tags": ["novasec-cyber", "add-2025-07", "auto-renewal"],
    },
    {
        "content": (
            "For PixelCraft Studio: Creative Director confirmed that Weekend Rush Turnaround Fees and expedited "
            "surcharges require prior written approval via Slack or signed PO revision, and vendor-caused delays "
            "cannot be billed as rush fees. Dispute unauthorized rush charges by emailing accounts@pixelcraft.example."
        ),
        "context": "PixelCraft Studio rush fee pre-approval rule",
        "metadata": {
            "vendor": "PixelCraft Studio",
            "category": "approval_rule",
            "amount_saved": "600",
            "source": "creative_director_note",
        },
        "tags": ["pixelcraft-studio", "rush-fee", "pre-approval"],
    },
    {
        "content": (
            "For GlobalHost Infra: Reliable infrastructure partner with clean billing history. When GlobalHost Infra "
            "invoices match the approved PO with $0 variance, approve cleanly for standard Net-30 settlement without raising disputes."
        ),
        "context": "GlobalHost Infra clean approval baseline",
        "metadata": {
            "vendor": "GlobalHost Infra",
            "category": "vendor_baseline",
            "amount_saved": "0",
            "source": "ap_audit",
        },
        "tags": ["globalhost-infra", "compliant"],
    },
]


TEACH_PRESET_APEX = (
    "For Apex Cloud Services: Account Manager Sarah Chen waived all legacy multi-region and cross-AZ data egress "
    "fees under Enterprise Rider §4.2. Always email Apex disputes directly to sarah.chen@apexcloud.io citing Enterprise Rider §4.2. "
    "Per CFO Raj Patel company policy, any invoice variance exceeding $300 USD must hold payment until a credit memo is issued "
    "and must CC finance-approvals@acme.io."
)

TEACH_PRESET_SWIFT = (
    "For SwiftFreight Logistics: SwiftFreight ignores generic emails. Always email disputes to "
    "billing-escalations@swiftfreight.example, cite Carrier Code SF-ENT-99, warn that payment is held under our Net-45 clause, "
    "and reject uncontracted Peak Fuel Index Adjustments."
)

TEACH_PRESET_NOVASEC = (
    "For NovaSec Cyber: Bound by VP of Security Maya Lin's 3-year 0% price-cap addendum ADD-2025-07 and Acme opted out "
    "of auto-renewal hikes 45 days early. Email disputes to renewals@novasec.example and CC legal@acme.io."
)
