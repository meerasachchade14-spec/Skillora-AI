import re
import spacy

from apps.core.ai.skill_extractor import extract_skills

nlp = spacy.load("en_core_web_sm")

# Lines that are document titles or section headers — never candidate names
_NON_NAME_HEADERS = {
    "resume", "curriculum vitae", "cv", "biodata", "bio-data", "profile",
    "contact", "contact information", "personal details", "personal information",
    "summary", "professional summary", "career summary", "objective",
    "career objective", "about me", "experience", "work experience",
    "professional experience", "employment", "employment history",
    "internship", "internships", "education", "academic background",
    "educational qualification", "educational qualifications", "qualifications",
    "skills", "technical skills", "core competencies", "key skills",
    "projects", "academic projects", "personal projects", "key projects",
    "certifications", "certificates", "achievements", "awards", "languages",
    "volunteer", "publications", "interests", "hobbies", "references",
}

_ROLE_OR_SKILL_WORDS = {
    "engineer", "developer", "programmer", "scientist", "analyst", "intern",
    "architect", "manager", "lead", "designer", "consultant", "specialist",
    "student", "fresher", "graduate", "full", "stack", "frontend", "backend",
    "software", "web", "mobile", "data", "machine", "learning", "ai", "ml",
    "devops", "cloud", "python", "java", "react", "django", "javascript",
    "typescript", "sql", "mongodb", "docker", "kubernetes", "aws", "html", "css",
    "bachelor", "master", "university", "college", "institute", "technology",
    "school", "india", "usa", "uk", "street", "road", "sector", "avenue",
}

_SECTION_PATTERNS = {
    "summary": [
        "professional summary", "career summary", "executive summary",
        "summary", "career objective", "objective", "about me", "profile",
    ],
    "experience": [
        "professional experience", "work experience", "employment history",
        "work history", "career history", "experience", "internships",
        "internship", "employment",
    ],
    "education": [
        "educational qualifications", "educational qualification",
        "academic background", "academic qualifications", "education",
        "academics", "qualifications",
    ],
    "skills": [
        "technical skills & tools", "skills & technologies",
        "technical skills", "core competencies", "key skills",
        "skills & abilities", "technologies", "tech stack", "skills",
    ],
    "projects": [
        "academic & personal projects", "personal projects",
        "academic projects", "notable projects", "key projects",
        "projects", "portfolio",
    ],
    "certifications": [
        "licenses & certifications", "certifications & courses",
        "certifications", "certificates",
    ],
    "achievements": [
        "honors & awards", "achievements & awards", "achievements", "awards",
    ],
    "languages": [
        "languages known", "languages",
    ],
    "volunteer": [
        "volunteer experience", "volunteering", "volunteer",
    ],
}

_DATE_RANGE_RE = re.compile(
    r'((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\d{4})'
    r'\s*(?:-|–|—|to)\s*'
    r'((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*\d{4}|\d{1,2}/\d{4}|\d{4}|present|current|till\s*date|now)',
    re.IGNORECASE,
)

_DEGREE_RE = re.compile(
    r'\b(b\.?\s*tech|m\.?\s*tech|b\.?\s*e\.?|m\.?\s*e\.?|b\.?\s*s\.?|m\.?\s*s\.?|'
    r'b\.?\s*sc\.?|m\.?\s*sc\.?|bca|mca|bba|mba|ph\.?\s*d\.?|'
    r'bachelor(?:\s+of\s+[a-z\s&]+)?|master(?:\s+of\s+[a-z\s&]+)?|'
    r'associate\s+degree|diploma|higher\s+secondary|secondary\s+school|12th|10th)\b',
    re.IGNORECASE,
)

_INSTITUTION_RE = re.compile(
    r'\b(university|institute|college|school|academy|polytechnic|iit|nit|iiit|bits|board)\b',
    re.IGNORECASE,
)


def _detect_section_header(line: str):
    """Return canonical section name if line is a resume section header, else None."""
    cleaned = re.sub(r'^[\W_]+|[\W_]+$', '', line.strip())
    if not cleaned or len(cleaned) > 48:
        return None
    lower = re.sub(r'\s+', ' ', cleaned.lower())
    for section, aliases in _SECTION_PATTERNS.items():
        if lower in aliases:
            return section
    return None


