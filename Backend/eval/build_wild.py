"""
"Wild" golden records: irregular resumes written as raw HTML/DOCX, not through the layout templates
of build_golden.py. Each copies a habit seen in real resumes (LaTeX style, one-line entries, no
bullets, inline dates, caps names, Europass labels, combined headings …). Invented people.

    python -m eval.build_wild
"""
import io
import json

from eval.build_golden import OUT, PDF_URL


def rec(id, split, body, name="", email="", phone="", location="", links=(), headline="", summary="", skills=(),
        work=(), education=(), projects=(), certs=(), awards=(), langs=(), docx=False):
    return {"id": id, "split": split, "body": body, "docx": docx, "expected": {
        "basics": {"name": name, "email": email, "phone": phone, "location": location, "links": list(links),
                   "headline": headline, "summary": summary},
        "skills": list(skills),
        # optional trailing values (schema v2, D-019): work url; education location; project description, status, url
        "work": [dict(zip(("position", "company", "location", "start", "end", "bullets", "url"), w)) for w in work],
        "education": [dict(zip(("degree", "field", "institution", "start", "end", "score", "location"), e)) for e in education],
        "projects": [dict(zip(("name", "technologies", "bullets", "description", "status", "url"), p)) for p in projects],
        "certificates": list(certs), "awards": list(awards), "languages": list(langs)}}


