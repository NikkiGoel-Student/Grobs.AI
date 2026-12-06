"""
Skill taxonomy: canonical names with the spellings people use. Finds skills in job descriptions and
compares them with a resume. It never adds a skill to a resume.

One skill per entry, "Canonical=alias,alias". An alias is matched as a whole word, case-insensitively;
entries in CASE_SENSITIVE must match exactly because the word is also ordinary English.
"""
import re
from functools import lru_cache
from typing import Dict, List, Set

_RAW = {
    "programming": "Python=python3; Java; JavaScript=js,ecmascript,es6; TypeScript; C; C++=cpp; C#=c sharp,csharp; Go=golang; Rust; Ruby; PHP; Swift; Kotlin; Scala; "
                   "R; MATLAB; Perl; Dart; Objective-C; Haskell; Elixir; Clojure; Groovy; Lua; Julia; COBOL; Fortran; Assembly=assembler; VBA; Bash=shell scripting,shell; "
                   "PowerShell; Solidity; Apex; ABAP; SQL; PL/SQL=plsql; T-SQL=tsql",
    "web": "HTML=html5; CSS=css3; Sass=scss; React=react.js,reactjs; Angular=angularjs,angular.js; Vue.js=vue,vuejs; Svelte; Next.js=nextjs; Nuxt=nuxt.js; "
           "Node.js=node,nodejs; Express=express.js,expressjs; NestJS=nest.js; Django; Flask; FastAPI; Spring Boot=springboot; Spring; Hibernate; Ruby on Rails=rails; "
           "Laravel; Symfony; ASP.NET=asp.net core,asp.net mvc; .NET=dotnet,.net core; jQuery; Bootstrap; Tailwind CSS=tailwind,tailwindcss; Redux; GraphQL; "
           "REST APIs=rest api,restful api,restful apis,rest,restful,restful services; gRPC; WebSockets=websocket; Webpack; Vite; Three.js; D3.js=d3; WordPress; Shopify; "
           "Web Accessibility=accessibility,wcag,a11y; Responsive Design; Microservices=micro-services,microservice; WebRTC; HTMX; Remix; Gatsby; Storybook",
    "mobile": "Android; iOS; Flutter; React Native; SwiftUI; Jetpack Compose; Xamarin; Ionic; Firebase",
    "data": "PostgreSQL=postgres,psql; MySQL; SQL Server=mssql,ms sql; Oracle Database=oracle db,oracle; SQLite; MongoDB=mongo; Redis; Cassandra; DynamoDB; Elasticsearch=elastic search; "
            "Neo4j; Snowflake; BigQuery; Redshift; Databricks; Spark=apache spark,pyspark; Hadoop; Hive; Kafka=apache kafka; Airflow=apache airflow; dbt; ETL=elt; Data Warehousing=data warehouse; "
            "Data Modeling=data modelling; Data Engineering; Data Pipelines=data pipeline; Flink; RabbitMQ; Supabase; Fivetran; Looker; Tableau; Power BI=powerbi; Qlik; "
            "Excel=microsoft excel,ms excel,advanced excel; Pivot Tables=pivot table; Google Sheets; Data Analysis=data analytics; Data Visualization=data visualisation; Data Cleaning; Statistics=statistical analysis; "
            "A/B Testing=ab testing,split testing,experimentation; Business Intelligence; Google Analytics=ga4; SAS; SPSS; Stata; Pandas; NumPy; SciPy; Matplotlib; Jupyter",
    "ai": "Machine Learning=ml; Deep Learning; NLP=natural language processing; Computer Vision; TensorFlow; PyTorch; Keras; Scikit-learn=sklearn,scikit learn; XGBoost; LightGBM; OpenCV; "
          "Hugging Face=huggingface; Transformers; LLMs=llm,large language models,large language model; Generative AI=genai,gen ai; RAG=retrieval augmented generation,retrieval-augmented generation; LangChain; "
          "MLOps; MLflow; Reinforcement Learning; Recommendation Systems=recommender systems,recommendation system; Time Series=time series forecasting; Feature Engineering; Prompt Engineering; FAISS; "
          "Vector Databases=vector database",
    "cloud": "AWS=amazon web services; Azure=microsoft azure; GCP=google cloud,google cloud platform; EC2; S3; Lambda=aws lambda; ECS; EKS; Docker=containers; Kubernetes=k8s; Terraform; Ansible; "
             "Puppet; Chef (tool)=chef infra; Helm; Jenkins; GitHub Actions; GitLab CI=gitlab ci/cd; CircleCI; CI/CD=ci cd,continuous integration,continuous delivery,continuous deployment; Linux=unix; "
             "Nginx; Apache; Prometheus; Grafana; Datadog; Splunk; ELK Stack=elk; CloudFormation; Serverless; Infrastructure as Code=iac; DevOps; SRE=site reliability engineering,site reliability; "
             "Git; GitHub; GitLab; Bitbucket; Networking=tcp/ip; OpenTelemetry; Observability; Istio; ArgoCD=argo cd; Windows Server; Active Directory; VMware",
    "engineering": "Object-Oriented Programming=oop,object oriented programming,object-oriented design; Data Structures; Algorithms; System Design; Distributed Systems; Design Patterns; "
                   "Unit Testing=unit tests; Test Automation=automated testing; TDD=test-driven development,test driven development; Selenium; Cypress; Playwright; Jest; JUnit; PyTest; Postman; QA=quality assurance; "
                   "Agile=agile methodologies; Scrum; Kanban; Jira; Confluence; Code Review=code reviews; API Design; Event-Driven Architecture=event driven architecture; Embedded Systems; RTOS; Arduino; Raspberry Pi; IoT=internet of things; "
                   "Multithreading=concurrency; Performance Optimization=performance tuning; Technical Documentation=technical writing; Debugging; Blockchain; Game Development; Unity; Unreal Engine; OpenGL; CUDA",
    "security": "Cybersecurity=cyber security,information security,infosec; Penetration Testing=pentesting,pen testing; SIEM; Incident Response; Vulnerability Management; Threat Modeling; OAuth=oauth2; "
                "SSO=single sign-on; IAM=identity and access management; OWASP; Wireshark; Cryptography; SOC 2=soc2; ISO 27001; GDPR; HIPAA; PCI DSS=pci; Compliance; Risk Management=risk assessment; Firewalls=firewall",
    "design": "Figma; Sketch; Adobe XD; Adobe Photoshop=photoshop; Adobe Illustrator=illustrator; InDesign=adobe indesign; After Effects=adobe after effects; Premiere Pro=adobe premiere; UX Design=ux,user experience; UI Design=ui,user interface; "
              "User Research=ux research; Usability Testing; Wireframing=wireframes; Prototyping=prototypes; Design Systems=design system; Information Architecture; Interaction Design; Typography; Branding=brand identity; "
              "Motion Design=motion graphics; Graphic Design; Video Editing; Canva; Blender; Photography",
    "product": "Product Management; Product Strategy; Roadmapping=product roadmap,roadmap; Stakeholder Management; Requirements Gathering=requirements analysis; User Stories; OKRs=okr; Go-to-Market=gtm,go to market; Market Research; "
               "Competitive Analysis; Product Analytics; Mixpanel; Amplitude; Pricing Strategy; Product Launches=product launch; Customer Discovery; Business Analysis; Process Improvement; "
               "Project Management; Program Management; MS Project=microsoft project; PMP; PRINCE2; Budgeting=budget management; Change Management; Vendor Management; Resource Planning",
    "marketing": "SEO=search engine optimization; SEM=search engine marketing; PPC=pay per click,paid search; Google Ads=adwords; Facebook Ads=meta ads; Social Media Marketing=social media; Content Marketing; Content Strategy; Copywriting; "
                 "Email Marketing; Marketing Automation; HubSpot; Mailchimp; Marketo; Growth Marketing=growth hacking; Influencer Marketing; Affiliate Marketing; Public Relations; Brand Management; Digital Marketing; "
                 "Lead Generation; Conversion Optimization=cro,conversion rate optimization; Event Management=event planning; Product Marketing; Demand Generation",
    "sales": "Salesforce; CRM=customer relationship management; B2B Sales=b2b; B2C Sales; Negotiation; Account Management; Business Development; Cold Calling; Prospecting; Sales Strategy; Forecasting=sales forecasting; "
             "Customer Success; Customer Service=customer support; Upselling; Pipeline Management; Zendesk; Intercom; Retail; Merchandising; Point of Sale=pos systems; Cash Handling",
    "finance": "Financial Analysis; Financial Modeling=financial modelling; Financial Reporting; Accounting; Bookkeeping; Auditing=audit; Taxation=tax; GAAP; IFRS; QuickBooks; Tally; SAP; NetSuite; Xero; Accounts Payable; Accounts Receivable; "
               "Payroll; Valuation; Investment Analysis; Portfolio Management; Underwriting; Equity Research; Derivatives; Treasury; Cost Accounting; Reconciliation; Bloomberg Terminal=bloomberg; FP&A; Internal Controls; Due Diligence",
    "hr": "Recruitment=recruiting,talent acquisition; Onboarding; Employee Relations; Performance Management; Compensation and Benefits=compensation & benefits; Workday; HRIS; Training and Development=training & development,learning and development; "
          "Labor Law=employment law; Employee Engagement; Succession Planning; Interviewing; Sourcing",
    "operations": "Supply Chain Management=supply chain; Logistics; Procurement=purchasing; Inventory Management=inventory control; Demand Planning; Lean=lean manufacturing; Six Sigma; Kaizen; Operations Management; Warehouse Management; "
                  "Quality Control; ERP; Production Planning; Forklift Operation; Safety Compliance=osha; Manufacturing; CNC; Preventive Maintenance; Import/Export",
    "mechanical": "AutoCAD; SolidWorks; CATIA; ANSYS; Revit; Creo; Simulink; PLC Programming=plc; SCADA; HVAC; GD&T; Finite Element Analysis=fea; CFD; Thermodynamics; 3D Printing=additive manufacturing; Circuit Design; PCB Design; "
                  "VHDL; Verilog; FPGA; Power Systems; Robotics; Structural Analysis; Surveying; BIM; Construction Management; Welding",
    "health": "Patient Care; Triage; CPR; Electronic Health Records=ehr,emr,electronic medical records; Phlebotomy; Medication Administration; Clinical Research; Medical Coding=icd-10; Medical Terminology; Pharmacology; Vital Signs; "
              "Case Management; Care Planning; Infection Control; Nursing; Laboratory Skills=lab techniques; GCP (clinical)=good clinical practice; Radiology; Physical Therapy; Mental Health",
    "education": "Curriculum Design=curriculum development; Lesson Planning; Classroom Management; E-Learning=elearning,online learning; Instructional Design; Assessment; Tutoring; Special Education; Google Classroom; Moodle",
    "legal": "Legal Research; Contract Drafting=contract management,contract negotiation; Litigation; Corporate Law; Intellectual Property; Legal Writing; Regulatory Affairs",
    "office": "Microsoft Office=ms office,office 365,microsoft 365; PowerPoint; Microsoft Word=ms word; Google Workspace=g suite; Outlook; SharePoint; Notion; Slack; Asana; Trello; Monday.com; Data Entry; Scheduling; "
              "Microsoft Teams; Visio; Airtable; Zapier",
    "soft": "Communication=communication skills; Leadership; Teamwork=team player; Problem Solving=problem-solving; Critical Thinking; Time Management; Mentoring=mentorship; Coaching; Public Speaking=presentation skills; "
            "Collaboration=cross-functional collaboration; Decision Making; Attention to Detail=detail-oriented; Adaptability; Conflict Resolution; Creativity; Analytical Thinking=analytical skills; Team Management=people management; Strategic Planning; Writing",
}
CASE_SENSITIVE = {"C", "R", "Go", "REST", "rest", "Rust", "Swift", "Dart", "Scala", "Sketch", "Spring", "Chef", "Excel", "Express", "Lean", "Flask", "Node", "Looker", "Slack",
                  "Spark", "Helm", "Unity", "Remix", "Lambda", "Hive", "Word", "Outlook", "Notion", "Apex", "Assessment", "S3", "ML", "ETL", "RAG", "SEM", "UI", "UX", "GAAP", "Puppet", "Bootstrap", "Tax", "Retail",
                  "Apache", "Networking", "Assembly", "Amplitude", "Intercom", "Writing", "Transformers", "Elastic", "POS", "PCI", "Containers", "Audit", "Sourcing", "Scheduling", "Interviewing", "Oracle", "Illustrator", "Shell", "Vue", "Rails", "Accessibility"}
