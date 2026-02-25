"""
Pydantic models for API request/response schemas and internal data structures.
"""

from datetime import date, datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ─── Enums ────────────────────────────────────────────────────────────────────

class DealStatus(str, Enum):
    OPEN = "Open"
    WON = "Won"
    LOST = "Lost"
    ON_HOLD = "On Hold"
    UNKNOWN = "Unknown"


class ClosureProbability(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    UNKNOWN = "Unknown"


class ExecutionStatus(str, Enum):
    COMPLETED = "Completed"
    ONGOING = "Ongoing"
    NOT_STARTED = "Not Started"
    PAUSED = "Pause / struck"
    PARTIAL = "Partial Completed"
    DETAILS_PENDING = "Details pending from Client"
    UNKNOWN = "Unknown"


# ─── Data Models ──────────────────────────────────────────────────────────────

class Deal(BaseModel):
    """Normalized deal record from the Deals board."""
    deal_name: str = ""
    owner_code: str = ""
    client_code: str = ""
    deal_status: str = "Unknown"
    close_date_actual: Optional[date] = None
    closure_probability: str = "Unknown"
    deal_value: Optional[float] = None
    tentative_close_date: Optional[date] = None
    deal_stage: str = ""
    product_deal: str = ""
    sector: str = ""
    created_date: Optional[date] = None

    # Data quality flags
    has_missing_value: bool = False
    missing_fields: list[str] = Field(default_factory=list)


class WorkOrder(BaseModel):
    """Normalized work order record from the Work Orders board."""
    deal_name: str = ""
    customer_code: str = ""
    serial_number: str = ""
    nature_of_work: str = ""
    last_executed_month: str = ""
    execution_status: str = "Unknown"
    data_delivery_date: Optional[date] = None
    date_of_po: Optional[date] = None
    document_type: str = ""
    probable_start_date: Optional[date] = None
    probable_end_date: Optional[date] = None
    bd_personnel_code: str = ""
    sector: str = ""
    type_of_work: str = ""
    skylark_platform: str = ""
    last_invoice_date: Optional[date] = None
    latest_invoice_no: str = ""
    amount_excl_gst: Optional[float] = None
    amount_incl_gst: Optional[float] = None
    billed_excl_gst: Optional[float] = None
    billed_incl_gst: Optional[float] = None
    collected_amount: Optional[float] = None
    amount_to_bill_excl_gst: Optional[float] = None
    amount_to_bill_incl_gst: Optional[float] = None
    amount_receivable: Optional[float] = None
    ar_priority: str = ""
    quantity_ops: str = ""
    quantity_po: str = ""
    quantity_billed: str = ""
    balance_quantity: str = ""
    invoice_status: str = ""
    expected_billing_month: str = ""
    actual_billing_month: str = ""
    actual_collection_month: str = ""
    wo_status: str = ""
    collection_status: str = ""
    collection_date: str = ""
    billing_status: str = ""

    # Data quality flags
    has_missing_value: bool = False
    missing_fields: list[str] = Field(default_factory=list)


# ─── API Request/Response Models ─────────────────────────────────────────────

class QueryRequest(BaseModel):
    """Incoming user query."""
    query: str = Field(..., min_length=1, max_length=2000, description="Business intelligence question")
    conversation_id: Optional[str] = Field(None, description="Optional conversation ID for context")


class DataQualityNote(BaseModel):
    """Note about data quality issues found during analysis."""
    field: str
    issue: str
    affected_records: int
    severity: str = "info"  # info, warning, error


class QueryResponse(BaseModel):
    """Response to a user query."""
    answer: str
    data_quality_notes: list[DataQualityNote] = Field(default_factory=list)
    sources_used: list[str] = Field(default_factory=list)
    query_interpreted_as: str = ""
    confidence: str = "high"  # high, medium, low
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class LeadershipReport(BaseModel):
    """Structured leadership update report."""
    title: str
    generated_at: str
    period: str
    executive_summary: str
    pipeline_overview: dict[str, Any] = Field(default_factory=dict)
    revenue_metrics: dict[str, Any] = Field(default_factory=dict)
    sector_performance: dict[str, Any] = Field(default_factory=dict)
    operational_highlights: dict[str, Any] = Field(default_factory=dict)
    risks_and_concerns: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    data_quality_summary: dict[str, Any] = Field(default_factory=dict)
    markdown_content: str = ""


class HealthCheck(BaseModel):
    """Health check response."""
    status: str
    version: str
    monday_connected: bool
    llm_connected: bool
    deals_count: int = 0
    work_orders_count: int = 0
    last_data_refresh: Optional[str] = None
