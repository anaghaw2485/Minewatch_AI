from pathlib import Path
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image,
    HRFlowable
)


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

REPORT_DIR = BASE_DIR / "outputs" / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================
# PDF REPORT GENERATOR
# ==========================================

def generate_analysis_report(analysis):

    analysis_id = analysis["id"]

    result_id = analysis["result_id"]

    report_path = REPORT_DIR / f"MineWatch_Report_{result_id}.pdf"

    doc = SimpleDocTemplate(
        str(report_path),
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontSize=22,
        textColor=colors.HexColor("#087E8B"),
        spaceAfter=8
    )

    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#087E8B"),
        spaceBefore=16,
        spaceAfter=10
    )

    normal_style = styles["BodyText"]

    story = []

    # ======================================
    # HEADER
    # ======================================

    story.append(
        Paragraph("MINEWATCH AI", title_style)
    )

    story.append(
        Paragraph(
            "Satellite-Based Mining Activity Monitoring System",
            normal_style
        )
    )

    story.append(Spacer(1, 12))

    story.append(
        HRFlowable(
            width="100%",
            thickness=1,
            color=colors.HexColor("#087E8B")
        )
    )

    story.append(Spacer(1, 18))

    story.append(
        Paragraph("SATELLITE ANALYSIS REPORT", heading_style)
    )

    story.append(
        Paragraph(
            f"Report Generated: {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}",
            normal_style
        )
    )

    story.append(Spacer(1, 15))

    # ======================================
    # SITE INFORMATION
    # ======================================

    story.append(
        Paragraph("1. Mining Site Information", heading_style)
    )

    site_data = [
        ["Parameter", "Details"],
        ["Analysis ID", str(analysis_id)],
        ["Result ID", str(result_id)],
        ["Mining Site", str(analysis.get("site_name") or "Unassigned")],
        ["Site Code", str(analysis.get("site_code") or "N/A")],
        ["Location", str(analysis.get("location") or "N/A")],
        ["Analysis Date", str(analysis.get("created_at") or "N/A")]
    ]

    site_table = Table(
        site_data,
        colWidths=[160, 320]
    )

    site_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#087E8B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ])
    )

    story.append(site_table)

    # ======================================
    # MODEL INFORMATION
    # ======================================

    story.append(
        Paragraph("2. Model Information", heading_style)
    )

    model_data = [
        ["Parameter", "Value"],
        ["Model", str(analysis.get("model_name") or "N/A")],
        ["Decision Threshold", str(analysis.get("threshold") or "N/A")],
        ["Image Width", str(analysis.get("image_width") or "N/A")],
        ["Image Height", str(analysis.get("image_height") or "N/A")],
    ]

    model_table = Table(
        model_data,
        colWidths=[160, 320]
    )

    model_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#087E8B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 8),
        ])
    )

    story.append(model_table)

    # ======================================
    # ANALYSIS RESULTS
    # ======================================

    story.append(
        Paragraph("3. Change Detection Results", heading_style)
    )

    changed_pixels = int(
        analysis.get("changed_pixels") or 0
    )

    total_pixels = int(
        analysis.get("total_pixels") or 0
    )

    percentage = float(
        analysis.get("changed_area_percentage") or 0
    )

    metrics_data = [
        ["Metric", "Result"],
        ["Total Pixels", f"{total_pixels:,}"],
        ["Changed Pixels", f"{changed_pixels:,}"],
        ["Predicted Changed Area", f"{percentage:.2f}%"],
    ]

    metrics_table = Table(
        metrics_data,
        colWidths=[200, 280]
    )

    metrics_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#087E8B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 9),
        ])
    )

    story.append(metrics_table)

    # ======================================
    # VISUALIZATION IMAGES
    # ======================================

    story.append(
        Paragraph("4. Prediction Visualization", heading_style)
    )

    image_paths = [
        ("Predicted Binary Change Mask", analysis.get("mask_path")),
        ("Change Detection Red Overlay", analysis.get("overlay_path"))
    ]

    for image_title, image_path in image_paths:

        if image_path and Path(image_path).exists():

            story.append(
                Paragraph(image_title, styles["Heading3"])
            )

            image = Image(
                str(image_path),
                width=4.5 * inch,
                height=3.2 * inch,
                kind="proportional"
            )

            story.append(image)

            story.append(Spacer(1, 12))

    # ======================================
    # INTERPRETATION
    # ======================================

    story.append(
        Paragraph("5. Interpretation and Limitations", heading_style)
    )

    story.append(
        Paragraph(
            f"The trained Siamese U-Net model predicted changes "
            f"in {percentage:.2f}% of the analyzed image pixels. "
            "These values represent model predictions and should "
            "not be treated as independently verified mining "
            "expansion or environmental damage.",
            normal_style
        )
    )

    story.append(Spacer(1, 12))

    story.append(
        Paragraph(
            "The detected regions should be reviewed using "
            "additional satellite imagery, geographical information "
            "and field verification before drawing final conclusions.",
            normal_style
        )
    )

    # ======================================
    # FOOTER
    # ======================================

    story.append(Spacer(1, 25))

    story.append(
        HRFlowable(
            width="100%",
            thickness=1,
            color=colors.grey
        )
    )

    story.append(Spacer(1, 8))

    story.append(
        Paragraph(
            "Generated automatically by MineWatch AI.",
            styles["Italic"]
        )
    )

    # ======================================
    # BUILD PDF
    # ======================================

    doc.build(story)

    return report_path