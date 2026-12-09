"""Word lists for the rule-based parser: section headings, job titles, degrees, places."""
import re
from typing import Optional

_HEADINGS = {
    "contact": "contact|contact info|contact information|contact details|personal info|personal information|personal details|details",
    "summary": "summary|professional summary|executive summary|career summary|profile|professional profile|about|about me|objective|"
               "career objective|professional objective|summary of qualifications|personal statement|profile summary|career profile",
    "work": "experience|work experience|professional experience|employment|employment history|work history|career history|"
            "relevant experience|industry experience|internship|internships|internship experience|work experience and internships|"
            "experience and internships|professional background|teaching experience|clinical experience|research experience|"
            "job experience|professional history|training and internships|internships and training",
    "education": "education|academic background|academics|academic qualifications|educational qualifications|educational qualification|"
                 "qualifications|education and training|academic details|academic history|educational background|education details|academic profile",
    "projects": "projects|academic projects|personal projects|key projects|project experience|selected projects|projects undertaken|"
                "technical projects|side projects|major projects|project work|notable projects",
    "skills": "skills|technical skills|key skills|core competencies|competencies|technologies|technical proficiency|technical expertise|"
              "skills and tools|skills and technologies|tools and technologies|areas of expertise|expertise|core skills|skill set|skillset|"
              "professional skills|software skills|technical skill|it skills|skills summary|skills and expertise|soft skills|tech stack|"
              "skills and abilities|skills and competencies|relevant skills|key competencies|technical summary",
    "certificates": "certifications|certificates|certification|licenses and certifications|certifications and licenses|licenses|"
                    "courses and certifications|certifications and courses|courses|technical certifications|certifications and training|training and certifications|"
                    "professional certifications|licensure|training|trainings|professional development|coursework and certifications",
    "awards": "awards|achievements|honors|honours|awards and honors|honors and awards|accomplishments|"
              "key achievements|honors and scholarships|recognition|awards and recognition|scholarships|honors and achievements",
    "languages": "languages|language|languages known|language skills|language proficiency|spoken languages",
    "extra": "interests|hobbies|hobbies and interests|references|volunteering|volunteer experience|volunteer work|publications|activities|"
             "extracurricular activities|extra curricular activities|extracurriculars|leadership|leadership experience|"
             "positions of responsibility|position of responsibility|declaration|affiliations|memberships|professional memberships|"
             "community involvement|strengths|personal interests|patents|conferences|relevant coursework|coursework|workshops|research|"
             "professional affiliations|leadership and activities|personal traits|additional information",
}
HEADINGS = {h: key for key, names in _HEADINGS.items() for h in names.split("|")}


def heading_key(text: str) -> Optional[str]:
    """Section for a heading line, else None."""
    if len(text) > 48 or "\t" in text:
        return None
    t = text
    if re.fullmatch(r"(?:\S ){3,}\S", t):             # letter-spaced: "E X P E R I E N C E"
        t = re.sub(r"(?<=\S) (?=\S)", "", t)
    t = re.sub(r"[&/+]", " and ", t.lower())
    t = re.sub(r"[^a-z ]", " ", t) if not re.search(r"\d", t) else ""
    t = re.sub(r"\s+", " ", t).strip()
    if t in HEADINGS:
        return HEADINGS[t]
    keys = [HEADINGS.get(part.strip()) for part in t.split(" and ")]
    if len(keys) > 1 and all(keys):                   # "Achievements & Certifications"
        return "mixed" if set(keys) == {"awards", "certificates"} else keys[0]
    return None


TITLE = re.compile(r"\b(?:engineer|developer|manager|analyst|intern|internee|trainee|apprentice|designer|director|associate|lead|officer|"
    r"consultant|architect|administrator|admin|specialist|coordinator|executive|scientist|planner|tester|accountant|strategist|representative|"
    r"assistant|head|president|founder|co-?founder|writer|editor|technician|supervisor|recruiter|chef|cook|driver|cashier|professor|"
    r"lecturer|tutor|instructor|researcher|fellow|programmer|owner|clerk|agent|advisor|adviser|counsel(?:l)?or|therapist|pharmacist|"
    r"physician|doctor|attorney|lawyer|paralegal|auditor|buyer|merchandiser|teacher|nurse|partner|sde|swe|ceo|cto|coo|cfo|vp|"
    r"marketer|copywriter|journalist|photographer|animator|artist|producer|barista|server|receptionist|secretary|bookkeeper|controller|"
    r"economist|statistician|underwriter|broker|trader|banker|teller|surveyor|estimator|foreman|electrician|plumber|mechanic|welder|"
    r"operator|machinist|inspector|dispatcher|librarian|translator|interpreter|investigator|paramedic|caregiver|coach|trainer|evangelist|"
    r"ambassador|volunteer|facilitator|principal|chief|generalist|freelancer|contractor|scrum master|product owner)s?\b", re.I)