# skills too short or ambiguous for a case-insensitive search use a stricter pattern
_STRICT = {"C": r"(?<![\w+#&.])C(?![\w+#&'’-])(?!\s*-?level)", "R": r"(?<![\w&.])R(?![\w&'’-])(?!\s*&)", "Go": r"(?<![\w.-])Go(?![\w-])(?=\s*(?:[,/;)]|and\b|or\b|developer|engineer|programming|language|\.|$))(?!\s+to)"}


@lru_cache(maxsize=1)
def _table():
    category: Dict[str, str] = {}
    lookup: Dict[str, str] = {}
    for cat, raw in _RAW.items():
        for entry in raw.split(";"):
            name, _, aliases = entry.strip().partition("=")
            category[name] = cat
            for alias in [name, *filter(None, (a.strip() for a in aliases.split(",")))]:
                lookup.setdefault(alias.lower(), name)
    exact = {a.lower() for a in CASE_SENSITIVE}
    insensitive = sorted((a for a in lookup if a not in exact), key=len, reverse=True)
    sensitive = sorted((a for a in CASE_SENSITIVE if a.lower() in lookup and a not in _STRICT and a != "rest"), key=len, reverse=True)
    edge = r"(?<![\w+#.&-]){}(?![\w+#&])(?!-\w)"
    rx_i = re.compile(edge.format("(" + "|".join(map(re.escape, insensitive)) + ")"), re.I)
    rx_s = re.compile(edge.format("(" + "|".join(map(re.escape, sensitive)) + ")"))
    strict = {k: re.compile(v, re.M) for k, v in _STRICT.items()}
    return category, lookup, rx_i, rx_s, strict


