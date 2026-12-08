"""
Generate synthetic industrial demonstration files for SOVEREIGN AI Workbench.
All data is 100% synthetic and clearly labeled [SYNTHETIC DEMO DATA].
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DEMO_DIR = Path(__file__).resolve().parent


def build_inspection_pdf() -> Path:
    out = DEMO_DIR / "SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("[SYNTHETIC DEMO DATA — FOR DEMONSTRATION ONLY]", styles["Heading3"]))
    story.append(Paragraph("CDU-4 Overhead & Pump P-104B Quarterly Mechanical Integrity Inspection Report", styles["Title"]))
    story.append(Spacer(1, 0.2 * inch))
    story.append(Paragraph("Facility: Synthetic Refinery Unit CDU-4 | Inspection ID: SYN-INSP-2026-041", styles["Normal"]))
    story.append(Paragraph("Inspection Date: 2026-11-18 | Equipment Scope: Heat Exchanger E-402, Overhead Drum V-401, Centrifugal Pump P-104B", styles["Normal"]))
    story.append(Spacer(1, 0.2 * inch))
    story.append(Paragraph("1. Executive Inspection Summary", styles["Heading2"]))
    story.append(Paragraph(
        "Non-destructive ultrasonic thickness (UT) testing and visual inspection were performed across CDU-4 overhead "
        "piping and Pump P-104B. Three actionable integrity findings were documented requiring maintenance alignment "
        "before the Q1 2027 turnaround.",
        styles["Normal"],
    ))
    story.append(Spacer(1, 0.15 * inch))

    data = [
        ["Finding ID", "Component", "Observed Condition", "Measured Value", "Severity"],
        ["F-01", "P-104B Discharge Flange", "Localized external pitting corrosion under insulation", "Wall 5.8 mm (min req 5.5 mm)", "HIGH"],
        ["F-02", "P-104B Mechanical Seal", "Minor hydrocarbon weep at secondary seal flush port", "Vibration 6.4 mm/s RMS", "MEDIUM"],
        ["F-03", "E-402 Shell Nozzle N2", "Thermal insulation jacket moisture ingress", "Surface temp 112 deg C", "LOW"],
    ]
    tbl = Table(data, colWidths=[0.8 * inch, 1.5 * inch, 2.2 * inch, 1.4 * inch, 0.8 * inch])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#1A1A2E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("#FFFFFF")),
        ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#CCCCCC")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(tbl)
    story.append(PageBreak())

    story.append(Paragraph("[SYNTHETIC DEMO DATA — PAGE 2]", styles["Heading3"]))
    story.append(Paragraph("2. Detailed Inspection Findings & Compliance Thresholds", styles["Heading2"]))
    story.append(Paragraph(
        "Finding F-01 (P-104B Discharge Flange): Ultrasonic thickness dropped from nominal 8.2 mm to 5.8 mm, "
        "leaving a remaining corrosion allowance of 0.3 mm above the 5.5 mm minimum retirement thickness. "
        "Corrosion under insulation (CUI) was driven by damaged weather-barrier jacketing.",
        styles["Normal"],
    ))
    story.append(Spacer(1, 0.1 * inch))
    story.append(Paragraph(
        "Finding F-02 (P-104B Mechanical Seal): Vibration velocity reached 6.4 mm/s RMS (ISO 10816 alarm threshold "
        "is 4.5 mm/s). Elevated bearing housing temperature of 78 deg C was recorded during normal 145 m3/h flow.",
        styles["Normal"],
    ))
    story.append(Spacer(1, 0.1 * inch))
    story.append(Paragraph(
        "Finding F-03 (E-402 Shell Nozzle N2): Cladding seam separation allowed rainwater ingress; no wall loss below "
        "7.9 mm nominal detected. Resealing cladding is recommended during routine maintenance.",
        styles["Normal"],
    ))
    doc.build(story)
    return out


def build_maintenance_docx() -> Path:
    out = DEMO_DIR / "SYNTHETIC_Pump_P104B_Maintenance_History.docx"
    d = Document()
    d.add_heading("[SYNTHETIC DEMO DATA] Centrifugal Pump P-104B Maintenance History", level=0)
    d.add_paragraph(
        "Asset Tag: P-104B | Service: CDU-4 Overhead Naphtha Reflux | Design Flow: 160 m3/h | "
        "Design Discharge Pressure: 6.2 bar | Seal Plan: API 682 Plan 53A."
    )
    d.add_heading("Maintenance & Repair Log (2025-2026)", level=1)

    rows = [
        ("Date", "Work Order", "Activity", "Findings / Parts Replaced", "Post-Work Status"),
        ("2025-04-12", "WO-8812", "Planned PM & Alignment", "Laser coupling alignment; vibration reduced from 3.9 to 2.1 mm/s", "Normal"),
        ("2025-10-03", "WO-9104", "Corrective Seal Replacement", "Replaced primary & secondary mechanical seal cartridge due to Plan 53A pressure drop", "Normal"),
        ("2026-03-19", "WO-9421", "Bearing Inspection", "Drive-end radial bearing showed minor spalling; replaced DE bearing; discharge flange CUI not inspected", "Monitoring"),
        ("2026-09-27", "WO-9788", "Vibration Survey", "Vibration climbed to 5.9 mm/s RMS; seal flush line partially fouled; scheduled for turnaround", "Degraded"),
    ]
    tbl = d.add_table(rows=len(rows), cols=5)
    tbl.style = "Light Grid Accent 1"
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            tbl.rows[r_idx].cells[c_idx].text = val

    d.add_heading("Maintenance Engineering Notes", level=1)
    d.add_paragraph(
        "Recurring vibration increases (2.1 -> 5.9 mm/s in Sept 2026 -> 6.4 mm/s in Nov 2026 inspection) "
        "correlate with seal flush fouling and misalignment after March 2026 bearing work. "
        "Discharge flange CUI under insulation was NOT remediated during WO-9421."
    )
    d.save(str(out))
    return out


def build_pid_txt() -> Path:
    out = DEMO_DIR / "SYNTHETIC_PID_CDU4_Overhead_System_Spec.txt"
    out.write_text(
        "[SYNTHETIC DEMO DATA — FOR DEMONSTRATION ONLY]\n"
        "DOCUMENT ID: SYN-PID-CDU4-009\n"
        "TITLE: CDU-4 Overhead Condenser & Reflux Pump P-104A/B P&ID Explanatory Specification\n"
        "=====================================================================================\n\n"
        "1. PROCESS OVERVIEW\n"
        "Overhead vapor from Crude Distillation Unit CDU-4 exits tower C-401 at 128 deg C and 1.4 bar(g),\n"
        "passes through Air/Water Condenser E-402, and collects in Overhead Accumulator Drum V-401.\n"
        "Centrifugal reflux pumps P-104A (duty) and P-104B (standby/lead-lag) return naphtha reflux\n"
        "through flow control valve FCV-405.\n\n"
        "2. INSTRUMENTATION & SAFETY INTERLOCKS\n"
        "- PT-401A/B: Drum V-401 pressure transmitters (trip setpoint High-High: 2.3 bar(g)).\n"
        "- PSV-401 / PSV-402: Dual spring-loaded relief valves protecting V-401 (set pressure 3.1 bar(g)).\n"
        "- XV-404: Motor-operated suction isolation valve on P-104B (interlocked with LSL-402).\n"
        "- VI-104B: Bearing housing vibration alarm at 4.5 mm/s RMS; high trip at 7.1 mm/s RMS.\n\n"
        "3. PIPING SPECIFICATION\n"
        "- Line 4\"-NF-4012-CS150: Carbon steel ASTM A106 Gr.B, Schedule 40, nominal wall 8.2 mm,\n"
        "  minimum required retirement thickness 5.5 mm, 50 mm mineral wool CUI insulation.\n",
        encoding="utf-8",
    )
    return out


def build_safety_pdf() -> Path:
    out = DEMO_DIR / "SYNTHETIC_Safety_Incident_NearMiss_2026.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=letter)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("[SYNTHETIC DEMO DATA — FOR DEMONSTRATION ONLY]", styles["Heading3"]),
        Paragraph("HSE Near-Miss Incident Report: SYN-HSE-2026-019", styles["Title"]),
        Spacer(1, 0.2 * inch),
        Paragraph("Date: 2026-10-14 | Unit: CDU-4 Pump Alley | Classification: Tier-3 Near Miss (Zero Injury)", styles["Normal"]),
        Spacer(1, 0.15 * inch),
        Paragraph("1. Incident Description", styles["Heading2"]),
        Paragraph(
            "During routine operator walkdown near Pump P-104B, a light hydrocarbon vapor odor and minor drip "
            "were detected beneath the secondary seal flush vent. Area LEL meter read 4% LEL at 0.3 m distance "
            "(below 10% LEL evacuation threshold). P-104B was smoothly switched over to P-104A and isolated under LOTO permit LOTO-4412.",
            styles["Normal"],
        ),
        Spacer(1, 0.15 * inch),
        Paragraph("2. Root Causes & Immediate Corrective Actions", styles["Heading2"]),
        Paragraph(
            "Root Cause 1: Seal flush strainer blockage elevated seal chamber pressure.\n"
            "Root Cause 2: Damaged aluminum cladding above discharge flange hid early moisture/weep accumulation.\n"
            "Corrective Action: Install dual-pot differential pressure gauge on Plan 53A flush line and enforce "
            "CUI cladding inspection during every pump turnaround.",
            styles["Normal"],
        ),
    ]
    doc.build(story)
    return out


def build_vendor_xlsx() -> Path:
    out = DEMO_DIR / "SYNTHETIC_Vendor_Quotation_Comparison.xlsx"
    wb = Workbook()

    ws1 = wb.active
    ws1.title = "Vendor_Quotes"
    headers1 = ["Vendor", "Package_Scope", "Unit_Cost_USD", "Installation_USD", "Spare_Parts_USD", "Lead_Time_Weeks", "Warranty_Months"]
    ws1.append(headers1)
    rows1 = [
        ["AlphaFlow Dynamics", "API 610 Pump + Plan 53A Seal", 48500, 9200, 6400, 10, 24],
        ["PetroMech Heavy Ind.", "API 610 Pump + Plan 53A Seal", 44200, 11500, 7800, 14, 18],
        ["Vanguard Rotating Eq.", "API 610 Pump + Plan 53A Seal", 51900, 8400, 5100, 8, 36],
        ["DeltaFluid Systems", "API 610 Pump + Plan 53A Seal", 46000, 10200, 6900, 12, 24],
    ]
    for r in rows1:
        ws1.append(r)

    ws2 = wb.create_sheet("Technical_Specs")
    ws2.append(["Vendor", "Efficiency_Pct", "Max_Vibration_mm_s", "MTBF_Hours", "Corrosion_Rating_Score"])
    for r in [
        ["AlphaFlow Dynamics", 81.5, 1.8, 32000, 9.0],
        ["PetroMech Heavy Ind.", 78.0, 2.4, 24500, 7.5],
        ["Vanguard Rotating Eq.", 84.2, 1.4, 38000, 9.5],
        ["DeltaFluid Systems", 79.8, 2.1, 28000, 8.2],
    ]:
        ws2.append(r)

    ws3 = wb.create_sheet("Lifecycle_Cost")
    ws3.append(["Vendor", "CapEx_Total_USD", "Annual_Energy_USD", "Annual_Maint_USD", "Five_Year_TCO_USD"])
    for r in [
        ["AlphaFlow Dynamics", 64100, 14200, 3200, 151100],
        ["PetroMech Heavy Ind.", 63500, 15600, 4400, 163500],
        ["Vanguard Rotating Eq.", 65400, 13100, 2600, 143900],
        ["DeltaFluid Systems", 63100, 14900, 3800, 156600],
    ]:
        ws3.append(r)

    for ws in (ws1, ws2, ws3):
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1A1A2E")

    wb.save(str(out))
    return out


def build_equipment_image() -> Path:
    out = DEMO_DIR / "SYNTHETIC_Pump_P104B_Inspection_Diagram.png"
    img = Image.new("RGB", (900, 540), color=(248, 246, 240))
    draw = ImageDraw.Draw(img)

    # Header banner
    draw.rectangle([0, 0, 900, 56], fill=(26, 26, 46))
    draw.text((24, 18), "SYNTHETIC DEMO DIAGRAM - CDU-4 PUMP P-104B INSPECTION", fill=(201, 162, 39))

    # Motor block
    draw.rectangle([90, 210, 290, 360], fill=(70, 95, 130), outline=(26, 26, 46), width=3)
    draw.text((135, 275), "MOTOR M-104B", fill=(255, 255, 255))

    # Coupling shaft
    draw.rectangle([290, 265, 390, 305], fill=(160, 165, 175), outline=(26, 26, 46), width=2)
    draw.text((302, 242), "COUPLING", fill=(40, 40, 40))

    # Pump volute casing
    draw.ellipse([390, 195, 570, 375], fill=(180, 140, 45), outline=(26, 26, 46), width=3)
    draw.text((438, 276), "PUMP P-104B", fill=(255, 255, 255))

    # Suction & Discharge Pipes
    draw.rectangle([455, 100, 505, 195], fill=(120, 130, 145), outline=(26, 26, 46), width=2)
    draw.rectangle([570, 260, 770, 310], fill=(120, 130, 145), outline=(26, 26, 46), width=2)

    # Highlighted Corrosion Flange Zone
    draw.rectangle([442, 135, 518, 165], fill=(210, 60, 60), outline=(120, 10, 10), width=3)
    draw.text((532, 132), "ALERT: DISCHARGE FLANGE CUI", fill=(180, 30, 30))
    draw.text((532, 152), "WALL: 5.8 MM (MIN 5.5 MM)", fill=(180, 30, 30))

    # Pressure Gauge
    draw.ellipse([660, 160, 750, 250], fill=(255, 255, 255), outline=(26, 26, 46), width=3)
    draw.line([705, 205, 735, 185], fill=(200, 40, 40), width=4)
    draw.text((665, 258), "GAUGE: 4.8 BAR", fill=(26, 26, 46))

    # Footer Legend
    draw.rectangle([40, 420, 860, 505], fill=(255, 255, 255), outline=(200, 190, 170), width=2)
    draw.text((60, 438), "INSPECTION STATUS: VIBRATION 6.4 MM/S (HIGH) | SEAL PLAN 53A WEEP OBSERVED", fill=(40, 40, 40))
    draw.text((60, 468), "SYNTHETIC INDUSTRIAL DEMONSTRATION ARTIFACT - NOT ACTUAL PLANT TELEMETRY", fill=(120, 100, 70))

    img.save(str(out), format="PNG")
    return out


def generate_all() -> list[Path]:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    return [
        build_inspection_pdf(),
        build_maintenance_docx(),
        build_pid_txt(),
        build_safety_pdf(),
        build_vendor_xlsx(),
        build_equipment_image(),
    ]


if __name__ == "__main__":
    files = generate_all()
    for f in files:
        print(f"Generated: {f.name} ({f.stat().st_size} bytes)")