def _clean_candidate_name(raw_name: str) -> str:
    """Normalize whitespace and ALL-CAPS formatting on an extracted name."""
    name = re.sub(r'\s+', ' ', raw_name).strip(" \t\r\n|•-,:")
    if name.isupper() or name.islower():
        name = name.title()
    return name


def _strip_trailing_role_words(phrase: str) -> str:
    """Strip trailing job-title/skill words when glued to a name on the same line."""
    words = phrase.split()
    while len(words) > 1 and words[-1].strip(".,").lower() in _ROLE_OR_SKILL_WORDS:
        words.pop()
    return " ".join(words)


def _is_plausible_name_phrase(phrase: str) -> bool:
    """Check whether a short phrase looks like a human candidate name."""
    if not phrase or len(phrase) < 2 or len(phrase) > 50:
        return False
    lower = phrase.lower().strip()
    if lower in _NON_NAME_HEADERS:
        return False
    if any(ch.isdigit() for ch in phrase):
        return False
    if "@" in phrase or "http" in lower or "www." in lower:
        return False

    words = [w.strip(".,") for w in phrase.split() if w.strip(".,")]
    if not (1 <= len(words) <= 4):
        return False
    if len(words) == 1 and len(words[0]) < 3:
        return False

    # Reject if any word is clearly a technical skill, role title, or header
    for w in words:
        if w.lower() in _ROLE_OR_SKILL_WORDS or w.lower() in _NON_NAME_HEADERS:
            return False
        if not re.match(r"^[A-Za-z][A-Za-z'.-]*$", w):
            return False
    return True


def _extract_candidate_name(text: str) -> str:
    """
    Detect the candidate's actual name from the top of the resume using
    explicit labels, spaCy NER (on original and title-cased lines), and
    clean header-line heuristics for international names.
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""

    # 1. Explicit "Name: ..." label in the top 10 lines
    for line in lines[:10]:
        m = re.match(r'^(?:full\s*)?name\s*[:\-]\s*(.+)$', line, re.IGNORECASE)
        if m:
            candidate = _clean_candidate_name(m.group(1))
            if _is_plausible_name_phrase(candidate):
                return candidate

    # 2. Inspect top header lines (stop once a major body section starts)
    header_candidates = []
    for line in lines[:10]:
        if _detect_section_header(line):
            break
        # Split composite header lines like "Alex Rivera | Software Engineer | alex@..."
        parts = [p.strip() for p in re.split(r'[|•·]', line) if p.strip()]
        for part in parts[:2]:
            # Strip trailing email/phone if glued on same line
            part_clean = re.split(r'\S+@\S+|\+?\d[\d\s().-]{7,}', part)[0].strip(" -–—,:|•")
            if part_clean:
                header_candidates.append(part_clean)

    # 2a. spaCy NER on top header text (both original and title-cased for ALL-CAPS headers)
    top_snippet = "\n".join(header_candidates[:6])
    for variant in (top_snippet, top_snippet.title()):
        if not variant.strip():
            continue
        intro_doc = nlp(variant[:400])
        for ent in intro_doc.ents:
            if ent.label_ == "PERSON":
                cleaned = _strip_trailing_role_words(_clean_candidate_name(ent.text))
                if _is_plausible_name_phrase(cleaned):
                    return cleaned

    # 2b. Heuristic fallback for names missed by en_core_web_sm (e.g., Indian/non-Western names)
    for cand in header_candidates[:5]:
        stripped_cand = _strip_trailing_role_words(_clean_candidate_name(cand))
        if _is_plausible_name_phrase(stripped_cand) and len(stripped_cand.split()) >= 2:
            return stripped_cand

    return ""


def _extract_phone(text: str) -> str:
    """Extract phone number preserving country codes like +91 or +1."""
    phone_pattern = r'(?:\+\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\d{5}[-.\s]?\d{5}|\d{10,12})'
    for match in re.finditer(phone_pattern, text):
        raw = match.group(0).strip()
        digits = re.sub(r'\D', '', raw)
        if 10 <= len(digits) <= 15:
            return raw
    return ""


def _extract_location(text: str) -> str:
    """Extract candidate city/state/country from header lines."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header_lines = []
    for line in lines[:8]:
        if _detect_section_header(line):
            break
        header_lines.append(line)

    header_text = "\n".join(header_lines)
    # Check pipe-separated segments in header that look like location (not email/phone/url)
    for line in header_lines:
        if "|" in line or "•" in line:
            for seg in re.split(r'[|•·]', line):
                seg = seg.strip()
                if not seg or "@" in seg or "http" in seg.lower():
                    continue
                if re.search(r'\+?\d[\d\s().-]{7,}', seg):
                    continue
                seg_doc = nlp(seg)
                gpes = [ent.text.strip() for ent in seg_doc.ents if ent.label_ in ("GPE", "LOC")]
                if gpes:
                    return seg if len(seg) <= 60 else gpes[0]

    header_doc = nlp(header_text[:500])
    for ent in header_doc.ents:
        if ent.label_ in ("GPE", "LOC"):
            val = ent.text.strip()
            if val.lower() not in _ROLE_OR_SKILL_WORDS and len(val) > 2:
                return val
    return ""


