"""
Data processing and normalization layer.
Handles messy real-world data: missing values, inconsistent formats,
date parsing, numeric extraction, and more.
"""

import logging
import re
from datetime import date, datetime
from typing import Any, Optional

from .models import DataQualityNote, Deal, WorkOrder

logger = logging.getLogger(__name__)

# ─── Column Name Mapping ─────────────────────────────────────────────────────
# Maps Monday.com column titles (which may vary) to our internal field names.
# Uses fuzzy matching to handle slight naming differences.

DEAL_COLUMN_MAP = {
    "deal name": "deal_name",
    "deal_name": "deal_name",
    "name": "deal_name",
    "owner code": "owner_code",
    "owner_code": "owner_code",
    "owner": "owner_code",
    "client code": "client_code",
    "client_code": "client_code",
    "client": "client_code",
    "deal status": "deal_status",
    "deal_status": "deal_status",
    "status": "deal_status",
    "close date (a)": "close_date_actual",
    "close date": "close_date_actual",
    "close_date": "close_date_actual",
    "closure probability": "closure_probability",
    "closure_probability": "closure_probability",
    "probability": "closure_probability",
    "masked deal value": "deal_value",
    "deal value": "deal_value",
    "deal_value": "deal_value",
    "value": "deal_value",
    "tentative close date": "tentative_close_date",
    "tentative_close_date": "tentative_close_date",
    "deal stage": "deal_stage",
    "deal_stage": "deal_stage",
    "stage": "deal_stage",
    "product deal": "product_deal",
    "product_deal": "product_deal",
    "product": "product_deal",
    "sector/service": "sector",
    "sector": "sector",
    "service": "sector",
    "created date": "created_date",
    "created_date": "created_date",
    "created": "created_date",
}

WORK_ORDER_COLUMN_MAP = {
    "deal name masked": "deal_name",
    "deal name": "deal_name",
    "deal_name": "deal_name",
    "name": "deal_name",
    "customer name code": "customer_code",
    "customer code": "customer_code",
    "customer_code": "customer_code",
    "serial #": "serial_number",
    "serial number": "serial_number",
    "serial": "serial_number",
    "nature of work": "nature_of_work",
    "nature_of_work": "nature_of_work",
    "last executed month of recurring project": "last_executed_month",
    "last executed month": "last_executed_month",
    "execution status": "execution_status",
    "execution_status": "execution_status",
    "data delivery date": "data_delivery_date",
    "data_delivery_date": "data_delivery_date",
    "date of po/loi": "date_of_po",
    "date of po": "date_of_po",
    "date_of_po": "date_of_po",
    "document type": "document_type",
    "document_type": "document_type",
    "probable start date": "probable_start_date",
    "probable_start_date": "probable_start_date",
    "start date": "probable_start_date",
    "probable end date": "probable_end_date",
    "probable_end_date": "probable_end_date",
    "end date": "probable_end_date",
    "bd/kam personnel code": "bd_personnel_code",
    "bd personnel code": "bd_personnel_code",
    "bd_personnel_code": "bd_personnel_code",
    "personnel code": "bd_personnel_code",
    "sector": "sector",
    "type of work": "type_of_work",
    "type_of_work": "type_of_work",
    "is any skylark software platform part of the client deliverables in this deal?": "skylark_platform",
    "skylark platform": "skylark_platform",
    "skylark_platform": "skylark_platform",
    "skylark software": "skylark_platform",
    "last invoice date": "last_invoice_date",
    "last_invoice_date": "last_invoice_date",
    "latest invoice no.": "latest_invoice_no",
    "latest invoice no": "latest_invoice_no",
    "invoice no": "latest_invoice_no",
    "amount in rupees (excl of gst) (masked)": "amount_excl_gst",
    "amount excl gst": "amount_excl_gst",
    "amount_excl_gst": "amount_excl_gst",
    "amount in rupees (incl of gst) (masked)": "amount_incl_gst",
    "amount incl gst": "amount_incl_gst",
    "amount_incl_gst": "amount_incl_gst",
    "billed value in rupees (excl of gst.) (masked)": "billed_excl_gst",
    "billed excl gst": "billed_excl_gst",
    "billed_excl_gst": "billed_excl_gst",
    "billed value in rupees (incl of gst.) (masked)": "billed_incl_gst",
    "billed incl gst": "billed_incl_gst",
    "billed_incl_gst": "billed_incl_gst",
    "collected amount in rupees (incl of gst.) (masked)": "collected_amount",
    "collected amount": "collected_amount",
    "collected_amount": "collected_amount",
    "amount to be billed in rs. (exl. of gst) (masked)": "amount_to_bill_excl_gst",
    "amount to bill excl gst": "amount_to_bill_excl_gst",
    "amount_to_bill_excl_gst": "amount_to_bill_excl_gst",
    "amount to be billed in rs. (incl. of gst) (masked)": "amount_to_bill_incl_gst",
    "amount to bill incl gst": "amount_to_bill_incl_gst",
    "amount_to_bill_incl_gst": "amount_to_bill_incl_gst",
    "amount receivable (masked)": "amount_receivable",
    "amount receivable": "amount_receivable",
    "amount_receivable": "amount_receivable",
    "ar priority account": "ar_priority",
    "ar priority": "ar_priority",
    "ar_priority": "ar_priority",
    "quantity by ops": "quantity_ops",
    "quantity_ops": "quantity_ops",
    "quantities as per po": "quantity_po",
    "quantity_po": "quantity_po",
    "quantity billed (till date)": "quantity_billed",
    "quantity billed": "quantity_billed",
    "quantity_billed": "quantity_billed",
    "balance in quantity": "balance_quantity",
    "balance quantity": "balance_quantity",
    "balance_quantity": "balance_quantity",
    "invoice status": "invoice_status",
    "invoice_status": "invoice_status",
    "expected billing month": "expected_billing_month",
    "expected_billing_month": "expected_billing_month",
    "actual billing month": "actual_billing_month",
    "actual_billing_month": "actual_billing_month",
    "actual collection month": "actual_collection_month",
    "actual_collection_month": "actual_collection_month",
    "wo status (billed)": "wo_status",
    "wo status": "wo_status",
    "wo_status": "wo_status",
    "collection status": "collection_status",
    "collection_status": "collection_status",
    "collection date": "collection_date",
    "collection_date": "collection_date",
    "billing status": "billing_status",
    "billing_status": "billing_status",
}


