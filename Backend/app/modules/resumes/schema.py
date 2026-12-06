"""
Canonical resume schema (D-003), modelled on JSON Resume.

Parser output, database, API, preview, editor and PDF all use this one shape. Dates are "YYYY",
"YYYY-MM" or "" ; a job that is still held has end == "".
"""
from typing import Dict, List, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION = 2          # 2: Project.description/status, Education.location, Work.url (D-019)
Short = Field(default="", max_length=300)
DATE = r"^(\d{4}(-(0[1-9]|1[0-2]))?)?$"


class Base(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")


class Link(Base):
    label: str = Short
    url: str = Field(default="", max_length=500)

    @field_validator("url")
    @classmethod
    def safe_scheme(cls, v: str) -> str:
        """Links are rendered in the preview and the PDF: only web addresses are allowed."""
        if ":" in v.split("/")[0] and not v.lower().startswith(("http://", "https://")):
            raise ValueError("Links must be web addresses (http or https)")
        return v


class Basics(Base):
    name: str = Short
    headline: str = Short
    email: str = Short
    phone: str = Field(default="", max_length=60)
    location: str = Short
    summary: str = Field(default="", max_length=5000)
    links: List[Link] = Field(default_factory=list, max_length=20)


class Dated(Base):
    start: str = Field(default="", pattern=DATE)
    end: str = Field(default="", pattern=DATE)


class Work(Dated):
    position: str = Short
    company: str = Short
    location: str = Short
    current: bool = False
    url: str = Field(default="", max_length=500)
    bullets: List[str] = Field(default_factory=list, max_length=60)


class Education(Dated):
    institution: str = Short
    degree: str = Short
    field: str = Short
    location: str = Short
    score: str = Field(default="", max_length=100)
    bullets: List[str] = Field(default_factory=list, max_length=30)


class Project(Dated):
    name: str = Short
    description: str = Short                # sub-title line: "Front-End Web Application"
    status: str = Field(default="", max_length=40)     # "In Progress", "Completed"
    technologies: str = Field(default="", max_length=500)
    url: str = Field(default="", max_length=500)
    bullets: List[str] = Field(default_factory=list, max_length=60)

    _url = field_validator("url")(Link.safe_scheme.__func__)


class Skill(Base):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="", max_length=80)


class Certificate(Base):
    name: str = Short
    issuer: str = Short
    date: str = Field(default="", pattern=DATE)


class Award(Base):
    title: str = Short
    date: str = Field(default="", pattern=DATE)


class Language(Base):
    name: str = Field(default="", max_length=80)
    level: str = Field(default="", max_length=80)


class Extra(Base):
    """A section we do not model (Interests, References, …): kept so nothing the user wrote is lost."""
    title: str = Short
    lines: List[str] = Field(default_factory=list, max_length=200)


class ResumeDocument(Base):
    schema_version: int = SCHEMA_VERSION
    source: Literal["rule_based", "ai", "user"] = "user"
    basics: Basics = Field(default_factory=Basics)
    work: List[Work] = Field(default_factory=list, max_length=60)
    education: List[Education] = Field(default_factory=list, max_length=30)
    projects: List[Project] = Field(default_factory=list, max_length=60)
    skills: List[Skill] = Field(default_factory=list, max_length=300)
    certificates: List[Certificate] = Field(default_factory=list, max_length=100)
    awards: List[Award] = Field(default_factory=list, max_length=100)
    languages: List[Language] = Field(default_factory=list, max_length=40)
    extra: List[Extra] = Field(default_factory=list, max_length=30)
    # field path ("basics.name", "work.0.company") -> 0..1; missing means the user wrote or confirmed it
    confidence: Dict[str, float] = Field(default_factory=dict)

    @field_validator("schema_version")
    @classmethod
    def upgrade(cls, v: int) -> int:
        """Older documents load as the current version: every version so far only added optional fields."""
        return SCHEMA_VERSION

    def text(self) -> str:
        """Plain text of the whole resume (embeddings, keyword search, word counts)."""
        b = self.basics
        out = [b.name, b.headline, b.location, b.summary]
        for w in self.work:
            out += [f"{w.position} {w.company} {w.location}", *w.bullets]
        for e in self.education:
            out += [f"{e.degree} {e.field} {e.institution} {e.location} {e.score}", *e.bullets]
        for p in self.projects:
            out += [f"{p.name} {p.description} {p.technologies}", *p.bullets]
        out.append(", ".join(s.name for s in self.skills))
        out += [f"{c.name} {c.issuer}" for c in self.certificates] + [a.title for a in self.awards]
        out += [l.name for l in self.languages]
        for x in self.extra:
            out += [x.title, *x.lines]
        return "\n".join(s.strip() for s in out if s and s.strip())

    def is_empty(self) -> bool:
        return not (self.work or self.education or self.projects or self.skills or self.basics.summary)