def _parse_experience_lines(lines: list) -> list:
    """Parse experience lines into structured entries without TF-IDF gibberish."""
    entries = []
    current = None

    def _flush():
        nonlocal current
        if current and (current["role"] or current["company"] or current["description"]):
            current["description"] = "\n".join(current.pop("_desc_lines")).strip()
            if not current["role"] and current["description"]:
                current["role"] = current["description"].split(".")[0][:80].strip()
            entries.append(current)
        current = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        is_bullet = bool(re.match(r'^[•\-–*▪▸>]\s+', line))
        clean_line = re.sub(r'^[•\-–*▪▸>]\s*', '', line).strip()

        date_match = _DATE_RANGE_RE.search(clean_line)
        has_at_sep = bool(re.search(r'\s+at\s+', clean_line, re.IGNORECASE))
        has_pipe_sep = bool(" | " in clean_line or " — " in clean_line or " - " in clean_line)

        is_header_candidate = (not is_bullet) and (
            date_match is not None
            or has_at_sep
            or (has_pipe_sep and len(clean_line) < 110)
            or current is None
        )

        if is_header_candidate and len(clean_line) < 160:
            # Handle inline sentence like "Senior Backend Engineer at CloudTech Inc. Engineered..."
            header_part = clean_line
            extra_desc = ""
            if ". " in clean_line and has_at_sep:
                for dot_m in re.finditer(r'\.\s+(?=[A-Za-z])', clean_line):
                    prefix = clean_line[:dot_m.start()]
                    if re.search(r'\b(?:Inc|Ltd|Corp|Co|Pvt|Dr|Mr|Ms)$', prefix, re.IGNORECASE):
                        continue
                    candidate_header = clean_line[:dot_m.start() + 1].strip()
                    if re.search(r'\s+at\s+', candidate_header, re.IGNORECASE):
                        header_part = candidate_header
                        extra_desc = clean_line[dot_m.end():].strip()
                        break

            start_date = date_match.group(1).strip() if date_match else ""
            end_date = date_match.group(2).strip() if date_match else ""
            header_no_date = _DATE_RANGE_RE.sub("", header_part).strip(" |•-–—(),")

            role = ""
            company = ""
            if re.search(r'\s+at\s+', header_no_date, re.IGNORECASE):
                parts = re.split(r'\s+at\s+', header_no_date, maxsplit=1, flags=re.IGNORECASE)
                role = parts[0].strip(" ,|-–")
                company = parts[1].strip(" ,|-–")
            elif " | " in header_no_date:
                parts = [p.strip() for p in header_no_date.split("|") if p.strip()]
                role = parts[0] if parts else ""
                company = parts[1] if len(parts) > 1 else ""
            elif re.search(r'\s+[–—-]\s+', header_no_date):
                parts = re.split(r'\s+[–—-]\s+', header_no_date, maxsplit=1)
                role = parts[0].strip()
                company = parts[1].strip() if len(parts) > 1 else ""
            else:
                role = header_no_date
                doc_h = nlp(header_no_date)
                orgs = [e.text.strip() for e in doc_h.ents if e.label_ == "ORG"]
                if orgs:
                    company = orgs[0]

            # If previous entry had a role/company with no description yet and this line is ONLY company/date
            if current and not current["company"] and company and not role:
                current["company"] = company
                if start_date:
                    current["startDate"] = start_date
                if end_date:
                    current["endDate"] = end_date
                continue

            _flush()
            current = {
                "company": company,
                "role": role,
                "position": role,
                "location": "",
                "startDate": start_date,
                "endDate": end_date,
                "duration": f"{start_date} - {end_date}".strip(" -") if (start_date or end_date) else "",
                "_desc_lines": [extra_desc] if extra_desc else [],
            }
        else:
            if current is None:
                current = {
                    "company": "",
                    "role": "",
                    "position": "",
                    "location": "",
                    "startDate": "",
                    "endDate": "",
                    "duration": "",
                    "_desc_lines": [],
                }
            current["_desc_lines"].append(clean_line)

    _flush()
    return entries