INSTITUTION = re.compile(r"\b(?:university|college|institute|institution|school|academy|polytechnic|politecnico|universit[àéä]t?|universidad|"
    r"universidade|université|hochschule|faculty|vidyalaya|vidyapeeth|vidya|gymnasium|lyc[ée]e|[ée]cole|bits|iit|iiit|nit|iim|mit|"
    r"[A-Z]{2,6}U)\b", re.I)
_INST_ACR = re.compile(r"\b(?:BITS|IIT|IIIT|NIT|IIM|MIT|NID|NIFT|VIT|SRM|UCLA|[A-Z]{2,5}U)\b")
_INST_WORD = re.compile(r"\b(?:universit\w*|college|institut\w*|school|academy|polytechnic\w*|politecnico|hochschule|vidyalaya|vidyapeeth|"
                        r"gymnasium|lyc[ée]e|[ée]cole|faculty|conservatory|seminary)\b", re.I)


def is_institution(text: str) -> bool:
    return bool(_INST_WORD.search(text) or _INST_ACR.search(text))


DEGREE = re.compile(
    r"(?<![A-Za-z])(?:"
    r"(?:bachelor|master|doctor|associate)(?:['’]?s)?(?:\s+degree)?(?:\s+of\s+(?:applied\s+)?(?:computer\s+applications?|business\s+administration|"
    r"science|arts|engineering|technology|commerce|education|fine\s+arts|laws?|medicine|philosophy|design|architecture|pharmacy|"
    r"social\s+work|public\s+health|music|nursing))?"
    r"|b\.?\s?tech|m\.?\s?tech|b\.?\s?eng?\b\.?|m\.?\s?eng\b\.?|b\.e\.?|m\.e\.?|b\.?\s?sc\b\.?(?:\s*\(hons?\.?\))?|m\.?\s?sc\b\.?|b\.?\s?com\b\.?|m\.?\s?com\b\.?|"
    r"b\.?\s?des\b\.?|m\.?\s?des\b\.?|b\.?c\.?a\b\.?|m\.?c\.?a\b\.?|b\.?b\.?a\b\.?|m\.?b\.?a\b\.?|b\.a\.?|m\.a\.?|BA|MA|BS|MS|BE|ME|"
    r"b\.s\.?|m\.s\.?|ph\.?\s?d\b\.?|d\.?phil|m\.?phil|b\.?arch|m\.?arch|b\.?ed\b|m\.?ed\b|ll\.?b\b\.?|ll\.?m\b\.?|mbbs|m\.?d\b\.|b\.?pharm\w*|m\.?pharm\w*|"
    r"pgdm|pgdca|diploma|post[- ]?graduate diploma|advanced diploma|high school diploma|ged|"
    r"class\s+(?:x{1,2}i{0,2}|1[02]|\d+th)|1[02]th(?:\s+(?:standard|class|grade))?|x{1,2}i{0,2}th|hsc|ssc|hsc/ssc|cbse|icse|intermediate|"
    r"higher secondary|senior secondary|secondary school|matriculation|a[- ]levels?|gcse|abitur|baccalaur[ée]at|"
    r"licence|foundation degree|hnd|btec|nvq"
    r")(?![A-Za-z])", re.I)
_CASED = {"ba", "ma", "bs", "ms", "be", "me"}


def find_degree(text: str):
    """First degree in the text; two-letter forms must be capitals ("BE", not "be")."""
    for m in DEGREE.finditer(text):
        if m.group().lower() in _CASED and not m.group().isupper():
            continue
        return m
    return None