class DataProcessor:
    """
    Processes and normalizes raw Monday.com board data.
    Handles real-world data quality issues gracefully.
    """

    def __init__(self):
        self.data_quality_notes: list[DataQualityNote] = []

    def _reset_quality_notes(self):
        self.data_quality_notes = []

    # ─── Date Parsing ─────────────────────────────────────────────────────

    @staticmethod
    def parse_date(value: Any) -> Optional[date]:
        """
        Parse various date formats found in messy business data.
        Handles: YYYY-MM-DD, DD/MM/YYYY, MM/DD/YYYY, DD-MM-YYYY, etc.
        """
        if not value or str(value).strip() in ("", "None", "nan", "NaT", "null"):
            return None

        value_str = str(value).strip()

        # Common date formats to try
        formats = [
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%SZ",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%d-%m-%Y",
            "%d.%m.%Y",
            "%b %d, %Y",
            "%B %d, %Y",
            "%Y/%m/%d",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(value_str, fmt).date()
            except ValueError:
                continue

        # Try to extract date from string with extra text
        date_match = re.search(r"(\d{4}-\d{2}-\d{2})", value_str)
        if date_match:
            try:
                return datetime.strptime(date_match.group(1), "%Y-%m-%d").date()
            except ValueError:
                pass

        logger.debug(f"Could not parse date: '{value_str}'")
        return None

    # ─── Numeric Parsing ──────────────────────────────────────────────────

    @staticmethod
    def parse_number(value: Any) -> Optional[float]:
        """
        Parse numeric values from messy data.
        Handles: currency symbols, commas, spaces, units, etc.
        """
        if value is None:
            return None

        value_str = str(value).strip()
        if value_str in ("", "None", "nan", "null", "0", "-"):
            if value_str == "0":
                return 0.0
            return None

        # Remove currency symbols, commas, spaces
        cleaned = re.sub(r"[₹$€£,\s]", "", value_str)

        # Handle negative values in parentheses: (1000) -> -1000
        if cleaned.startswith("(") and cleaned.endswith(")"):
            cleaned = "-" + cleaned[1:-1]

        # Try to extract the numeric part
        numeric_match = re.match(r"^-?[\d.]+", cleaned)
        if numeric_match:
            try:
                return float(numeric_match.group())
            except ValueError:
                pass

        logger.debug(f"Could not parse number: '{value_str}'")
        return None

    # ─── String Normalization ─────────────────────────────────────────────

    @staticmethod
    def normalize_string(value: Any) -> str:
        """Clean and normalize a string value."""
        if not value or str(value).strip() in ("", "None", "nan", "null"):
            return ""
        return str(value).strip()

    @staticmethod
    def normalize_sector(value: Any) -> str:
        """Normalize sector names to consistent format."""
        if not value:
            return ""
        sector = str(value).strip().title()
        # Standardize common variations
        sector_map = {
            "Dsp": "DSP",
            "Renewables": "Renewables",
            "Renewable": "Renewables",
            "Mining": "Mining",
            "Powerline": "Powerline",
            "Power Line": "Powerline",
            "Railways": "Railways",
            "Railway": "Railways",
            "Rail": "Railways",
            "Construction": "Construction",
            "Tender": "Tender",
            "Security And Surveillance": "Security & Surveillance",
            "Security & Surveillance": "Security & Surveillance",
            "Manufacturing": "Manufacturing",
            "Others": "Others",
            "Other": "Others",
        }
        return sector_map.get(sector, sector)

    @staticmethod
    def normalize_status(value: Any) -> str:
        """Normalize deal/execution status values."""
        if not value:
            return "Unknown"
        status = str(value).strip()
        status_map = {
            "open": "Open",
            "won": "Won",
            "lost": "Lost",
            "on hold": "On Hold",
            "on_hold": "On Hold",
            "completed": "Completed",
            "ongoing": "Ongoing",
            "not started": "Not Started",
            "not_started": "Not Started",
            "pause / struck": "Paused",
            "pause/struck": "Paused",
            "partial completed": "Partially Completed",
            "details pending from client": "Pending Details",
        }
        return status_map.get(status.lower(), status)

    @staticmethod
    def normalize_probability(value: Any) -> str:
        """Normalize closure probability."""
        if not value:
            return "Unknown"
        prob = str(value).strip().lower()
        if prob in ("high", "h"):
            return "High"
        elif prob in ("medium", "med", "m"):
            return "Medium"
        elif prob in ("low", "l"):
            return "Low"
        return "Unknown"

    @staticmethod
    def normalize_deal_stage(value: Any) -> str:
        """Normalize deal stage values."""
        if not value:
            return ""
        stage = str(value).strip()
        # Keep the original format (e.g., "B. Sales Qualified Leads")
        # but ensure consistent formatting
        return stage

    # ─── Column Mapping ───────────────────────────────────────────────────

    @staticmethod
    def _map_column_name(raw_name: str, column_map: dict) -> Optional[str]:
        """Map a raw column name to internal field name using fuzzy matching."""
        normalized = raw_name.strip().lower()
        if normalized in column_map:
            return column_map[normalized]

        # Try partial matching
        for key, field_name in column_map.items():
            if key in normalized or normalized in key:
                return field_name

        return None

    # ─── Process Deals ────────────────────────────────────────────────────

    def process_deals(self, raw_items: list[dict]) -> list[Deal]:
        """Process raw Monday.com items into normalized Deal objects."""
        self._reset_quality_notes()
        deals = []
        missing_value_count = 0
        missing_date_count = 0
        missing_sector_count = 0

        for raw in raw_items:
            try:
                mapped = self._map_raw_item(raw, DEAL_COLUMN_MAP)
                missing_fields = []

                # Parse and normalize fields
                deal_name = self.normalize_string(
                    mapped.get("deal_name") or raw.get("_name", "")
                )
                if not deal_name:
                    continue  # Skip empty rows

                deal_value = self.parse_number(mapped.get("deal_value"))
                if deal_value is None:
                    missing_fields.append("deal_value")
                    missing_value_count += 1

                sector = self.normalize_sector(mapped.get("sector"))
                if not sector:
                    missing_fields.append("sector")
                    missing_sector_count += 1

                close_date = self.parse_date(mapped.get("close_date_actual"))
                tentative_close = self.parse_date(mapped.get("tentative_close_date"))
                created = self.parse_date(mapped.get("created_date"))

                if not close_date and not tentative_close:
                    missing_date_count += 1

                deal = Deal(
                    deal_name=deal_name,
                    owner_code=self.normalize_string(mapped.get("owner_code")),
                    client_code=self.normalize_string(mapped.get("client_code")),
                    deal_status=self.normalize_status(mapped.get("deal_status")),
                    close_date_actual=close_date,
                    closure_probability=self.normalize_probability(
                        mapped.get("closure_probability")
                    ),
                    deal_value=deal_value,
                    tentative_close_date=tentative_close,
                    deal_stage=self.normalize_deal_stage(mapped.get("deal_stage")),
                    product_deal=self.normalize_string(mapped.get("product_deal")),
                    sector=sector,
                    created_date=created,
                    has_missing_value=bool(missing_fields),
                    missing_fields=missing_fields,
                )
                deals.append(deal)

            except Exception as e:
                logger.warning(f"Error processing deal row: {e}")
                continue

        # Record data quality notes
        if missing_value_count:
            self.data_quality_notes.append(
                DataQualityNote(
                    field="deal_value",
                    issue="Missing deal value",
                    affected_records=missing_value_count,
                    severity="warning",
                )
            )
        if missing_date_count:
            self.data_quality_notes.append(
                DataQualityNote(
                    field="close_date",
                    issue="Missing both actual and tentative close date",
                    affected_records=missing_date_count,
                    severity="info",
                )
            )
        if missing_sector_count:
            self.data_quality_notes.append(
                DataQualityNote(
                    field="sector",
                    issue="Missing sector information",
                    affected_records=missing_sector_count,
                    severity="warning",
                )
            )

        logger.info(
            f"Processed {len(deals)} deals. Quality notes: {len(self.data_quality_notes)}"
        )
        return deals

    # ─── Process Work Orders ──────────────────────────────────────────────

    def process_work_orders(self, raw_items: list[dict]) -> list[WorkOrder]:
        """Process raw Monday.com items into normalized WorkOrder objects."""
        self._reset_quality_notes()
        work_orders = []
        missing_financial_count = 0
        missing_status_count = 0

        for raw in raw_items:
            try:
                mapped = self._map_raw_item(raw, WORK_ORDER_COLUMN_MAP)
                missing_fields = []

                deal_name = self.normalize_string(
                    mapped.get("deal_name") or raw.get("_name", "")
                )
                if not deal_name and not mapped.get("serial_number"):
                    continue  # Skip empty rows

                amount_excl = self.parse_number(mapped.get("amount_excl_gst"))
                amount_incl = self.parse_number(mapped.get("amount_incl_gst"))
                if amount_excl is None and amount_incl is None:
                    missing_fields.append("amount")
                    missing_financial_count += 1

                exec_status = self.normalize_status(mapped.get("execution_status"))
                if exec_status == "Unknown":
                    missing_fields.append("execution_status")
                    missing_status_count += 1

                wo = WorkOrder(
                    deal_name=deal_name,
                    customer_code=self.normalize_string(mapped.get("customer_code")),
                    serial_number=self.normalize_string(mapped.get("serial_number")),
                    nature_of_work=self.normalize_string(mapped.get("nature_of_work")),
                    last_executed_month=self.normalize_string(
                        mapped.get("last_executed_month")
                    ),
                    execution_status=exec_status,
                    data_delivery_date=self.parse_date(
                        mapped.get("data_delivery_date")
                    ),
                    date_of_po=self.parse_date(mapped.get("date_of_po")),
                    document_type=self.normalize_string(mapped.get("document_type")),
                    probable_start_date=self.parse_date(
                        mapped.get("probable_start_date")
                    ),
                    probable_end_date=self.parse_date(
                        mapped.get("probable_end_date")
                    ),
                    bd_personnel_code=self.normalize_string(
                        mapped.get("bd_personnel_code")
                    ),
                    sector=self.normalize_sector(mapped.get("sector")),
                    type_of_work=self.normalize_string(mapped.get("type_of_work")),
                    skylark_platform=self.normalize_string(
                        mapped.get("skylark_platform")
                    ),
                    last_invoice_date=self.parse_date(
                        mapped.get("last_invoice_date")
                    ),
                    latest_invoice_no=self.normalize_string(
                        mapped.get("latest_invoice_no")
                    ),
                    amount_excl_gst=amount_excl,
                    amount_incl_gst=amount_incl,
                    billed_excl_gst=self.parse_number(mapped.get("billed_excl_gst")),
                    billed_incl_gst=self.parse_number(mapped.get("billed_incl_gst")),
                    collected_amount=self.parse_number(mapped.get("collected_amount")),
                    amount_to_bill_excl_gst=self.parse_number(
                        mapped.get("amount_to_bill_excl_gst")
                    ),
                    amount_to_bill_incl_gst=self.parse_number(
                        mapped.get("amount_to_bill_incl_gst")
                    ),
                    amount_receivable=self.parse_number(
                        mapped.get("amount_receivable")
                    ),
                    ar_priority=self.normalize_string(mapped.get("ar_priority")),
                    quantity_ops=self.normalize_string(mapped.get("quantity_ops")),
                    quantity_po=self.normalize_string(mapped.get("quantity_po")),
                    quantity_billed=self.normalize_string(
                        mapped.get("quantity_billed")
                    ),
                    balance_quantity=self.normalize_string(
                        mapped.get("balance_quantity")
                    ),
                    invoice_status=self.normalize_string(
                        mapped.get("invoice_status")
                    ),
                    expected_billing_month=self.normalize_string(
                        mapped.get("expected_billing_month")
                    ),
                    actual_billing_month=self.normalize_string(
                        mapped.get("actual_billing_month")
                    ),
                    actual_collection_month=self.normalize_string(
                        mapped.get("actual_collection_month")
                    ),
                    wo_status=self.normalize_string(mapped.get("wo_status")),
                    collection_status=self.normalize_string(
                        mapped.get("collection_status")
                    ),
                    collection_date=self.normalize_string(
                        mapped.get("collection_date")
                    ),
                    billing_status=self.normalize_string(
                        mapped.get("billing_status")
                    ),
                    has_missing_value=bool(missing_fields),
                    missing_fields=missing_fields,
                )
                work_orders.append(wo)

            except Exception as e:
                logger.warning(f"Error processing work order row: {e}")
                continue

        if missing_financial_count:
            self.data_quality_notes.append(
                DataQualityNote(
                    field="amount",
                    issue="Missing financial data (amount excl/incl GST)",
                    affected_records=missing_financial_count,
                    severity="warning",
                )
            )
        if missing_status_count:
            self.data_quality_notes.append(
                DataQualityNote(
                    field="execution_status",
                    issue="Missing execution status",
                    affected_records=missing_status_count,
                    severity="info",
                )
            )

        logger.info(
            f"Processed {len(work_orders)} work orders. Quality notes: {len(self.data_quality_notes)}"
        )
        return work_orders

    def _map_raw_item(self, raw: dict, column_map: dict) -> dict:
        """Map raw item keys to internal field names."""
        mapped = {}
        for key, value in raw.items():
            if key.startswith("_"):
                mapped[key] = value
                continue
            field = self._map_column_name(key, column_map)
            if field:
                mapped[field] = value
            else:
                # Store unmapped columns with cleaned key name
                mapped[key.lower().replace(" ", "_")] = value
        return mapped

    # ─── Analytics Helpers ────────────────────────────────────────────────

    def compute_deal_analytics(self, deals: list[Deal]) -> dict:
        """Compute summary analytics from deals data."""
        total_deals = len(deals)
        if total_deals == 0:
            return {"total_deals": 0}

        open_deals = [d for d in deals if d.deal_status == "Open"]
        won_deals = [d for d in deals if d.deal_status == "Won"]
        lost_deals = [d for d in deals if d.deal_status == "Lost"]
        on_hold_deals = [d for d in deals if d.deal_status == "On Hold"]

        valued_deals = [d for d in deals if d.deal_value is not None and d.deal_value > 0]
        open_valued = [d for d in open_deals if d.deal_value is not None and d.deal_value > 0]
        won_valued = [d for d in won_deals if d.deal_value is not None and d.deal_value > 0]

        # Sector distribution
        sectors = {}
        for d in deals:
            s = d.sector or "Unknown"
            sectors[s] = sectors.get(s, 0) + 1

        # Sector value
        sector_values = {}
        for d in valued_deals:
            s = d.sector or "Unknown"
            sector_values[s] = sector_values.get(s, 0) + d.deal_value

        # Pipeline by stage
        stages = {}
        for d in open_deals:
            s = d.deal_stage or "Unknown"
            stages[s] = stages.get(s, 0) + 1

        # Pipeline value by probability
        prob_values = {"High": 0.0, "Medium": 0.0, "Low": 0.0, "Unknown": 0.0}
        for d in open_valued:
            prob = d.closure_probability or "Unknown"
            prob_values[prob] = prob_values.get(prob, 0) + (d.deal_value or 0)

        # Owner distribution
        owners = {}
        for d in deals:
            o = d.owner_code or "Unknown"
            owners[o] = owners.get(o, 0) + 1

        return {
            "total_deals": total_deals,
            "open_deals": len(open_deals),
            "won_deals": len(won_deals),
            "lost_deals": len(lost_deals),
            "on_hold_deals": len(on_hold_deals),
            "total_pipeline_value": sum(d.deal_value for d in open_valued),
            "total_won_value": sum(d.deal_value for d in won_valued),
            "avg_deal_value": (
                sum(d.deal_value for d in valued_deals) / len(valued_deals)
                if valued_deals
                else 0
            ),
            "win_rate": (
                len(won_deals) / (len(won_deals) + len(lost_deals)) * 100
                if (won_deals or lost_deals)
                else 0
            ),
            "deals_with_value": len(valued_deals),
            "deals_missing_value": total_deals - len(valued_deals),
            "sector_distribution": sectors,
            "sector_values": sector_values,
            "stage_distribution": stages,
            "probability_values": prob_values,
            "owner_distribution": owners,
            "high_value_deals": sorted(
                [
                    {"name": d.deal_name, "value": d.deal_value, "sector": d.sector, "status": d.deal_status, "stage": d.deal_stage}
                    for d in valued_deals
                    if d.deal_value and d.deal_value > 5_000_000
                ],
                key=lambda x: x["value"],
                reverse=True,
            )[:20],
        }

    def compute_work_order_analytics(self, work_orders: list[WorkOrder]) -> dict:
        """Compute summary analytics from work orders data."""
        total_wo = len(work_orders)
        if total_wo == 0:
            return {"total_work_orders": 0}

        completed = [w for w in work_orders if w.execution_status == "Completed"]
        ongoing = [w for w in work_orders if w.execution_status == "Ongoing"]
        not_started = [w for w in work_orders if w.execution_status == "Not Started"]

        # Financial summaries
        total_amount = sum(w.amount_excl_gst or 0 for w in work_orders)
        total_billed = sum(w.billed_excl_gst or 0 for w in work_orders)
        total_collected = sum(w.collected_amount or 0 for w in work_orders)
        total_receivable = sum(w.amount_receivable or 0 for w in work_orders if w.amount_receivable and w.amount_receivable > 0)
        total_to_bill = sum(w.amount_to_bill_excl_gst or 0 for w in work_orders if w.amount_to_bill_excl_gst and w.amount_to_bill_excl_gst > 0)

        # Sector distribution
        sectors = {}
        sector_amounts = {}
        for w in work_orders:
            s = w.sector or "Unknown"
            sectors[s] = sectors.get(s, 0) + 1
            sector_amounts[s] = sector_amounts.get(s, 0) + (w.amount_excl_gst or 0)

        # Nature of work distribution
        nature = {}
        for w in work_orders:
            n = w.nature_of_work or "Unknown"
            nature[n] = nature.get(n, 0) + 1

        # Billing status
        billing = {}
        for w in work_orders:
            b = w.invoice_status or w.billing_status or "Unknown"
            if b:
                billing[b] = billing.get(b, 0) + 1

        # AR Priority accounts
        priority_accounts = [
            {
                "deal_name": w.deal_name,
                "customer": w.customer_code,
                "receivable": w.amount_receivable,
                "serial": w.serial_number,
            }
            for w in work_orders
            if w.ar_priority and w.ar_priority.lower() == "priority"
        ]

        return {
            "total_work_orders": total_wo,
            "completed": len(completed),
            "ongoing": len(ongoing),
            "not_started": len(not_started),
            "completion_rate": len(completed) / total_wo * 100 if total_wo else 0,
            "total_amount_excl_gst": total_amount,
            "total_billed_excl_gst": total_billed,
            "total_collected": total_collected,
            "total_receivable": total_receivable,
            "total_to_bill": total_to_bill,
            "billing_rate": total_billed / total_amount * 100 if total_amount else 0,
            "collection_rate": total_collected / total_billed * 100 if total_billed else 0,
            "sector_distribution": sectors,
            "sector_amounts": sector_amounts,
            "nature_of_work_distribution": nature,
            "billing_status_distribution": billing,
            "priority_accounts": priority_accounts,
        }