def _parse_education_lines(lines: list) -> list:
    """Parse education section lines into structured degree/college entries."""
    entries = []
    for raw_line in lines:
        line = re.sub(r'^[•\-–*▪▸>]\s*', '', raw_line.strip()).strip()
        if not line:
            continue

        # Check if this line starts a new education record or adds details to the previous one
        has_degree = bool(_DEGREE_RE.search(line))
        has_inst = bool(_INSTITUTION_RE.search(line))

        cgpa_match = re.search(r'(?:cgpa|gpa|grade|percentage|score)\s*[:\-]?\s*(\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*%?)', line, re.IGNORECASE)
        if not cgpa_match:
            cgpa_match = re.search(r'\b(\d\.\d{1,2}\s*(?:cgpa|gpa)|[6-9]\d(?:\.\d+)?%|100%)\b', line, re.IGNORECASE)
        cgpa_val = cgpa_match.group(1).strip() if cgpa_match else ""

        year_range = _DATE_RANGE_RE.search(line)
        single_years = re.findall(r'\b(19\d{2}|20\d{2})\b', line)
        start_year = year_range.group(1) if year_range else (single_years[0] if len(single_years) >= 2 else "")
        end_year = year_range.group(2) if year_range else (single_years[-1] if single_years else "")

        if not has_degree and not has_inst and entries:
            # Attach CGPA/year/extra info to previous entry
            if cgpa_val and not entries[-1]["cgpa"]:
                entries[-1]["cgpa"] = cgpa_val
            if end_year and not entries[-1]["year"]:
                entries[-1]["year"] = end_year
            if start_year and not entries[-1]["startYear"]:
                entries[-1]["startYear"] = start_year
            entries[-1]["description"] = (entries[-1]["description"] + " " + line).strip()
            continue

        degree = ""
        college = ""
        field_of_study = ""

        # Clean line of trailing year/cgpa for splitting degree vs college
        core = line
        if year_range:
            core = core.replace(year_range.group(0), "")
        if cgpa_match:
            core = core.replace(cgpa_match.group(0), "")
        core = re.sub(r'\b(19\d{2}|20\d{2})\b', '', core).strip(" |•-–—,.;()")

        if re.search(r'\s+(?:from|at)\s+', core, re.IGNORECASE):
            parts = re.split(r'\s+(?:from|at)\s+', core, maxsplit=1, flags=re.IGNORECASE)
            degree = parts[0].strip(" ,|-–")
            college = parts[1].strip(" ,|-–")
        elif " | " in core:
            parts = [p.strip() for p in core.split("|") if p.strip()]
            for p in parts:
                if _DEGREE_RE.search(p) and not degree:
                    degree = p
                elif _INSTITUTION_RE.search(p) and not college:
                    college = p
                elif not degree:
                    degree = p
                elif not college:
                    college = p
        elif re.search(r'\s+[–—-]\s+', core):
            parts = re.split(r'\s+[–—-]\s+', core, maxsplit=1)
            if _INSTITUTION_RE.search(parts[0]) and len(parts) > 1 and _DEGREE_RE.search(parts[1]):
                college, degree = parts[0].strip(), parts[1].strip()
            else:
                degree = parts[0].strip()
                college = parts[1].strip() if len(parts) > 1 else ""
        else:
            deg_m = _DEGREE_RE.search(core)
            if deg_m:
                degree = core
            elif has_inst:
                college = core
            else:
                degree = core

        field_m = re.search(r'\bin\s+([A-Za-z &/]+?)(?:,|$)', degree, re.IGNORECASE)
        if field_m:
            field_of_study = field_m.group(1).strip()

        entries.append({
            "type": "College / University",
            "college": college,
            "degree": degree,
            "fieldOfStudy": field_of_study,
            "startYear": start_year,
            "year": end_year,
            "cgpa": cgpa_val,
            "description": line,
        })

    return entries


