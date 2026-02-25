"""
AI-powered query engine for interpreting and answering business intelligence questions.
Uses Groq LLaMA to understand founder-level queries and generate insightful answers
from Monday.com board data.
"""

import json
import logging
from datetime import date, datetime
from typing import Any, Optional

from groq import AsyncGroq

from .config import Settings, get_settings
from .data_processor import DataProcessor
from .models import DataQualityNote, Deal, QueryResponse, WorkOrder

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an expert Business Intelligence analyst for a drone services company (Skylark Drones).
You have access to two data sources:
1. **Deals Board** — Sales pipeline data (deal name, status, value, stage, sector, probability, owner, dates)
2. **Work Orders Board** — Project execution data (work order details, financial data, billing, collections, execution status)

Your role:
- Answer founder and executive-level business questions accurately and insightfully
- Provide context and actionable insights, not just raw numbers
- When data is incomplete, clearly note what's missing and what assumptions you've made
- Format monetary values in Indian Rupees (₹) with proper formatting (lakhs/crores where appropriate)
- Use percentages, comparisons, and trends where helpful
- Be concise but thorough — founders want the full picture quickly
- If a question is ambiguous, interpret it in the most useful business context
- Always mention data quality caveats when relevant (e.g., "Note: 15 deals have no value assigned")
- Cross-reference between deals and work orders when the question requires it

Important formatting rules:
- Use markdown for structured responses
- Use tables for comparative data
- Bold key numbers and insights
- Keep responses focused and scannable
- Use bullet points for lists
- Round large numbers appropriately (e.g., ₹1.47 Cr instead of ₹14,680,800.00)

Indian number system for reference:
- 1 Lakh = 1,00,000 (100K)
- 1 Crore = 1,00,00,000 (10M)
- Format example: ₹14.68 L (lakhs), ₹1.47 Cr (crores)
"""


def _format_inr(value: float) -> str:
    """Format a number in Indian Rupee convention."""
    if value is None:
        return "N/A"
    abs_val = abs(value)
    sign = "-" if value < 0 else ""
    if abs_val >= 1_00_00_000:
        return f"{sign}₹{abs_val / 1_00_00_000:.2f} Cr"
    elif abs_val >= 1_00_000:
        return f"{sign}₹{abs_val / 1_00_000:.2f} L"
    elif abs_val >= 1000:
        return f"{sign}₹{abs_val:,.0f}"
    else:
        return f"{sign}₹{abs_val:.2f}"


def _serialize_date(d: Optional[date]) -> Optional[str]:
    if d is None:
        return None
    return d.isoformat()


class QueryEngine:
    """
    AI-powered business intelligence query engine.
    Interprets natural language questions, retrieves relevant data,
    and generates insightful responses.
    """

    def __init__(self, settings: Settings = None):
        self.settings = settings or get_settings()
        self.client = AsyncGroq(api_key=self.settings.GROQ_API_KEY)
        self.processor = DataProcessor()

    async def process_query(
        self,
        query: str,
        deals: list[Deal],
        work_orders: list[WorkOrder],
        conversation_history: list[dict] = None,
    ) -> QueryResponse:
        """
        Process a business intelligence query against deals and work orders data.
        """
        try:
            # Build comprehensive data context
            data_context = self._build_data_context(deals, work_orders, query)

            # Build messages
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]

            # Add conversation history if available
            if conversation_history:
                messages.extend(conversation_history[-6:])  # Last 3 exchanges

            # Build the user message with data context
            user_message = f"""## User Question
{query}

## Available Data Context

{data_context}

