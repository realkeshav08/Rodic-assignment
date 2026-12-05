"""Fictional 25-PDF demo corpus; not Rodic's Day-0 documents."""
import json

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .db import connect, data_dir
from .indexer import index_document
from .security import password_hash


SPECS = [
    ("spec", "Technical Specification", "specification", "all", "2025-01-01", None, None, [
        ["4.12.3 Compaction acceptance: Each embankment lift must achieve at least 95 percent MDD. The original testing frequency is one density test per 500 square metres.",
         "4.12.4 Embankment lift thickness must not exceed 250 mm compacted.",
         "5.2.1 Subgrade compaction must achieve 97 percent MDD.",
         "5.2.2 Subgrade proof rolling is required before GSB placement.",
         "5.4.1 GSB grading shall comply with Grade II of the approved mix design."],
        ["6.1.1 WMM shall be laid only after GSB acceptance.",
         "6.1.2 WMM compacted thickness per lift shall not exceed 150 mm.",
         "6.1.3 WMM moisture shall be within two percentage points of optimum moisture content.",
         "7.3.1 DBM temperature at laying shall be at least 120 degrees Celsius.",
         "7.3.2 DBM shall not be laid during rain.",
         "8.1.1 BC wearing course thickness is 40 mm.",
         "8.1.2 BC requires tack coat before paving."]]),
    ("manual", "Quality Control Manual", "manual", "all", "2025-01-01", None, None, [
        ["TEST FREQUENCY TABLE", "Layer | Test | Frequency | Acceptance", "Embankment | Field density | 1 per 250 sq m | 95 percent MDD", "Subgrade | Field density | 1 per 200 sq m | 97 percent MDD", "GSB | Gradation | 1 per 400 cubic m | Grade II", "WMM | Field density | 1 per 200 sq m | 98 percent MDD", "DBM | Core thickness | 1 per 500 sq m | 50 mm", "BC | Core thickness | 1 per 500 sq m | 40 mm"],
        ["Quality Manual 2.1: Every test result must carry package, chainage, date and technician ID.",
         "Quality Manual 2.2: Failed density tests require reworking and retesting before approval.",
         "Quality Manual 2.3: Samples are retained for 30 calendar days after the test."]]),
    ("contract", "Contract Conditions", "contract", "all", "2025-01-01", None, None, [
        ["13.3 Variation orders require written engineer approval before additional work begins.",
         "13.4 Interim payment certificate must be issued within 21 calendar days of a complete bill.",
         "14.2 The contractor must preserve site records for five years.",
         "15.1 The client hands over site access in stages per the agreed schedule."]]),
    ("circular-07", "Circular 07 - Density Testing Amendment", "circular", "all", "2025-03-01", "spec", "4.12.3", [
        ["Circular 07. Effective 1 March 2025. Amendment to Technical Specification clause 4.12.3: replace the original frequency of one field density test per 500 square metres with one field density test per 250 square metres. The 95 percent MDD acceptance threshold remains unchanged."]]),
    ("minutes-p2", "Package 2 Site Meeting Minutes", "minutes", "PKG-2", "2025-04-10", None, None, [
        ["Package PKG-2 meeting, 10 April 2025. The west culvert at chainage 12+400 remains inaccessible until utility shifting is complete. The contractor may not start paving on this stretch. Next review is 24 April 2025."]]),
    ("scan-01", "Scanned Site Instruction", "other", "all", "2025-02-15", None, None, None),
    ("circular-08", "Circular 08 - Subgrade MDD Amendment", "circular", "all", "2025-05-01", "spec", "5.2.1", [
        ["Circular 08. Effective 1 May 2025. Amendment to Technical Specification clause 5.2.1: subgrade compaction must achieve 98 percent MDD instead of 97 percent MDD. All other acceptance conditions remain in force."]]),
    ("circular-09", "Circular 09 - WMM Lift Amendment", "circular", "all", "2025-06-01", "spec", "6.1.2", [
        ["Circular 09. Effective 1 June 2025. Amendment to Technical Specification clause 6.1.2: the maximum WMM compacted thickness per lift is reduced from 150 mm to 120 mm."]]),
    ("circular-10", "Circular 10 - Payment Certificate Amendment", "circular", "all", "2025-07-01", "contract", "13.4", [
        ["Circular 10. Effective 1 July 2025. Amendment to Contract Conditions clause 13.4: an interim payment certificate must be issued within 14 calendar days of a complete bill, replacing 21 calendar days."]]),
    ("circular-11", "Circular 11 - Sample Retention Amendment", "circular", "all", "2025-08-01", "manual", "2.3", [
        ["Circular 11. Effective 1 August 2025. Amendment to Quality Control Manual clause 2.3: retain laboratory samples for 45 calendar days after the test instead of 30 days."]]),
    ("circular-12", "Circular 12 - DBM Temperature Amendment", "circular", "all", "2025-09-01", "spec", "7.3.1", [
        ["Circular 12. Effective 1 September 2025. Amendment to Technical Specification clause 7.3.1: the minimum DBM laying temperature is 125 degrees Celsius instead of 120 degrees Celsius."]]),
    ("minutes-p1-a", "PKG-1 Bridge Meeting Minutes", "minutes", "PKG-1", "2025-03-12", None, None, [
        ["PKG-1 meeting, 12 March 2025. The north bridge bearing inspection at chainage 5+600 is scheduled for 18 March. The contractor must submit the bearing certificate before inspection."]]),
    ("minutes-p1-b", "PKG-1 Drainage Meeting Minutes", "minutes", "PKG-1", "2025-05-18", None, None, [
        ["PKG-1 meeting, 18 May 2025. Drainage at chainage 8+250 requires a temporary bypass channel before the monsoon. Review of bypass drawings is due 23 May."]]),
    ("minutes-p2-b", "PKG-2 Utility Meeting Minutes", "minutes", "PKG-2", "2025-05-02", None, None, [
        ["PKG-2 meeting, 2 May 2025. The overhead utility at chainage 14+100 will be shifted by 20 May. No embankment work may begin in the affected corridor before clearance."]]),
    ("minutes-p2-c", "PKG-2 Pavement Meeting Minutes", "minutes", "PKG-2", "2025-06-15", None, None, [
        ["PKG-2 meeting, 15 June 2025. DBM trial stretch at chainage 16+000 to 16+300 is scheduled for 22 June. Laboratory mix approval is required before the trial."]]),
    ("minutes-p3-a", "PKG-3 Land Meeting Minutes", "minutes", "PKG-3", "2025-04-05", None, None, [
        ["PKG-3 meeting, 5 April 2025. Land handover at chainage 2+700 is deferred until boundary stones are verified. The survey team will return on 11 April."]]),
    ("minutes-p3-b", "PKG-3 Culvert Meeting Minutes", "minutes", "PKG-3", "2025-07-09", None, None, [
        ["PKG-3 meeting, 9 July 2025. The eastern culvert at chainage 6+800 needs a revised wing-wall drawing. The engineer will issue comments by 14 July."]]),
    ("minutes-all", "Project Coordination Meeting Minutes", "minutes", "all", "2025-08-20", None, None, [
        ["All-package coordination meeting, 20 August 2025. The common quality audit begins 1 September. Each package must upload its monthly test register before the audit."]]),
    ("scan-02", "Scanned Drainage Instruction", "other", "all", "2025-05-10", None, None, None),
    ("safety", "Construction Safety Manual", "manual", "all", "2025-01-15", None, None, [
        ["Safety Manual 3.1: Workers entering a trench deeper than 1.5 metres must use an engineered shoring system.",
         "Safety Manual 3.2: A toolbox talk is required before each night paving shift."],
        ["Safety Manual 4.1: Traffic marshals must wear high-visibility jackets and carry illuminated batons after dusk."]]),
    ("earthworks-method", "Earthworks Method Statement", "other", "all", "2025-02-01", None, None, [
        ["Earthworks Method 1.1: Remove unsuitable topsoil to a depth of 150 mm before embankment placement.",
         "Earthworks Method 1.2: Place embankment material in uniform layers across the full carriageway width."],
        ["Earthworks Method 2.1: Scarify and moisture-condition the subgrade before final compaction."]]),
    ("pavement-plan", "Pavement Construction Plan", "other", "all", "2025-02-20", None, None, [
        ["Pavement Plan 1.1: The planned GSB trial is at chainage 1+000 to 1+300 in PKG-1.",
         "Pavement Plan 1.2: WMM paving equipment must be calibrated before the first production shift."],
        ["Pavement Plan 2.1: BC paving starts only after tack coat has cured for the approved interval."]]),
    ("lab-sop", "Laboratory Testing SOP", "manual", "all", "2025-03-05", None, None, [
        ["Laboratory SOP 1.1: Calibrate the nuclear density gauge at the start of each working day.",
         "Laboratory SOP 1.2: Record the calibration certificate number with every gauge reading."],
        ["Laboratory SOP 2.1: Store bitumen samples in sealed metal containers with chainage labels."]]),
    ("payment-register", "Interim Payment Guidance", "other", "all", "2025-03-20", None, None, [
        ["Payment Guidance 1.1: A complete running bill includes measurement sheets and the engineer's signed abstract.",
         "Payment Guidance 1.2: The contractor submits a separate tax invoice after certification."],
        ["Payment Guidance 2.1: Payment queries are recorded against the certificate number in the project register."]]),
    ("utility-plan", "Utility Relocation Plan", "other", "all", "2025-04-01", None, None, [
        ["Utility Plan 1.1: Relocation of the fibre-optic cable at chainage 9+900 is scheduled for 30 April.",
         "Utility Plan 1.2: The joint survey must verify cable depth before excavation."],
        ["Utility Plan 2.1: A signed handover note is required after utility diversion is complete."]]),
]