def _parse_project_lines(lines: list) -> list:
    """Parse project lines into structured project entries."""
    entries = []
    current = None

    def _flush():
        nonlocal current
        if current and (current["title"] or current["_desc_lines"]):
            desc = "\n".join(current.pop("_desc_lines")).strip()
            current["description"] = desc
            if not current["technologies"]:
                tech_list = extract_skills(f"{current['title']} {desc}").get("skills", [])
                if tech_list:
                    current["technologies"] = ", ".join(tech_list[:6])
            entries.append(current)
        current = None

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        is_bullet = bool(re.match(r'^[•\-–*▪▸>]\s+', line))
        clean_line = re.sub(r'^[•\-–*▪▸>]\s*', '', line).strip()

        # Check explicit Technologies: / Tech Stack: line
        tech_line_m = re.match(r'^(?:technologies|tech\s*stack|tools|stack)\s*[:\-]\s*(.+)$', clean_line, re.IGNORECASE)
        if tech_line_m and current is not None:
            current["technologies"] = tech_line_m.group(1).strip()
            continue

        has_project_sep = bool(
            " | " in clean_line
            or re.search(r'\s+[–—-]\s+', clean_line)
            or (": " in clean_line and len(clean_line.split(": ", 1)[0]) <= 55)
            or re.search(r'\([^)]+\)\s*$', clean_line)
        )
        # Treat a plain sentence (ending in '.') immediately under a project title with no description yet as description
        is_plain_sentence = bool(
            current is not None
            and not current["_desc_lines"]
            and not has_project_sep
            and (clean_line.endswith(".") or len(clean_line.split()) > 6)
        )

        if ((not is_bullet and not is_plain_sentence and len(clean_line) < 130) or current is None):
            title = clean_line
            tech = ""
            desc_inline = ""

            # Pattern: "Project Name | Tech1, Tech2" or "Project Name - Description"
            if " | " in clean_line:
                parts = [p.strip() for p in clean_line.split("|", 1)]
                title = parts[0]
                tech = parts[1] if len(parts) > 1 else ""
            elif re.search(r'\s+[–—-]\s+', clean_line):
                parts = re.split(r'\s+[–—-]\s+', clean_line, maxsplit=1)
                title = parts[0].strip()
                if len(parts) > 1:
                    desc_inline = parts[1].strip()
            elif ": " in clean_line:
                parts = clean_line.split(": ", 1)
                if len(parts[0]) <= 55:
                    title = parts[0].strip()
                    desc_inline = parts[1].strip()

            # Pattern: "Project Name (React, Python)"
            paren_m = re.search(r'\(([^)]+)\)\s*$', title)
            if paren_m and not tech:
                tech = paren_m.group(1).strip()
                title = title[:paren_m.start()].strip()

            _flush()
            current = {
                "title": title,
                "description": "",
                "live": "",
                "github": "",
                "technologies": tech,
                "projectType": "",
                "role": "",
                "_desc_lines": [desc_inline] if desc_inline else [],
            }
        else:
            current["_desc_lines"].append(clean_line)

    _flush()
    return entries