SCORE = re.compile(r"(?:c?gpa|percentage|score|grade|marks)\s*[:\-–]?\s*\d+(?:\.\d+)?\s*(?:/\s*\d+(?:\.\d+)?|%)?|"
                   r"\d+(?:\.\d+)?\s*(?:/\s*\d+(?:\.\d+)?)?\s*(?:c?gpa|cpi|sgpa)\b|\b\d{1,2}(?:\.\d+)?\s*/\s*(?:4(?:\.0+)?|5(?:\.0+)?|10(?:\.0+)?|100)\b|"
                   r"\b\d{2}(?:\.\d+)?\s?%|\b(?:2:1|2:2|1st|first)(?:\s+class)?(?:\s+hono(?:u)?rs)?(?=\s*$)|\b(?:summa|magna)?\s?cum laude\b|"
                   r"\b(?:first class(?: with distinction)?|distinction)\b", re.I)

COUNTRIES = set("""afghanistan albania algeria argentina armenia australia austria azerbaijan bahrain bangladesh belarus belgium bolivia
brazil bulgaria cambodia cameroon canada chile china colombia croatia cuba cyprus czechia denmark ecuador egypt estonia ethiopia finland france
georgia germany ghana greece guatemala hungary iceland india indonesia iran iraq ireland israel italy jamaica japan jordan kazakhstan kenya kuwait
latvia lebanon lithuania luxembourg malaysia malta mexico moldova mongolia morocco myanmar nepal netherlands nigeria norway oman pakistan panama
paraguay peru philippines poland portugal qatar romania russia rwanda senegal serbia singapore slovakia slovenia spain sudan sweden switzerland
syria taiwan tanzania thailand tunisia turkey uae uganda uk ukraine uruguay usa us venezuela vietnam yemen zambia zimbabwe england scotland
wales""".split()) | {"united states", "united kingdom", "united arab emirates", "south africa", "new zealand", "hong kong", "saudi arabia",
                     "sri lanka", "south korea", "costa rica", "czech republic", "puerto rico", "the netherlands"}
REGIONS = set("""AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD
TN TX UT VT VA WA WV WI WY DC ON QC BC AB MB NS NSW VIC QLD SA UAE UK USA US""".split())
CITIES = set("""mumbai delhi bengaluru bangalore hyderabad chennai kolkata pune ahmedabad jaipur lucknow nagpur indore bhopal surat noida gurugram
gurgaon chandigarh kochi coimbatore nashik vadodara patna ghaziabad faridabad thane visakhapatnam mysuru mysore london manchester birmingham
leeds glasgow edinburgh bristol dublin paris lyon berlin munich hamburg frankfurt madrid barcelona rome milan turin amsterdam rotterdam brussels
zurich geneva vienna prague warsaw budapest stockholm oslo copenhagen helsinki lisbon athens istanbul moscow dubai sharjah doha riyadh jeddah cairo
lagos abuja nairobi johannesburg karachi lahore islamabad dhaka colombo kathmandu singapore bangkok jakarta manila hanoi tokyo osaka seoul beijing
shanghai shenzhen taipei sydney melbourne brisbane perth auckland toronto vancouver montreal ottawa chicago boston seattle austin dallas houston
denver atlanta miami phoenix portland philadelphia detroit minneapolis remote""".split()) | {
    "new delhi", "new york", "new york city", "san francisco", "los angeles", "san diego", "san jose", "hong kong", "kuala lumpur",
    "abu dhabi", "sao paulo", "mexico city", "buenos aires", "cape town", "tel aviv", "navi mumbai", "washington dc", "las vegas"}


def is_location(text: str) -> bool:
    t = re.sub(r"\s*\((?:remote|hybrid|on-?site)\)", "", text.strip(" ,."), flags=re.I)
    if not t or len(t) > 60 or re.search(r"\d{4,}.*[a-z]|[@:]", t) and not re.search(r"\b\d{5,6}\b", t):
        return False
    low = t.lower()
    if low in COUNTRIES or low in CITIES:
        return True
    parts = [p.strip() for p in t.split(",")]
    if not 2 <= len(parts) <= 4 or any(len(p.split()) > 4 or not p for p in parts):
        return False
    tail = re.sub(r"\s*\d{5,6}(?:-\d{4})?$", "", parts[-1]).strip()
    return tail in REGIONS or tail.lower() in COUNTRIES or parts[0].lower() in CITIES or (
        len(parts) == 2 and all(re.fullmatch(r"[A-Z][\w.'’-]+(?: [A-Z][\w.'’-]+){0,2}", p) for p in parts))