def write_pdf(path, pages):
    doc = canvas.Canvas(str(path), pagesize=A4)
    for number, lines in enumerate(pages, 1):
        doc.setFont("Helvetica-Bold", 15)
        doc.drawString(48, 790, path.stem.replace("-", " ").title())
        y = 745
        if lines[0] == "TEST FREQUENCY TABLE":
            doc.setFont("Helvetica-Bold", 12)
            doc.drawString(48, y, lines[0])
            y -= 35
            for i, line in enumerate(lines[1:]):
                x = 48
                cells = line.split(" | ")
                widths = [100, 125, 150, 130]
                doc.rect(48, y - 7, sum(widths), 26)
                doc.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 9)
                for cell, width in zip(cells, widths):
                    doc.drawString(x + 4, y + 3, cell)
                    x += width
                    doc.line(x, y - 7, x, y + 19)
                y -= 26
        else:
            for line in lines:
                doc.setFont("Helvetica", 10)
                # Natural line wrapping; keep each rule on a single page.
                import textwrap
                for wrapped in textwrap.wrap(line, width=92):
                    doc.drawString(48, y, wrapped)
                    y -= 15
                y -= 22
        doc.setFont("Helvetica", 9)
        doc.drawString(48, 35, f"Page {number}")
        doc.showPage()
    doc.save()