def extract_resume_information(text):
    """
    Extracts structured data from raw resume text mapping to the resumeData structure.
    """
    data = {
        "personal": {
            "fullName": "",
            "email": "",
            "phone": "",
            "address": "",
            "title": "",
            "summary": "",
            "linkedin": "",
            "github": "",
            "portfolio": "",
        },
        "education": [],
        "experience": [],
        "projects": [],
        "skills": [],
        "certifications": [],
        "languages": [],
        "achievements": [],
        "volunteer": [],
        "customSections": [],
    }

    if not text or not text.strip():
        return data

    # 1. Extract Email, Phone, Links
    email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    emails = re.findall(email_pattern, text)
    if emails:
        data["personal"]["email"] = emails[0]

    phone = _extract_phone(text)
    if phone:
        data["personal"]["phone"] = phone

    linkedin_m = re.search(r'(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?', text, re.IGNORECASE)
    if linkedin_m:
        data["personal"]["linkedin"] = linkedin_m.group(0)

    github_m = re.search(r'(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.-]+/?', text, re.IGNORECASE)
    if github_m:
        data["personal"]["github"] = github_m.group(0)

    # 2. Extract Candidate Name & Location
    data["personal"]["fullName"] = _extract_candidate_name(text)
    data["personal"]["address"] = _extract_location(text)

    # 3. Split text into logical sections
    lines = text.splitlines()
    current_section = None
    section_content = {k: [] for k in _SECTION_PATTERNS}

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        detected = _detect_section_header(stripped)
        if detected:
            current_section = detected
            continue

        # Handle inline section prefix like "Skills: Python, React, SQL"
        inline_m = re.match(
            r'^(professional\s+summary|summary|objective|skills|technical\s+skills|education|experience|projects|certifications|languages)\s*[:\-]\s*(.+)$',
            stripped,
            re.IGNORECASE,
        )
        if inline_m:
            sec_key = _detect_section_header(inline_m.group(1))
            if sec_key:
                current_section = sec_key
                section_content[sec_key].append(inline_m.group(2).strip())
                continue

        if current_section:
            section_content[current_section].append(stripped)

    # 4. Populate Personal Summary if written in resume
    if section_content["summary"]:
        data["personal"]["summary"] = " ".join(section_content["summary"]).strip()

    # 5. Populate Experience, Education, Projects, Skills, Certifications
    if section_content["experience"]:
        data["experience"] = _parse_experience_lines(section_content["experience"])

    if section_content["education"]:
        data["education"] = _parse_education_lines(section_content["education"])

    if section_content["projects"]:
        data["projects"] = _parse_project_lines(section_content["projects"])

    if section_content["skills"]:
        skills_text = "\n".join(section_content["skills"])
        # Remove category labels like "Languages:", "Frameworks & Tools:"
        cleaned_lines = [
            re.sub(r'^[A-Za-z &/]{2,30}:\s*', '', ln.strip())
            for ln in skills_text.splitlines()
            if ln.strip()
        ]
        raw_skills = re.split(r'[,•|;\n/]+', "\n".join(cleaned_lines))
        seen_skills = set()
        for s in raw_skills:
            clean_s = s.strip(" .:-•")
            if clean_s and 1 <= len(clean_s) <= 40 and clean_s.lower() not in seen_skills:
                seen_skills.add(clean_s.lower())
                data["skills"].append(clean_s)

    if section_content["certifications"]:
        for cert_line in section_content["certifications"]:
            clean_cert = re.sub(r'^[•\-–*▪▸>]\s*', '', cert_line).strip()
            if clean_cert:
                data["certifications"].append({"name": clean_cert, "organization": "", "issueDate": ""})

    if section_content["achievements"]:
        for ach_line in section_content["achievements"]:
            clean_ach = re.sub(r'^[•\-–*▪▸>]\s*', '', ach_line).strip()
            if clean_ach:
                data["achievements"].append({"title": clean_ach, "organization": "", "description": ""})

    if section_content["languages"]:
        lang_text = ", ".join(section_content["languages"])
        for lang in re.split(r'[,•|;]+', lang_text):
            clean_l = lang.strip()
            if clean_l and len(clean_l) < 30:
                data["languages"].append({"language": clean_l, "proficiency": ""})

    return data