def canonical(name: str) -> str:
    """Canonical spelling of a single skill; unknown skills come back unchanged."""
    key = re.sub(r"\s+", " ", name).strip()
    lookup = _table()[1]
    if key.lower() in lookup:
        return lookup[key.lower()]
    # "Supabase (Database, Authentication, Storage)" is Supabase (Q7.7)
    m = re.match(r"^(.+?)\s*\([^()]*\)$", key)
    return lookup.get(m.group(1).lower(), key) if m else key


def category(name: str) -> str:
    return _table()[0].get(name, "")


def find_skills(text: str) -> List[str]:
    """Canonical skills mentioned in free text, most frequent first."""
    _, lookup, rx_i, rx_s, strict = _table()
    counts: Dict[str, int] = {}
    for rx in (rx_i, rx_s):
        for m in rx.finditer(text or ""):
            name = lookup[m.group(1).lower()]
            counts[name] = counts.get(name, 0) + 1
    for name, rx in strict.items():
        n = len(rx.findall(text or ""))
        if n:
            counts[name] = counts.get(name, 0) + n
    return sorted(counts, key=lambda k: (-counts[k], k))


def resume_skills(doc) -> Set[str]:
    """Canonical skills a resume shows anywhere: the skills list and the text of its entries."""
    listed = {canonical(s.name) for s in doc.skills}
    return listed | set(find_skills(doc.text()))