def write_scan(path):
    image = Image.new("RGB", (1400, 1900), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 37)
    except OSError:
        font = ImageFont.load_default(size=37)
    if path.stem == "scan-02":
        lines = ["SCANNED DRAINAGE INSTRUCTION 14", "Date: 10 May 2025", "Shoulder drainage at chainage 7+450", "must include a geotextile filter and a 150 mm", "outlet pipe before the monsoon. Inspect before backfill."]
    else:
        lines = ["SCANNED SITE INSTRUCTION 09", "Date: 15 February 2025", "Temporary traffic diversion at chainage 3+200", "must have reflective barricades and two flagmen", "during night work. Inspect before opening traffic."]
    for i, line in enumerate(lines):
        draw.text((110, 180 + i * 95), line, fill="black", font=font)
    image.save(path.with_suffix(".png"))
    pdf = canvas.Canvas(str(path), pagesize=A4)
    pdf.drawImage(str(path.with_suffix(".png")), 0, 0, width=A4[0], height=A4[1])
    pdf.save()
    path.with_suffix(".png").unlink()


def seed():
    with connect() as db:
        for username, role, packages in (("admin", "admin", []), ("engineer1", "engineer", ["PKG-1"]),
                                         ("engineer2", "engineer", ["PKG-2"]), ("engineer3", "engineer", ["PKG-3"]),
                                         ("head", "head_office", [])):
            db.execute("INSERT OR IGNORE INTO users(username,password_hash,role,packages) VALUES (?,?,?,?)",
                       (username, password_hash("Demo123!"), role, json.dumps(packages)))
    for logical_id, title, kind, package, effective, amended, clause, pages in SPECS:
        with connect() as db:
            if db.execute("SELECT 1 FROM documents WHERE logical_id=? LIMIT 1", (logical_id,)).fetchone():
                continue
        path = data_dir() / "uploads" / (logical_id + ".pdf")
        if pages is None:
            write_scan(path)
        else:
            write_pdf(path, pages)
        with connect() as db:
            doc_id = db.execute("""INSERT INTO documents
              (logical_id,version,title,kind,issue_date,effective_date,package,amends_logical_id,amends_clause,path,status)
              VALUES (?,1,?,?,?,?,?,?,?,?,'queued')""",
              (logical_id, title, kind, effective, effective, package, amended, clause, str(path))).lastrowid
        index_document(doc_id)