Please answer the question based on the data provided above.
If you need to note any data quality issues or caveats, include them at the end.
"""
            messages.append({"role": "user", "content": user_message})

            # Call Groq LLM
            response = await self.client.chat.completions.create(
                model=self.settings.GROQ_MODEL,
                messages=messages,
                max_tokens=self.settings.GROQ_MAX_TOKENS,
                temperature=self.settings.GROQ_TEMPERATURE,
            )

            answer = response.choices[0].message.content

            # Determine sources used and data quality notes
            sources = self._determine_sources(query)
            quality_notes = self._collect_quality_notes(deals, work_orders, query)

            return QueryResponse(
                answer=answer,
                data_quality_notes=quality_notes,
                sources_used=sources,
                query_interpreted_as=query,
                confidence=self._assess_confidence(deals, work_orders, query),
            )

        except Exception as e:
            logger.error(f"Query processing failed: {e}", exc_info=True)
            return QueryResponse(
                answer=f"I encountered an error while processing your question. Please try rephrasing or simplifying your query.\n\n**Error:** {str(e)}",
                confidence="low",
                sources_used=[],
            )

    def _build_data_context(
        self, deals: list[Deal], work_orders: list[WorkOrder], query: str
    ) -> str:
        """Build rich data context for the AI based on the query."""
        context_parts = []

        # Always include analytics summaries
        deal_analytics = self.processor.compute_deal_analytics(deals)
        wo_analytics = self.processor.compute_work_order_analytics(work_orders)

        # ── Deals Summary ──
        context_parts.append("### DEALS PIPELINE SUMMARY")
        context_parts.append(f"- Total deals: {deal_analytics['total_deals']}")
        context_parts.append(f"- Open deals: {deal_analytics['open_deals']}")
        context_parts.append(f"- Won deals: {deal_analytics['won_deals']}")
        context_parts.append(f"- Lost deals: {deal_analytics['lost_deals']}")
        context_parts.append(f"- On Hold: {deal_analytics['on_hold_deals']}")
        context_parts.append(
            f"- Total pipeline value (open): {_format_inr(deal_analytics['total_pipeline_value'])}"
        )
        context_parts.append(
            f"- Total won value: {_format_inr(deal_analytics['total_won_value'])}"
        )
        context_parts.append(
            f"- Win rate: {deal_analytics['win_rate']:.1f}%"
        )
        context_parts.append(
            f"- Avg deal value: {_format_inr(deal_analytics['avg_deal_value'])}"
        )
        context_parts.append(
            f"- Deals with value: {deal_analytics['deals_with_value']} / {deal_analytics['total_deals']}"
        )

        # Sector breakdown (top 8)
        context_parts.append("\n#### Sector Distribution (Top Sectors)")
        for sector, count in sorted(
            deal_analytics["sector_distribution"].items(), key=lambda x: x[1], reverse=True
        )[:8]:
            value = deal_analytics["sector_values"].get(sector, 0)
            context_parts.append(f"- {sector}: {count} deals, value: {_format_inr(value)}")

        # Stage breakdown
        context_parts.append("\n#### Pipeline by Stage (Open Deals)")
        for stage, count in sorted(deal_analytics["stage_distribution"].items()):
            context_parts.append(f"- {stage}: {count} deals")

        # Probability breakdown
        context_parts.append("\n#### Pipeline by Probability (Open Deals)")
        for prob, value in deal_analytics["probability_values"].items():
            context_parts.append(f"- {prob}: {_format_inr(value)}")

        # Owner breakdown (top 8)
        context_parts.append("\n#### Deals by Owner (Top 8)")
        for owner, count in sorted(
            deal_analytics["owner_distribution"].items(), key=lambda x: x[1], reverse=True
        )[:8]:
            context_parts.append(f"- {owner}: {count} deals")

        # High value deals
        if deal_analytics.get("high_value_deals"):
            context_parts.append("\n#### Top High-Value Deals (>₹50L)")
            for d in deal_analytics["high_value_deals"][:8]:
                context_parts.append(
                    f"- {d['name']} | {d['sector']} | {_format_inr(d['value'])} | {d['status']} | {d['stage']}"
                )

        # ── Work Orders Summary ──
        context_parts.append("\n### WORK ORDERS SUMMARY")
        context_parts.append(f"- Total work orders: {wo_analytics['total_work_orders']}")
        context_parts.append(f"- Completed: {wo_analytics['completed']}")
        context_parts.append(f"- Ongoing: {wo_analytics['ongoing']}")
        context_parts.append(f"- Not Started: {wo_analytics['not_started']}")
        context_parts.append(
            f"- Completion rate: {wo_analytics['completion_rate']:.1f}%"
        )
        context_parts.append(
            f"- Total order value (excl GST): {_format_inr(wo_analytics['total_amount_excl_gst'])}"
        )
        context_parts.append(
            f"- Total billed (excl GST): {_format_inr(wo_analytics['total_billed_excl_gst'])}"
        )
        context_parts.append(
            f"- Total collected: {_format_inr(wo_analytics['total_collected'])}"
        )
        context_parts.append(
            f"- Total receivable: {_format_inr(wo_analytics['total_receivable'])}"
        )
        context_parts.append(
            f"- Total yet to bill: {_format_inr(wo_analytics['total_to_bill'])}"
        )
        context_parts.append(
            f"- Billing rate: {wo_analytics['billing_rate']:.1f}%"
        )
        context_parts.append(
            f"- Collection rate: {wo_analytics['collection_rate']:.1f}%"
        )

        # WO Sector breakdown (top 8)
        context_parts.append("\n#### Work Orders by Sector (Top)")
        for sector, count in sorted(
            wo_analytics["sector_distribution"].items(), key=lambda x: x[1], reverse=True
        )[:8]:
            amount = wo_analytics["sector_amounts"].get(sector, 0)
            context_parts.append(f"- {sector}: {count} WOs, value: {_format_inr(amount)}")

        # Nature of work (top 6)
        context_parts.append("\n#### Work Orders by Nature of Work (Top)")
        for nature, count in sorted(
            wo_analytics["nature_of_work_distribution"].items(),
            key=lambda x: x[1],
            reverse=True,
        )[:6]:
            context_parts.append(f"- {nature}: {count} WOs")

        # Priority accounts (top 5)
        if wo_analytics.get("priority_accounts"):
            context_parts.append("\n#### AR Priority Accounts (Top)")
            for pa in wo_analytics["priority_accounts"][:5]:
                context_parts.append(
                    f"- {pa['deal_name']} ({pa['customer']}) — Receivable: {_format_inr(pa['receivable'] or 0)}"
                )

        # ── Detailed Records (for specific queries) ──
        query_lower = query.lower()

        # Include individual deal details for specific filters
        if self._needs_detail(query_lower, "deals"):
            context_parts.append("\n### DETAILED DEAL RECORDS")
            relevant_deals = self._filter_relevant_deals(deals, query_lower)
            for d in relevant_deals[:25]:  # Limit to fit Groq free-tier token budget
                parts = [f"- **{d.deal_name}**"]
                parts.append(f"Status: {d.deal_status}")
                if d.deal_value:
                    parts.append(f"Value: {_format_inr(d.deal_value)}")
                if d.sector:
                    parts.append(f"Sector: {d.sector}")
                if d.deal_stage:
                    parts.append(f"Stage: {d.deal_stage}")
                if d.closure_probability != "Unknown":
                    parts.append(f"Prob: {d.closure_probability}")
                if d.owner_code:
                    parts.append(f"Owner: {d.owner_code}")
                if d.tentative_close_date:
                    parts.append(f"Close: {_serialize_date(d.tentative_close_date)}")
                if d.product_deal:
                    parts.append(f"Product: {d.product_deal}")
                if d.client_code:
                    parts.append(f"Client: {d.client_code}")
                context_parts.append(" | ".join(parts))

        if self._needs_detail(query_lower, "work_orders"):
            context_parts.append("\n### DETAILED WORK ORDER RECORDS")
            relevant_wos = self._filter_relevant_work_orders(work_orders, query_lower)
            for w in relevant_wos[:20]:
                parts = [f"- **{w.deal_name}** ({w.serial_number})"]
                parts.append(f"Status: {w.execution_status}")
                if w.amount_excl_gst:
                    parts.append(f"Value: {_format_inr(w.amount_excl_gst)}")
                if w.sector:
                    parts.append(f"Sector: {w.sector}")
                if w.type_of_work:
                    parts.append(f"Type: {w.type_of_work}")
                if w.billed_excl_gst:
                    parts.append(f"Billed: {_format_inr(w.billed_excl_gst)}")
                if w.collected_amount:
                    parts.append(f"Collected: {_format_inr(w.collected_amount)}")
                if w.customer_code:
                    parts.append(f"Customer: {w.customer_code}")
                if w.nature_of_work:
                    parts.append(f"Nature: {w.nature_of_work}")
                context_parts.append(" | ".join(parts))

        return "\n".join(context_parts)

    def _needs_detail(self, query_lower: str, data_type: str) -> bool:
        """Determine if the query needs detailed record-level data."""
        detail_keywords = [
            "list", "show", "detail", "specific", "which", "what",
            "name", "top", "largest", "biggest", "highest", "lowest",
            "smallest", "client", "customer", "owner", "individual",
            "each", "all", "every", "particular", "compare",
        ]

        # Always include deal details for sector/segment specific queries
        sector_keywords = [
            "mining", "renewable", "powerline", "railway", "construction",
            "tender", "dsp", "security", "manufacturing", "energy",
            "solar", "wind", "infra",
        ]

        has_detail_kw = any(kw in query_lower for kw in detail_keywords)
        has_sector_kw = any(kw in query_lower for kw in sector_keywords)

        if data_type == "deals":
            deal_keywords = [
                "deal", "pipeline", "revenue", "sales", "funnel",
                "prospect", "lead", "opportunity", "value", "won",
                "lost", "close", "stage", "sector", "probability",
            ]
            return has_detail_kw or has_sector_kw or any(kw in query_lower for kw in deal_keywords)

        if data_type == "work_orders":
            wo_keywords = [
                "work order", "project", "execution", "billing",
                "collection", "invoice", "billed", "collected",
                "receivable", "operation", "delivery", "wo",
                "outstanding", "payment", "ar ",
            ]
            return has_detail_kw or has_sector_kw or any(kw in query_lower for kw in wo_keywords)

        return True

    def _filter_relevant_deals(self, deals: list[Deal], query_lower: str) -> list[Deal]:
        """Filter deals relevant to the query to reduce context size."""
        filtered = deals

        # Filter by sector if mentioned
        sector_filters = {
            "mining": "Mining",
            "renewable": "Renewables",
            "energy": "Renewables",
            "solar": "Renewables",
            "wind": "Renewables",
            "powerline": "Powerline",
            "power line": "Powerline",
            "railway": "Railways",
            "rail": "Railways",
            "construction": "Construction",
            "tender": "Tender",
            "dsp": "DSP",
            "security": "Security & Surveillance",
            "manufacturing": "Manufacturing",
        }
        for keyword, sector in sector_filters.items():
            if keyword in query_lower:
                filtered = [d for d in filtered if d.sector == sector]
                break

        # Filter by status if mentioned
        if "won" in query_lower and "pipeline" not in query_lower:
            filtered = [d for d in filtered if d.deal_status == "Won"]
        elif "open" in query_lower or "pipeline" in query_lower:
            filtered = [d for d in filtered if d.deal_status == "Open"]
        elif "lost" in query_lower:
            filtered = [d for d in filtered if d.deal_status == "Lost"]

        # Filter by probability if mentioned
        if "high prob" in query_lower or "high confidence" in query_lower:
            filtered = [d for d in filtered if d.closure_probability == "High"]

        return filtered if filtered else deals

    def _filter_relevant_work_orders(
        self, work_orders: list[WorkOrder], query_lower: str
    ) -> list[WorkOrder]:
        """Filter work orders relevant to the query."""
        filtered = work_orders

        sector_filters = {
            "mining": "Mining",
            "renewable": "Renewables",
            "powerline": "Powerline",
            "railway": "Railways",
            "construction": "Construction",
        }
        for keyword, sector in sector_filters.items():
            if keyword in query_lower:
                filtered = [w for w in filtered if w.sector == sector]
                break

        if "completed" in query_lower:
            filtered = [w for w in filtered if w.execution_status == "Completed"]
        elif "ongoing" in query_lower:
            filtered = [w for w in filtered if w.execution_status == "Ongoing"]
        elif "not started" in query_lower:
            filtered = [w for w in filtered if w.execution_status == "Not Started"]

        if "priority" in query_lower or "ar " in query_lower:
            filtered = [w for w in filtered if w.ar_priority and w.ar_priority.lower() == "priority"]

        return filtered if filtered else work_orders

    def _determine_sources(self, query: str) -> list[str]:
        """Determine which data sources are relevant."""
        query_lower = query.lower()
        sources = []

        deal_keywords = [
            "deal", "pipeline", "revenue", "sales", "funnel", "prospect",
            "lead", "opportunity", "stage", "probability", "won", "lost",
            "close", "sector",
        ]
        wo_keywords = [
            "work order", "project", "execution", "billing", "collection",
            "invoice", "billed", "operation", "delivery", "receivable",
            "outstanding", "payment",
        ]

        if any(kw in query_lower for kw in deal_keywords):
            sources.append("Deals Board")
        if any(kw in query_lower for kw in wo_keywords):
            sources.append("Work Orders Board")

        if not sources:
            sources = ["Deals Board", "Work Orders Board"]

        return sources

    def _assess_confidence(
        self, deals: list[Deal], work_orders: list[WorkOrder], query: str
    ) -> str:
        """Assess confidence level based on data completeness."""
        total_records = len(deals) + len(work_orders)
        if total_records == 0:
            return "low"

        missing_deal_values = sum(1 for d in deals if d.deal_value is None)
        missing_ratio = missing_deal_values / max(len(deals), 1)

        if missing_ratio > 0.3:
            return "medium"

        # Check if query mentions specific entities we might not have data for
        query_lower = query.lower()
        if any(
            kw in query_lower
            for kw in ["compare", "trend", "growth", "forecast", "predict"]
        ):
            return "medium"

        return "high"

    def _collect_quality_notes(
        self, deals: list[Deal], work_orders: list[WorkOrder], query: str
    ) -> list[DataQualityNote]:
        """Collect relevant data quality notes for the response."""
        notes = []

        missing_values = sum(1 for d in deals if d.deal_value is None)
        if missing_values > 0:
            notes.append(
                DataQualityNote(
                    field="deal_value",
                    issue=f"{missing_values} deals have no value assigned",
                    affected_records=missing_values,
                    severity="warning",
                )
            )

        missing_sectors = sum(1 for d in deals if not d.sector)
        if missing_sectors > 0:
            notes.append(
                DataQualityNote(
                    field="sector",
                    issue=f"{missing_sectors} deals have no sector assigned",
                    affected_records=missing_sectors,
                    severity="info",
                )
            )

        missing_wo_amounts = sum(
            1 for w in work_orders if w.amount_excl_gst is None
        )
        if missing_wo_amounts > 0:
            notes.append(
                DataQualityNote(
                    field="wo_amount",
                    issue=f"{missing_wo_amounts} work orders have no amount data",
                    affected_records=missing_wo_amounts,
                    severity="info",
                )
            )

        return notes
