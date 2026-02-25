"""
Leadership report generator.

Interpretation of "The agent should help prepare data for leadership updates":
This module generates structured, executive-ready reports that summarize:
- Pipeline health and movement
- Revenue metrics and collection status
- Sector-wise performance
- Operational highlights and risks
- Data quality transparency

Reports are generated in Markdown format suitable for sharing in emails,
Slack, or pasting into presentation tools.
"""

import logging
from datetime import date, datetime
from typing import Any

from groq import AsyncGroq

from .config import Settings, get_settings
from .data_processor import DataProcessor
from .models import Deal, LeadershipReport, WorkOrder

logger = logging.getLogger(__name__)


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


class ReportGenerator:
    """
    Generates leadership-ready reports from deals and work orders data.

    Design philosophy:
    - Executives want a scannable, high-level view with the ability to drill down
    - Key metrics should be immediately visible
    - Red flags and opportunities should be highlighted
    - Data quality issues should be transparent
    - Reports should be ready to share without editing
    """

    def __init__(self, settings: Settings = None):
        self.settings = settings or get_settings()
        self.client = AsyncGroq(api_key=self.settings.GROQ_API_KEY)
        self.processor = DataProcessor()

    async def generate_report(
        self,
        deals: list[Deal],
        work_orders: list[WorkOrder],
        period: str = None,
    ) -> LeadershipReport:
        """Generate a comprehensive leadership update report."""
        today = date.today()
        if not period:
            period = f"As of {today.strftime('%B %d, %Y')}"

        deal_analytics = self.processor.compute_deal_analytics(deals)
        wo_analytics = self.processor.compute_work_order_analytics(work_orders)

        # Build structured report sections
        pipeline_overview = self._build_pipeline_overview(deals, deal_analytics)
        revenue_metrics = self._build_revenue_metrics(work_orders, wo_analytics)
        sector_performance = self._build_sector_performance(
            deals, work_orders, deal_analytics, wo_analytics
        )
        operational_highlights = self._build_operational_highlights(
            work_orders, wo_analytics
        )
        risks = self._identify_risks(deals, work_orders, deal_analytics, wo_analytics)
        recommendations = self._generate_recommendations(
            deal_analytics, wo_analytics
        )
        data_quality = self._build_data_quality_summary(deals, work_orders)

        # Generate executive summary using AI
        exec_summary = await self._generate_executive_summary(
            deal_analytics, wo_analytics, risks, period
        )

        # Build formatted markdown
        markdown = self._build_markdown_report(
            period=period,
            exec_summary=exec_summary,
            pipeline=pipeline_overview,
            revenue=revenue_metrics,
            sectors=sector_performance,
            operations=operational_highlights,
            risks=risks,
            recommendations=recommendations,
            data_quality=data_quality,
        )

        return LeadershipReport(
            title=f"Business Intelligence Update — {period}",
            generated_at=datetime.utcnow().isoformat(),
            period=period,
            executive_summary=exec_summary,
            pipeline_overview=pipeline_overview,
            revenue_metrics=revenue_metrics,
            sector_performance=sector_performance,
            operational_highlights=operational_highlights,
            risks_and_concerns=risks,
            recommendations=recommendations,
            data_quality_summary=data_quality,
            markdown_content=markdown,
        )

    def _build_pipeline_overview(
        self, deals: list[Deal], analytics: dict
    ) -> dict:
        """Build pipeline health overview."""
        open_deals = [d for d in deals if d.deal_status == "Open"]

        # Deals closing this quarter
        today = date.today()
        quarter_end_month = ((today.month - 1) // 3 + 1) * 3
        quarter_end = date(today.year, quarter_end_month, 28)

        closing_this_quarter = [
            d
            for d in open_deals
            if d.tentative_close_date and d.tentative_close_date <= quarter_end
        ]
        quarter_value = sum(
            d.deal_value for d in closing_this_quarter if d.deal_value
        )

        # High-confidence pipeline
        high_conf = [
            d
            for d in open_deals
            if d.closure_probability == "High" and d.deal_value
        ]
        high_conf_value = sum(d.deal_value for d in high_conf)

        return {
            "total_pipeline_count": analytics["open_deals"],
            "total_pipeline_value": analytics["total_pipeline_value"],
            "total_pipeline_value_formatted": _format_inr(
                analytics["total_pipeline_value"]
            ),
            "won_count": analytics["won_deals"],
            "won_value": analytics["total_won_value"],
            "won_value_formatted": _format_inr(analytics["total_won_value"]),
            "win_rate": analytics["win_rate"],
            "closing_this_quarter_count": len(closing_this_quarter),
            "closing_this_quarter_value": quarter_value,
            "closing_this_quarter_formatted": _format_inr(quarter_value),
            "high_confidence_count": len(high_conf),
            "high_confidence_value": high_conf_value,
            "high_confidence_formatted": _format_inr(high_conf_value),
            "stage_distribution": analytics["stage_distribution"],
            "probability_values": analytics["probability_values"],
        }

    def _build_revenue_metrics(
        self, work_orders: list[WorkOrder], analytics: dict
    ) -> dict:
        """Build revenue and collection metrics."""
        return {
            "total_order_value": analytics["total_amount_excl_gst"],
            "total_order_formatted": _format_inr(analytics["total_amount_excl_gst"]),
            "total_billed": analytics["total_billed_excl_gst"],
            "total_billed_formatted": _format_inr(analytics["total_billed_excl_gst"]),
            "total_collected": analytics["total_collected"],
            "total_collected_formatted": _format_inr(analytics["total_collected"]),
            "total_receivable": analytics["total_receivable"],
            "total_receivable_formatted": _format_inr(analytics["total_receivable"]),
            "total_to_bill": analytics["total_to_bill"],
            "total_to_bill_formatted": _format_inr(analytics["total_to_bill"]),
            "billing_rate": analytics["billing_rate"],
            "collection_rate": analytics["collection_rate"],
            "billing_status": analytics.get("billing_status_distribution", {}),
        }

    def _build_sector_performance(
        self,
        deals: list[Deal],
        work_orders: list[WorkOrder],
        deal_analytics: dict,
        wo_analytics: dict,
    ) -> dict:
        """Build sector-wise performance breakdown."""
        all_sectors = set(
            list(deal_analytics["sector_distribution"].keys())
            + list(wo_analytics["sector_distribution"].keys())
        )

        sectors = {}
        for sector in sorted(all_sectors):
            if sector == "Unknown":
                continue
            sectors[sector] = {
                "deals_count": deal_analytics["sector_distribution"].get(sector, 0),
                "deals_value": deal_analytics["sector_values"].get(sector, 0),
                "deals_value_formatted": _format_inr(
                    deal_analytics["sector_values"].get(sector, 0)
                ),
                "work_orders_count": wo_analytics["sector_distribution"].get(
                    sector, 0
                ),
                "work_orders_value": wo_analytics["sector_amounts"].get(sector, 0),
                "work_orders_value_formatted": _format_inr(
                    wo_analytics["sector_amounts"].get(sector, 0)
                ),
            }

        return sectors

    def _build_operational_highlights(
        self, work_orders: list[WorkOrder], analytics: dict
    ) -> dict:
        """Build operational highlights."""
        return {
            "total_work_orders": analytics["total_work_orders"],
            "completion_rate": analytics["completion_rate"],
            "completed": analytics["completed"],
            "ongoing": analytics["ongoing"],
            "not_started": analytics["not_started"],
            "nature_of_work": analytics["nature_of_work_distribution"],
            "priority_accounts": analytics["priority_accounts"],
        }

    def _identify_risks(
        self,
        deals: list[Deal],
        work_orders: list[WorkOrder],
        deal_analytics: dict,
        wo_analytics: dict,
    ) -> list[str]:
        """Identify business risks and concerns."""
        risks = []

        # Overdue deals
        today = date.today()
        overdue = [
            d
            for d in deals
            if d.deal_status == "Open"
            and d.tentative_close_date
            and d.tentative_close_date < today
        ]
        if overdue:
            risks.append(
                f"{len(overdue)} open deals are past their tentative close date, indicating potential pipeline stagnation"
            )

        # High receivables
        if wo_analytics["total_receivable"] > 0:
            risks.append(
                f"Accounts receivable stands at {_format_inr(wo_analytics['total_receivable'])} — monitor collection timelines"
            )

        # Low collection rate
        if wo_analytics["collection_rate"] < 50 and wo_analytics["total_billed_excl_gst"] > 0:
            risks.append(
                f"Collection rate is {wo_analytics['collection_rate']:.1f}% — below 50% threshold requires attention"
            )

        # Large unbilled amount
        if wo_analytics["total_to_bill"] > 0:
            risks.append(
                f"{_format_inr(wo_analytics['total_to_bill'])} in completed work remains unbilled"
            )

        # On-hold deals
        on_hold = [d for d in deals if d.deal_status == "On Hold"]
        if on_hold:
            risks.append(
                f"{len(on_hold)} deals are on hold — assess for revival or archival"
            )

        # Priority AR accounts
        priority = wo_analytics.get("priority_accounts", [])
        if priority:
            risks.append(
                f"{len(priority)} accounts flagged as AR priority — requires focused collection effort"
            )

        # Low-probability high-value deals
        open_deals = [d for d in deals if d.deal_status == "Open"]
        low_prob_high_val = [
            d
            for d in open_deals
            if d.closure_probability == "Low"
            and d.deal_value
            and d.deal_value > 50_00_000
        ]
        if low_prob_high_val:
            total = sum(d.deal_value for d in low_prob_high_val)
            risks.append(
                f"{len(low_prob_high_val)} high-value deals ({_format_inr(total)}) have low closure probability — pipeline may be inflated"
            )

        return risks

    def _generate_recommendations(
        self, deal_analytics: dict, wo_analytics: dict
    ) -> list[str]:
        """Generate actionable recommendations."""
        recs = []

        # Focus on high-probability deals
        high_val = deal_analytics["probability_values"].get("High", 0)
        if high_val > 0:
            recs.append(
                f"Prioritize closing {_format_inr(high_val)} in high-probability pipeline deals"
            )

        # Improve billing
        if wo_analytics["billing_rate"] < 80:
            recs.append(
                "Accelerate billing for completed work orders to improve cash flow"
            )

        # Collection focus
        if wo_analytics["total_receivable"] > 0:
            recs.append(
                "Institute weekly AR review meetings focused on priority accounts"
            )

        # Sector diversification
        sector_counts = deal_analytics["sector_distribution"]
        if sector_counts:
            top_sector = max(sector_counts, key=sector_counts.get)
            top_pct = sector_counts[top_sector] / deal_analytics["total_deals"] * 100
            if top_pct > 40:
                recs.append(
                    f"Sector concentration risk: {top_sector} represents {top_pct:.0f}% of deals — consider diversification"
                )

        return recs

    def _build_data_quality_summary(
        self, deals: list[Deal], work_orders: list[WorkOrder]
    ) -> dict:
        """Summarize data quality issues for transparency."""
        deal_missing_value = sum(1 for d in deals if d.deal_value is None)
        deal_missing_sector = sum(1 for d in deals if not d.sector)
        deal_missing_date = sum(
            1
            for d in deals
            if d.tentative_close_date is None and d.close_date_actual is None
        )
        wo_missing_amount = sum(1 for w in work_orders if w.amount_excl_gst is None)

        return {
            "deals_missing_value": deal_missing_value,
            "deals_missing_sector": deal_missing_sector,
            "deals_missing_date": deal_missing_date,
            "wo_missing_amount": wo_missing_amount,
            "total_deals": len(deals),
            "total_work_orders": len(work_orders),
            "overall_completeness": (
                (
                    len(deals) - deal_missing_value + len(work_orders) - wo_missing_amount
                )
                / max(len(deals) + len(work_orders), 1)
                * 100
            ),
        }

    async def _generate_executive_summary(
        self, deal_analytics: dict, wo_analytics: dict, risks: list[str], period: str
    ) -> str:
        """Use AI to generate a concise executive summary."""
        try:
            context = f"""Generate a 3-4 sentence executive summary for a leadership update.

Key metrics:
- Pipeline: {deal_analytics['open_deals']} open deals worth {_format_inr(deal_analytics['total_pipeline_value'])}
- Won: {deal_analytics['won_deals']} deals worth {_format_inr(deal_analytics['total_won_value'])}
- Win rate: {deal_analytics['win_rate']:.1f}%
- Work orders: {wo_analytics['total_work_orders']} total, {wo_analytics['completed']} completed
- Order value: {_format_inr(wo_analytics['total_amount_excl_gst'])}
- Billed: {_format_inr(wo_analytics['total_billed_excl_gst'])} ({wo_analytics['billing_rate']:.1f}%)
- Collected: {_format_inr(wo_analytics['total_collected'])} ({wo_analytics['collection_rate']:.1f}%)
- Key risks: {'; '.join(risks[:3]) if risks else 'None identified'}
- Period: {period}

Write concisely and focus on what matters most to the CEO. Use Indian number format (lakhs/crores). Do not use any markdown formatting."""

            response = await self.client.chat.completions.create(
                model=self.settings.GROQ_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a concise business analyst writing an executive summary.",
                    },
                    {"role": "user", "content": context},
                ],
                max_tokens=300,
                temperature=0.3,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"Executive summary generation failed: {e}")
            return (
                f"Pipeline stands at {deal_analytics['open_deals']} open deals "
                f"valued at {_format_inr(deal_analytics['total_pipeline_value'])}. "
                f"{deal_analytics['won_deals']} deals won to date. "
                f"{wo_analytics['completed']} of {wo_analytics['total_work_orders']} "
                f"work orders completed."
            )

    def _build_markdown_report(
        self,
        period: str,
        exec_summary: str,
        pipeline: dict,
        revenue: dict,
        sectors: dict,
        operations: dict,
        risks: list[str],
        recommendations: list[str],
        data_quality: dict,
    ) -> str:
        """Build the complete markdown report."""
        lines = []

        lines.append(f"# 📊 Business Intelligence Update")
        lines.append(f"**Period:** {period}")
        lines.append(f"**Generated:** {datetime.now().strftime('%B %d, %Y at %I:%M %p')}")
        lines.append("")

        # Executive Summary
        lines.append("## Executive Summary")
        lines.append(exec_summary)
        lines.append("")

        # Pipeline Overview
        lines.append("## 🔄 Sales Pipeline")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|--------|-------|")
        lines.append(
            f"| Active Pipeline | **{pipeline['total_pipeline_count']}** deals — {pipeline['total_pipeline_value_formatted']} |"
        )
        lines.append(
            f"| Won Deals | **{pipeline['won_count']}** deals — {pipeline['won_value_formatted']} |"
        )
        lines.append(f"| Win Rate | **{pipeline['win_rate']:.1f}%** |")
        lines.append(
            f"| Closing This Quarter | **{pipeline['closing_this_quarter_count']}** deals — {pipeline['closing_this_quarter_formatted']} |"
        )
        lines.append(
            f"| High Confidence Pipeline | **{pipeline['high_confidence_count']}** deals — {pipeline['high_confidence_formatted']} |"
        )
        lines.append("")

        # Pipeline by probability
        lines.append("### Pipeline Value by Confidence Level")
        lines.append("")
        for prob, value in pipeline["probability_values"].items():
            if value > 0:
                lines.append(f"- **{prob}**: {_format_inr(value)}")
        lines.append("")

        # Pipeline by stage
        if pipeline["stage_distribution"]:
            lines.append("### Pipeline by Stage")
            lines.append("")
            for stage, count in sorted(pipeline["stage_distribution"].items()):
                lines.append(f"- {stage}: **{count}** deals")
            lines.append("")

        # Revenue Metrics
        lines.append("## 💰 Revenue & Collections")
        lines.append("")
        lines.append("| Metric | Value |")
        lines.append("|--------|-------|")
        lines.append(
            f"| Total Order Value | {revenue['total_order_formatted']} |"
        )
        lines.append(
            f"| Billed | {revenue['total_billed_formatted']} ({revenue['billing_rate']:.1f}%) |"
        )
        lines.append(
            f"| Collected | {revenue['total_collected_formatted']} ({revenue['collection_rate']:.1f}%) |"
        )
        lines.append(
            f"| Accounts Receivable | {revenue['total_receivable_formatted']} |"
        )
        lines.append(
            f"| Yet to Bill | {revenue['total_to_bill_formatted']} |"
        )
        lines.append("")

        # Sector Performance
        lines.append("## 🏭 Sector Performance")
        lines.append("")
        lines.append("| Sector | Deals | Pipeline Value | Work Orders | WO Value |")
        lines.append("|--------|-------|---------------|-------------|----------|")
        for sector, data in sorted(
            sectors.items(), key=lambda x: x[1]["deals_value"], reverse=True
        ):
            lines.append(
                f"| {sector} | {data['deals_count']} | {data['deals_value_formatted']} | {data['work_orders_count']} | {data['work_orders_value_formatted']} |"
            )
        lines.append("")

        # Operational Highlights
        lines.append("## ⚙️ Operations")
        lines.append("")
        lines.append(
            f"- **{operations['total_work_orders']}** total work orders"
        )
        lines.append(f"- **{operations['completed']}** completed ({operations['completion_rate']:.1f}%)")
        lines.append(f"- **{operations['ongoing']}** ongoing")
        lines.append(f"- **{operations['not_started']}** not yet started")
        lines.append("")

        # Priority accounts
        if operations.get("priority_accounts"):
            lines.append("### ⚠️ AR Priority Accounts")
            lines.append("")
            for pa in operations["priority_accounts"]:
                lines.append(
                    f"- **{pa['deal_name']}** ({pa['customer']}) — Receivable: {_format_inr(pa['receivable'] or 0)}"
                )
            lines.append("")

        # Risks
        if risks:
            lines.append("## 🚨 Risks & Concerns")
            lines.append("")
            for i, risk in enumerate(risks, 1):
                lines.append(f"{i}. {risk}")
            lines.append("")

        # Recommendations
        if recommendations:
            lines.append("## ✅ Recommendations")
            lines.append("")
            for i, rec in enumerate(recommendations, 1):
                lines.append(f"{i}. {rec}")
            lines.append("")

        # Data Quality
        lines.append("## 📋 Data Quality Notes")
        lines.append("")
        lines.append(
            f"- Overall data completeness: **{data_quality['overall_completeness']:.0f}%**"
        )
        if data_quality["deals_missing_value"]:
            lines.append(
                f"- {data_quality['deals_missing_value']}/{data_quality['total_deals']} deals missing value data"
            )
        if data_quality["deals_missing_sector"]:
            lines.append(
                f"- {data_quality['deals_missing_sector']}/{data_quality['total_deals']} deals missing sector"
            )
        if data_quality["wo_missing_amount"]:
            lines.append(
                f"- {data_quality['wo_missing_amount']}/{data_quality['total_work_orders']} work orders missing amount"
            )
        lines.append("")
        lines.append("---")
        lines.append("*Report generated by Monday.com BI Agent*")

        return "\n".join(lines)