R = "<span style='float:right'>{}</span>"
WILD = [
 # LaTeX "Jake" style: company/location row, title/date row, link lines, combined heading
 rec("w01", "wild", """<style>body{font:10pt 'Liberation Serif'}h1{text-align:center;font-size:24pt;font-weight:normal;margin:0}h2{font:bold 12pt 'Liberation Serif';border-bottom:1px solid;margin:8px 0 2px}p{margin:1px 0}ul{margin:1px 0}</style>
<h1>Ritika Sharma</h1><p style='text-align:center'>9812345670 | ritika.sharma@example.com | linkedin.com/in/ritikasharma | github.com/ritikas</p>
<h2>EDUCATION</h2><p>Chitkara University <span style='float:right'>Rajpura, Punjab</span></p><p><i>Bachelor of Engineering in Computer Science <span style='float:right'>Aug 2021 – May 2025</span></i></p>
<h2>PROFESSIONAL EXPERIENCE</h2><p>Quanta Softech Pvt Ltd. <span style='float:right'>Remote</span></p><p><i>Backend Developer Intern <span style='float:right'>June 2024 – Aug 2024</span></i></p><ul><li>Wrote 24 REST endpoints in FastAPI for an inventory product used by three warehouses, and documented every one of them in Swagger for the mobile team.</li><li>Reduced average query time from 900 ms to 120 ms.</li></ul><p>GitHub: github.com/ritikas/inventory</p>
<h2>KEY PROJECTS</h2><p>PlantDoc – Leaf Disease Detector <span style='float:right'>Completed</span></p><p><i>Computer Vision App <span style='float:right'>Python, TensorFlow, Flask</span></i></p><ul><li>Classified 38 leaf diseases with 94% accuracy.</li></ul><p>GitHub: github.com/ritikas/plantdoc</p>
<p>Split Fare <span style='float:right'>In Progress</span></p><p><i>Mobile Application <span style='float:right'>Flutter, Firebase</span></i></p><ul><li>Splits cab fares between friends by distance.</li></ul>
<h2>TECHNICAL SKILLS</h2><p><b>Languages:</b> Python, Java, SQL</p><p><b>Frameworks:</b> FastAPI, Flask, Flutter</p>
<h2>ACHIEVEMENTS &amp; CERTIFICATIONS</h2><p>SQL (Intermediate) Certification, HackerRank</p><p>Winner, Smart Campus Hackathon 2023</p>""",
  "Ritika Sharma", "ritika.sharma@example.com", "9812345670", "", ["linkedin.com/in/ritikasharma", "github.com/ritikas"], "", "",
  ["Python", "Java", "SQL", "FastAPI", "Flask", "Flutter"],
  [("Backend Developer Intern", "Quanta Softech Pvt Ltd.", "Remote", "2024-06", "2024-08", ["Wrote 24 REST endpoints in FastAPI for an inventory product used by three warehouses, and documented every one of them in Swagger for the mobile team.", "Reduced average query time from 900 ms to 120 ms."], "github.com/ritikas/inventory")],
  [("Bachelor of Engineering", "Computer Science", "Chitkara University", "2021-08", "2025-05", "", "Rajpura, Punjab")],
  [("PlantDoc – Leaf Disease Detector", "", ["Classified 38 leaf diseases with 94% accuracy."], "Computer Vision App", "Completed", "github.com/ritikas/plantdoc"),
   ("Split Fare", "", ["Splits cab fares between friends by distance."], "Mobile Application", "In Progress")],
  ["SQL (Intermediate) Certification, HackerRank"], ["Winner, Smart Campus Hackathon 2023"]),
 # one-line entries "Title, Company (dates)" and paragraphs instead of bullets
 rec("w02", "wild", """<style>body{font:11pt 'Liberation Sans'}h1{font-size:18pt}h2{font-size:13pt;margin:12px 0 4px}</style><h1>MARCUS BELL</h1><p>12 Elm Street, Portland, OR 97201<br>Phone: 503-555-0129<br>Email: marcus.bell@example.com</p>
<h2>Objective</h2><p>Experienced restaurant manager seeking a regional operations role.</p>
<h2>Employment</h2><p><b>General Manager, Copper Kettle Restaurants (May 2018 - Present)</b><br>Run a 120-seat restaurant with a staff of 34 and yearly sales of $3.1 million. Reduced food waste by 22% through weekly inventory counts.</p>
<p><b>Assistant Manager, Harvest Grill (January 2014 - April 2018)</b><br>Scheduled 25 employees and handled vendor orders for two locations in the metro area.</p>
<h2>Education</h2><p>Associate Degree in Hospitality Management, Portland Community College, 2013</p>
<h2>Skills</h2><ul><li>Inventory control</li><li>Staff scheduling</li><li>P&amp;L management</li><li>Food safety</li></ul>""",
  "Marcus Bell", "marcus.bell@example.com", "503-555-0129", "12 Elm Street, Portland, OR 97201", [], "", "Experienced restaurant manager seeking a regional operations role.",
  ["Inventory control", "Staff scheduling", "P&L management", "Food safety"],
  [("General Manager", "Copper Kettle Restaurants", "", "2018-05", "", ["Run a 120-seat restaurant with a staff of 34 and yearly sales of $3.1 million. Reduced food waste by 22% through weekly inventory counts."]),
   ("Assistant Manager", "Harvest Grill", "", "2014-01", "2018-04", ["Scheduled 25 employees and handled vendor orders for two locations in the metro area."])],
  [("Associate Degree", "Hospitality Management", "Portland Community College", "", "2013", "")]),
 # Word template, "Company | City | Title" line, dates on their own line above
 rec("w03", "wild", [("title", "Elena Petrova"), ("p", "Sofia, Bulgaria · +359 88 812 3456 · elena.petrova@example.com · linkedin.com/in/elenapetrova"),
   ("h", "Profile"), ("p", "Financial analyst who builds models that executives actually use."),
   ("h", "Experience"), ("p", "06/2019 – Present"), ("b", "Financial Analyst | Balkan Telecom | Sofia"), ("li", "Built a five-year forecast model used in two acquisitions."), ("li", "Cut the budget cycle from 10 weeks to 6."),
   ("p", "09/2016 – 05/2019"), ("b", "Junior Analyst | Danube Bank | Sofia"), ("li", "Prepared daily liquidity reports for treasury."),
   ("h", "Education"), ("p", "2012 – 2016"), ("b", "BSc Finance | University of National and World Economy"),
   ("h", "Skills & Expertise"), ("p", "Excel • VBA • Power BI • SQL • Financial Modelling"), ("h", "Languages"), ("p", "Bulgarian (Native), English (Fluent), German (B1)")],
  "Elena Petrova", "elena.petrova@example.com", "+359 88 812 3456", "Sofia, Bulgaria", ["linkedin.com/in/elenapetrova"], "", "Financial analyst who builds models that executives actually use.",
  ["Excel", "VBA", "Power BI", "SQL", "Financial Modelling"],
  [("Financial Analyst", "Balkan Telecom", "Sofia", "2019-06", "", ["Built a five-year forecast model used in two acquisitions.", "Cut the budget cycle from 10 weeks to 6."]),
   ("Junior Analyst", "Danube Bank", "Sofia", "2016-09", "2019-05", ["Prepared daily liquidity reports for treasury."])],
  [("BSc", "Finance", "University of National and World Economy", "2012", "2016", "")], langs=["Bulgarian", "English", "German"], docx=True),
 # same company, several positions; ampersand headings; dashes as bullets; abbreviated years
 rec("w04", "wild", """<style>body{font:10.5pt 'Liberation Sans'}h1{font-size:20pt;margin:0}h2{font-size:11pt;background:#eee;margin:10px 0 3px}p{margin:2px 0}</style><h1>Thabo Nkosi</h1><p>Software Engineering Lead</p><p>thabo.nkosi@example.com &nbsp; | &nbsp; +27 82 123 4567 &nbsp; | &nbsp; Johannesburg, South Africa &nbsp; | &nbsp; https://github.com/tnkosi</p>
<h2>SUMMARY OF QUALIFICATIONS</h2><p>Lead engineer with ten years in insurance technology.</p>
<h2>WORK EXPERIENCE</h2><p><b>Jacaranda Insurance</b>, Johannesburg</p><p>Engineering Lead, Mar 2020 – Present</p><p>- Lead a team of nine engineers building the claims platform.</p><p>- Cut claim processing time from 6 days to 9 hours.</p><p>Senior Developer, Feb 2016 – Feb 2020</p><p>- Wrote the quoting engine that prices 40,000 policies a month.</p>
<h2>EDUCATION &amp; TRAINING</h2><p>BSc (Hons) Computer Science, University of the Witwatersrand, 2011 – 2014</p>
<h2>TOOLS &amp; TECHNOLOGIES</h2><p>C#, .NET, Azure, SQL Server, Angular, Docker</p>
<h2>CERTIFICATIONS &amp; COURSES</h2><p>- Microsoft Certified: Azure Developer Associate (2021)</p><p>- Scrum Alliance CSM (2018)</p>""",
  "Thabo Nkosi", "thabo.nkosi@example.com", "+27 82 123 4567", "Johannesburg, South Africa", ["github.com/tnkosi"], "Software Engineering Lead", "Lead engineer with ten years in insurance technology.",
  ["C#", ".NET", "Azure", "SQL Server", "Angular", "Docker"],
  [("Engineering Lead", "Jacaranda Insurance", "Johannesburg", "2020-03", "", ["Lead a team of nine engineers building the claims platform.", "Cut claim processing time from 6 days to 9 hours."]),
   ("Senior Developer", "Jacaranda Insurance", "Johannesburg", "2016-02", "2020-02", ["Wrote the quoting engine that prices 40,000 policies a month."])],
  [("BSc (Hons)", "Computer Science", "University of the Witwatersrand", "2011", "2014", "")], certs=["Microsoft Certified: Azure Developer Associate", "Scrum Alliance CSM"]),
 # no summary, two-line wrapped bullets, month ranges, project dates, icon glyphs in contact line
 rec("w05", "wild", """<style>body{font:10pt 'Liberation Sans'}h1{font-size:22pt;margin:0}h2{font-size:12pt;color:#246;margin:9px 0 2px}p{margin:1px 0}ul{margin:2px 0;list-style:square}</style><h1>Yuki Tanaka</h1><p>◆ Tokyo, Japan &nbsp; ☎ +81 90 1234 5678 &nbsp; ✉ yuki.tanaka@example.com</p>
<h2>Education</h2><p><b>Waseda University</b> – B.S. Information Science <span style='float:right'>Apr 2018 – Mar 2022</span></p><p>GPA: 3.8/4.0</p>
<h2>Internship Experience</h2><p><b>Software Engineer Intern – Sakura Mobility</b> <span style='float:right'>Jul – Sep 2021</span></p><ul><li>Implemented a route planner in Rust that reduced the average trip time of 600 delivery bikes by eleven percent over a three month pilot in two wards.</li></ul>
<h2>Projects</h2><p><b>Kanji Trainer</b> (Swift, CoreML) <span style='float:right'>2021</span></p><ul><li>Recognises handwritten kanji on device with 97% accuracy.</li></ul><p><b>Train Delay Bot</b> (Python) <span style='float:right'>2020</span></p><ul><li>Posts delays for 12 lines to a chat channel.</li></ul>
<h2>Skills</h2><p><b>Programming:</b> Rust, Swift, Python (NumPy, PyTorch)</p><p><b>Tools:</b> Git, Linux</p><h2>Languages</h2><p>Japanese – Native, English – TOEIC 910</p>""",
  "Yuki Tanaka", "yuki.tanaka@example.com", "+81 90 1234 5678", "Tokyo, Japan", [], "", "",
  ["Rust", "Swift", "Python", "NumPy", "PyTorch", "Git", "Linux"],
  [("Software Engineer Intern", "Sakura Mobility", "", "2021-07", "2021-09", ["Implemented a route planner in Rust that reduced the average trip time of 600 delivery bikes by eleven percent over a three month pilot in two wards."])],
  [("B.S.", "Information Science", "Waseda University", "2018-04", "2022-03", "3.8/4.0")],
  [("Kanji Trainer", "", ["Recognises handwritten kanji on device with 97% accuracy."]), ("Train Delay Bot", "", ["Posts delays for 12 lines to a chat channel."])], langs=["Japanese", "English"]),
 # title-case heading with colon, comma lists over lines, "Company — Title", graduation year only
 rec("w06", "wild", [("title", "Dr. Amina Yusuf"), ("p", "Clinical Pharmacist"), ("p", "amina.yusuf@example.com | 0712 345 678 | Nairobi, Kenya"),
   ("h", "Professional Summary:"), ("p", "Pharmacist with eight years in hospital settings and a focus on antimicrobial stewardship."),
   ("h", "Professional Experience:"), ("b", "Nairobi Heights Hospital — Clinical Pharmacist"), ("p", "Jan 2019 to date"), ("li", "Reviewed 60 prescriptions a day and cut dosing errors by 35%."), ("li", "Started an antibiotic stewardship round covering four wards."),
   ("b", "Rift Pharmacy — Pharmacist"), ("p", "Aug 2015 to Dec 2018"), ("li", "Dispensed medication and advised 100 patients a day."),
   ("h", "Education:"), ("b", "Bachelor of Pharmacy"), ("p", "University of Nairobi, 2015"), ("h", "Licenses:"), ("li", "Pharmacy and Poisons Board Registration"), ("h", "Key Skills:"), ("li", "Antimicrobial stewardship"), ("li", "Patient counselling"), ("li", "Inventory management"),
   ("h", "References"), ("p", "Available on request.")],
  "Dr. Amina Yusuf", "amina.yusuf@example.com", "0712 345 678", "Nairobi, Kenya", [], "Clinical Pharmacist", "Pharmacist with eight years in hospital settings and a focus on antimicrobial stewardship.",
  ["Antimicrobial stewardship", "Patient counselling", "Inventory management"],
  [("Clinical Pharmacist", "Nairobi Heights Hospital", "", "2019-01", "", ["Reviewed 60 prescriptions a day and cut dosing errors by 35%.", "Started an antibiotic stewardship round covering four wards."]),
   ("Pharmacist", "Rift Pharmacy", "", "2015-08", "2018-12", ["Dispensed medication and advised 100 patients a day."])],
  [("Bachelor of Pharmacy", "", "University of Nairobi", "", "2015", "")], certs=["Pharmacy and Poisons Board Registration"], docx=True),
 # sidebar on a coloured background built with absolute positions; wrapped company names
 rec("w07", "wild", """<style>@page{margin:0}body{font:10pt 'Liberation Sans';margin:0}.l{position:absolute;left:0;top:0;width:62mm;height:297mm;background:#dfe7ee;padding:12mm 8mm;box-sizing:border-box}.r{margin-left:62mm;padding:12mm 12mm}h1{margin:0;font-size:21pt}h3{font-size:11pt;margin:12px 0 4px;letter-spacing:1px}p{margin:2px 0}ul{margin:2px 0;padding-left:14px}</style>
<div class=l><h3>CONTACT</h3><p>Montreal, QC</p><p>514-555-0177</p><p>camille.roy@example.com</p><h3>EDUCATION</h3><p><b>B.A. Translation</b></p><p>Université de Montréal</p><p>2010 - 2013</p><h3>SKILLS</h3><ul><li>SDL Trados</li><li>MemoQ</li><li>Editing</li><li>Terminology</li></ul><h3>LANGUAGES</h3><p>French</p><p>English</p><p>Spanish</p></div>
<div class=r><h1>Camille Roy</h1><p>Senior Translator</p><h3>PROFILE</h3><p>Translator of legal and technical texts between French and English for more than ten years.</p><h3>EXPERIENCE</h3><p><b>Senior Translator</b></p><p>Lexica Language Services, Montreal</p><p>2017 - Present</p><ul><li>Translate 12,000 words a week for five law firms with a revision rate under two percent across all clients.</li><li>Trained six junior translators.</li></ul><p><b>Translator</b></p><p>Federal Translation Bureau, Ottawa</p><p>2013 - 2017</p><ul><li>Translated parliamentary reports under daily deadlines.</li></ul><h3>AWARDS</h3><p>Translator of the Year 2021</p></div>""",
  "Camille Roy", "camille.roy@example.com", "514-555-0177", "Montreal, QC", [], "Senior Translator", "Translator of legal and technical texts between French and English for more than ten years.",
  ["SDL Trados", "MemoQ", "Editing", "Terminology"],
  [("Senior Translator", "Lexica Language Services", "Montreal", "2017", "", ["Translate 12,000 words a week for five law firms with a revision rate under two percent across all clients.", "Trained six junior translators."]),
   ("Translator", "Federal Translation Bureau", "Ottawa", "2013", "2017", ["Translated parliamentary reports under daily deadlines."])],
  [("B.A.", "Translation", "Université de Montréal", "2010", "2013", "")], awards=["Translator of the Year 2021"], langs=["French", "English", "Spanish"]),
 # two pages, unknown sections, volunteering, job without a known title word
 rec("w08", "wild", """<style>body{font:11pt 'Liberation Serif'}h1{font-size:19pt;margin:0}h2{font-size:12.5pt;margin:12px 0 3px}p{margin:2px 0}</style><h1>Peter Lindqvist</h1><p>Malmö, Sweden | peter.lindqvist@example.com | +46 70 123 45 67</p><h2>About Me</h2><p>Craft brewer turned operations generalist.</p>
<h2>Career History</h2><p><b>Head Brewer</b> — Öresund Brewery, Malmö <span style='float:right'>2016 – 2023</span></p><ul><li>Scaled output from 200 to 1,900 hectolitres per year.</li><li>Won two export contracts.</li></ul><p><b>Cellar Hand</b> — Skåne Ales, Lund <span style='float:right'>2013 – 2016</span></p><ul><li>Ran the bottling line.</li></ul>
<h2>Academic Background</h2><p>Diploma in Brewing Technology — Lund Technical College <span style='float:right'>2012</span></p>
<h2>Core Competencies</h2><p>Fermentation control, Quality assurance, Budgeting, Supplier negotiation</p><div style='page-break-before:always'></div><h2>Volunteering</h2><p>Coach, Malmö Youth Football, 2015 – Present</p><h2>Interests</h2><p>Sailing, bread baking</p>""",
  "Peter Lindqvist", "peter.lindqvist@example.com", "+46 70 123 45 67", "Malmö, Sweden", [], "", "Craft brewer turned operations generalist.",
  ["Fermentation control", "Quality assurance", "Budgeting", "Supplier negotiation"],
  [("Head Brewer", "Öresund Brewery", "Malmö", "2016", "2023", ["Scaled output from 200 to 1,900 hectolitres per year.", "Won two export contracts."]),
   ("Cellar Hand", "Skåne Ales", "Lund", "2013", "2016", ["Ran the bottling line."])],
  [("Diploma", "Brewing Technology", "Lund Technical College", "", "2012", "")]),
 # LaTeX one-pager (Q7.6-Q7.9): italic project sub-title + status, "GitHub:" lines under a job and projects,
 # skills with parentheses, labelled certificates "(Issuer, Year)", school location on the right
 rec("w09", "wild", """<style>body{font:10pt 'Liberation Serif'}h1{text-align:center;font-size:24pt;margin:0}h2{font:bold 12pt 'Liberation Serif';border-bottom:1px solid;margin:8px 0 2px}p{margin:1px 0}ul{margin:1px 0;list-style:none}li:before{content:'– '}</style>
<h1>Aarav Mehta</h1><p style='text-align:center'>9876501234 | aarav.mehta@example.com | linkedin.com/in/aaravmehta | github.com/aaravm</p>
<h2>PROFESSIONAL SUMMARY</h2><p>Detail-oriented Information Technology graduate with hands-on experience in SQL, Excel and Python dashboards, looking for an entry-level data analyst role.</p>
<h2>TECHNICAL SKILLS</h2><p><b>Programming &amp; Query Languages:</b> SQL, Python, R</p><p><b>Data Analysis:</b> Advanced Excel (Pivot Tables, VLOOKUP), Data Cleaning, Data Visualization</p><p><b>Database &amp; Backend:</b> PostgreSQL, Firebase (Firestore, Authentication, Hosting)</p><p><b>Tools &amp; Platforms:</b> Git, Tableau, Jupyter</p>
<h2>EDUCATION</h2><p><b>Amity University, Noida</b> <span style='float:right'>Noida, Uttar Pradesh</span></p><p><i>Bachelor of Technology in Information Technology <span style='float:right'>Aug 2021 – May 2025</span></i></p>
<h2>PROFESSIONAL EXPERIENCE</h2><p><b>Brightline Analytics Pvt Ltd.</b> <span style='float:right'>Remote</span></p><p><i>Data Analyst Intern <span style='float:right'>Jan 2024 – Apr 2024</span></i></p><ul><li>Cleaned and merged sales data from four regional spreadsheets into one weekly report for the sales team.</li><li>Wrote SQL queries that cut the monthly reporting effort from two days to three hours.</li></ul><p><i>GitHub:</i> github.com/aaravm/brightline-reports</p>
<h2>KEY PROJECTS</h2><p><b>RetailPulse – Sales Insight Dashboard</b> <span style='float:right'>In Progress</span></p><p><i>Business Intelligence Tool <span style='float:right'>Python, PostgreSQL, Tableau</span></i></p><ul><li>Building a dashboard that shows daily sales, returns and stock levels for a chain of twelve stores.</li><li>Designing the PostgreSQL schema and the nightly import from the point-of-sale exports.</li></ul><p><i>GitHub:</i> github.com/aaravm/retailpulse</p>
<p><b>QueueLess</b> <span style='float:right'>Completed</span></p><p><i>Mobile Web Application <span style='float:right'>React.js, Firebase</span></i></p><ul><li>Built a virtual queue for a college canteen used by 300 students a day.</li></ul><p><i>GitHub:</i> github.com/aaravm/queueless</p>
<h2>ACHIEVEMENTS &amp; CERTIFICATIONS</h2><p><b>Technical Certifications:</b> Python (Basic) Certification (HackerRank, 2024)</p><p><b>Hackathon Achievements:</b> Winner, Smart City Hackathon (2024) — built a parking finder in 24 hours</p>
<h2>ADDITIONAL INFORMATION</h2><p><b>Data Handling:</b> Experience with structured and semi-structured datasets</p><p><b>Learning Agility:</b> Quick learner who adapts to new tools</p>""",
  "Aarav Mehta", "aarav.mehta@example.com", "9876501234", "", ["linkedin.com/in/aaravmehta", "github.com/aaravm"], "",
  "Detail-oriented Information Technology graduate with hands-on experience in SQL, Excel and Python dashboards, looking for an entry-level data analyst role.",
  ["SQL", "Python", "R", "Advanced Excel", "Pivot Tables", "VLOOKUP", "Data Cleaning", "Data Visualization", "PostgreSQL",
   "Firebase (Firestore, Authentication, Hosting)", "Git", "Tableau", "Jupyter"],
  [("Data Analyst Intern", "Brightline Analytics Pvt Ltd.", "Remote", "2024-01", "2024-04",
    ["Cleaned and merged sales data from four regional spreadsheets into one weekly report for the sales team.",
     "Wrote SQL queries that cut the monthly reporting effort from two days to three hours."], "github.com/aaravm/brightline-reports")],
  [("Bachelor of Technology", "Information Technology", "Amity University, Noida", "2021-08", "2025-05", "", "Noida, Uttar Pradesh")],
  [("RetailPulse – Sales Insight Dashboard", "Python, PostgreSQL, Tableau",
    ["Building a dashboard that shows daily sales, returns and stock levels for a chain of twelve stores.",
     "Designing the PostgreSQL schema and the nightly import from the point-of-sale exports."],
    "Business Intelligence Tool", "In Progress", "github.com/aaravm/retailpulse"),
   ("QueueLess", "React.js, Firebase", ["Built a virtual queue for a college canteen used by 300 students a day."],
    "Mobile Web Application", "Completed", "github.com/aaravm/queueless")],
  ["Python (Basic) Certification"], ["Hackathon Achievements: Winner, Smart City Hackathon — built a parking finder in 24 hours"]),
]


def docx_bytes(blocks):
    from docx import Document
    doc = Document()
    for kind, text in blocks:
        if kind == "title":
            doc.add_heading(text, 0)
        elif kind == "h":
            doc.add_heading(text, 1)
        elif kind == "li":
            doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph().add_run(text).bold = kind == "b"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def main(only=()):
    import httpx
    for w in WILD:
        if only and w["id"] not in only:
            continue
        ext = "docx" if w["docx"] else "pdf"
        if w["docx"]:
            data = docx_bytes(w["body"])
        else:
            resp = httpx.post(PDF_URL, content=("<!doctype html><meta charset=utf-8>" + w["body"]).encode(), timeout=60)
            resp.raise_for_status()
            data = resp.content
        (OUT / f"{w['id']}.{ext}").write_bytes(data)
        meta = {"file": f"{w['id']}.{ext}", "layout": "wild", "split": w["split"], "expected": w["expected"]}
        (OUT / f"{w['id']}.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wild records written:", ", ".join(only) if only else len(WILD))


if __name__ == "__main__":
    import sys
    main(tuple(sys.argv[1:]))      # python -m eval.build_wild w09  -> rebuild only those records
