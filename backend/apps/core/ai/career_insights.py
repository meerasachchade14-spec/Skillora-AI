# ---------------------------------------------------------
# Career Insights Engine
# ---------------------------------------------------------


def get_readiness_level(match_score):
    """
    Convert numerical match score into
    a human-readable job readiness level.
    """

    if match_score >= 85:
        return "Highly Ready"

    if match_score >= 70:
        return "Job Ready"

    if match_score >= 50:
        return "Developing"

    return "Needs Improvement"


def generate_strengths(
    matched_skills,
    skill_match_percentage,
):
    """
    Generate candidate strengths based on
    matched skills and skill alignment.
    """

    strengths = []

    if skill_match_percentage >= 70:
        strengths.append(
            "Strong alignment with the required technical skills."
        )

    elif skill_match_percentage >= 50:
        strengths.append(
            "Good foundation in several required technical skills."
        )

    else:
        strengths.append(
            "Has some relevant technical skills for the role."
        )

    if matched_skills:
        top_skills = matched_skills[:5]

        strengths.append(
            "Relevant skills include: "
            + ", ".join(top_skills)
            + "."
        )

    return strengths


def generate_improvement_areas(
    missing_skills,
):
    """
    Generate improvement areas from
    missing skill analysis.
    """

    improvements = []

    for skill_data in missing_skills:

        skill = skill_data.get(
            "skill",
            "",
        )

        priority = skill_data.get(
            "priority",
            "medium",
        )

        if skill:

            improvements.append(
                {
                    "skill": skill,
                    "priority": priority,
                    "recommendation":
                        f"Improve your knowledge of {skill}.",
                }
            )

    return improvements


def generate_career_recommendation(
    readiness_level,
    total_missing,
):
    """
    Generate a high-level career recommendation.
    """

    if readiness_level == "Highly Ready":

        return (
            "Your profile strongly matches this role. "
            "Focus on interview preparation and advanced projects."
        )

    if readiness_level == "Job Ready":

        return (
            "Your profile is well aligned with this role. "
            "Strengthen the remaining skill gaps and prepare "
            "for technical interviews."
        )

    if readiness_level == "Developing":

        return (
            "You have a good foundation but should focus on "
            "important missing skills to improve job readiness."
        )

    return (
        "Focus on building the core technical skills required "
        "for this role before applying."
    )


def generate_career_insights(
    match_score,
    matched_skills,
    skill_match_percentage,
    skill_gap_analysis,
):
    """
    Generate complete AI-powered career insights.

    Parameters:

    match_score:
        Final hybrid job match score.

    matched_skills:
        Skills matched between resume and job description.

    skill_match_percentage:
        Percentage of required skills matched.

    skill_gap_analysis:
        Output from analyze_skill_gaps().
    """

    readiness_level = get_readiness_level(
        match_score
    )

    strengths = generate_strengths(
        matched_skills,
        skill_match_percentage,
    )

    missing_skills = skill_gap_analysis.get(
        "missing_skills",
        [],
    )

    improvement_areas = generate_improvement_areas(
        missing_skills
    )

    total_missing = skill_gap_analysis.get(
        "total_missing",
        0,
    )

    recommendation = generate_career_recommendation(
        readiness_level,
        total_missing,
    )

    return {
        "match_score": match_score,

        "job_readiness":
            readiness_level,

        "strengths":
            strengths,

        "improvement_areas":
            improvement_areas,

        "career_recommendation":
            recommendation,

        "summary": {
            "matched_skills":
                len(matched_skills),

            "missing_skills":
                total_missing,

            "skill_match_percentage":
                skill_match_percentage,
        },
    }


_SKILL_DISPLAY_MAP = {
    "ai": "AI",
    "ml": "ML",
    "nlp": "NLP",
    "sql": "SQL",
    "html": "HTML",
    "css": "CSS",
    "aws": "AWS",
    "gcp": "GCP",
    "api": "API",
    "rest api": "REST API",
    "rest apis": "REST APIs",
    "ci/cd": "CI/CD",
    "ui/ux": "UI/UX",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "node.js": "Node.js",
    "express.js": "Express.js",
    "vue.js": "Vue.js",
    "react.js": "React.js",
    "next.js": "Next.js",
    "mongodb": "MongoDB",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "scikit-learn": "Scikit-Learn",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "spacy": "spaCy",
    "github": "GitHub",
    "gitlab": "GitLab",
    "graphql": "GraphQL",
    "fastapi": "FastAPI",
    "devops": "DevOps",
}


def _format_skill_label(skill: str) -> str:
    """Format a normalized skill string cleanly for human-readable summaries."""
    s = str(skill or "").strip()
    if not s:
        return ""
    lower = s.lower()
    if lower in _SKILL_DISPLAY_MAP:
        return _SKILL_DISPLAY_MAP[lower]
    if s.islower():
        return s.title()
    return s


def _join_natural(items: list) -> str:
    """Join a list of strings with commas and 'and'."""
    cleaned = [str(x).strip() for x in items if x and str(x).strip()]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]
    if len(cleaned) == 2:
        return f"{cleaned[0]} and {cleaned[1]}"
    return ", ".join(cleaned[:-1]) + f", and {cleaned[-1]}"


def _format_education_entry(edu: dict) -> str:
    """Format a single education dictionary into a clean readable string."""
    if not isinstance(edu, dict):
        return str(edu).strip()
    degree = (edu.get("degree") or "").strip()
    field = (edu.get("fieldOfStudy") or edu.get("branch") or "").strip()
    college = (
        edu.get("college")
        or edu.get("school")
        or edu.get("institution")
        or ""
    ).strip()
    year = (edu.get("year") or edu.get("endYear") or "").strip()
    start_year = (edu.get("startYear") or "").strip()
    cgpa = (edu.get("cgpa") or edu.get("grade") or "").strip()

    deg_part = degree
    if field and field.lower() not in degree.lower():
        deg_part = f"{degree} in {field}".strip() if degree else field

    if deg_part and college:
        base = f"{deg_part} from {college}"
    else:
        base = deg_part or college

    if start_year and year and start_year != year:
        base += f" ({start_year} - {year})"
    elif year:
        base += f" ({year})"

    if cgpa:
        base += f", {cgpa}"
    return base.strip()


def _format_experience_entry(exp: dict) -> str:
    """Format a single experience dictionary into a clean readable string."""
    if not isinstance(exp, dict):
        return str(exp).strip()
    role = (exp.get("role") or exp.get("position") or "").strip()
    company = (exp.get("company") or "").strip()
    start_date = (exp.get("startDate") or "").strip()
    end_date = (exp.get("endDate") or "").strip()
    duration = (exp.get("duration") or "").strip()
    if not duration and (start_date or end_date):
        duration = f"{start_date} - {end_date or 'Present'}".strip(" -")

    if role and company:
        base = f"{role} at {company}"
    else:
        base = role or company

    if base and duration:
        base += f" ({duration})"
    return base.strip()


def generate_resume_summary(
    extracted_info: dict,
    skills_data=None,
    resume_text: str = "",
    best_role: str = None,
) -> dict:
    """
    Generate a structured, factual resume summary and narrative paragraph
    strictly from the candidate's actual resume content (name, skills,
    education, experience, and projects).
    """
    info = extracted_info if isinstance(extracted_info, dict) else {}
    personal = info.get("personal") or info.get("basics") or {}
    if not isinstance(personal, dict):
        personal = {}

    # 1. Candidate identity & contact
    name = (
        personal.get("fullName")
        or personal.get("name")
        or ""
    ).strip()
    email = (personal.get("email") or "").strip()
    phone = (personal.get("phone") or "").strip()
    location = (
        personal.get("address")
        or personal.get("location")
        or ""
    ).strip()
    stated_title = (
        personal.get("title")
        or personal.get("label")
        or ""
    ).strip()
    written_summary = (personal.get("summary") or "").strip()

    # 2. Skills (merge skills_data and extracted_info.skills)
    raw_skills = []
    if isinstance(skills_data, dict):
        raw_skills.extend(skills_data.get("skills", []) or [])
    elif isinstance(skills_data, list):
        raw_skills.extend(skills_data)

    for s in (info.get("skills") or []):
        if isinstance(s, dict):
            val = s.get("name") or s.get("skill") or s.get("title") or ""
        else:
            val = str(s)
        if val:
            raw_skills.append(val)

    dedup_skills = []
    seen_lower = set()
    for s in raw_skills:
        clean_s = str(s).strip()
        if clean_s and clean_s.lower() not in seen_lower:
            seen_lower.add(clean_s.lower())
            dedup_skills.append(_format_skill_label(clean_s))

    # 3. Education
    edu_entries = [
        _format_education_entry(e)
        for e in (info.get("education") or [])
    ]
    edu_entries = [e for e in edu_entries if e]
    edu_str = edu_entries[0] if edu_entries else "Not specified"

    # 4. Experience
    exp_list = info.get("experience") or info.get("work") or []
    exp_entries = [_format_experience_entry(e) for e in exp_list]
    exp_entries = [e for e in exp_entries if e]
    exp_str = exp_entries[0] if exp_entries else "Fresher / No experience listed"

    # 5. Projects
    proj_list = info.get("projects") or []
    project_titles = []
    project_highlights = []
    for p in proj_list:
        if not isinstance(p, dict):
            continue
        p_title = (p.get("title") or p.get("name") or "").strip()
        p_tech = p.get("technologies") or p.get("techStack") or ""
        if isinstance(p_tech, list):
            p_tech = ", ".join(str(t).strip() for t in p_tech if t)
        p_tech = str(p_tech).strip()
        if p_title:
            project_titles.append(p_title)
            if p_tech:
                project_highlights.append(f"{p_title} ({p_tech})")
            else:
                project_highlights.append(p_title)

    projects_str = ", ".join(project_titles[:3]) if project_titles else "Not specified"

    # 6. Compose dynamic narrative summary strictly from extracted resume content
    sentences = []
    has_any_content = bool(
        name or dedup_skills or edu_entries or exp_entries or project_titles or written_summary
    )

    if has_any_content:
        subject = name if name else "This candidate"
        role_label = stated_title
        if not role_label and best_role:
            role_label = best_role.replace("-", " ").title()
            role_label = (
                role_label.replace("Node.Js", "Node.js")
                .replace("Ai/Ml", "AI/ML")
                .replace("Sql", "SQL")
                .replace("Api", "API")
            )
        if not role_label and exp_list and isinstance(exp_list[0], dict):
            role_label = (exp_list[0].get("role") or exp_list[0].get("position") or "").strip()

        if role_label and dedup_skills:
            skills_phrase = _join_natural(dedup_skills[:6])
            sentences.append(
                f"{subject} is a {role_label} with technical expertise in {skills_phrase}."
            )
        elif dedup_skills:
            skills_phrase = _join_natural(dedup_skills[:6])
            sentences.append(
                f"{subject} brings technical proficiency in {skills_phrase}."
            )
        elif role_label:
            sentences.append(f"{subject} is a {role_label}.")
        elif name:
            sentences.append(f"Resume profile summary for {name}.")

        if edu_entries and exp_entries:
            sentences.append(
                f"With an academic background in {edu_entries[0]}, they have practical experience as {exp_entries[0]}."
            )
        elif edu_entries:
            sentences.append(
                f"Their educational background includes {edu_entries[0]}."
            )
        elif exp_entries:
            sentences.append(
                f"They have hands-on experience working as {exp_entries[0]}."
            )

        if project_highlights:
            proj_phrase = _join_natural([p.rstrip(".") for p in project_highlights[:3]])
            sentences.append(
                f"Notable projects include {proj_phrase}."
            )

        if written_summary and len(written_summary) > 15:
            # Append resume's own summary statement if it adds distinct context
            norm_existing = " ".join(sentences).lower()
            if written_summary.lower()[:30] not in norm_existing:
                sentences.append(written_summary.rstrip(".") + ".")

    professional_summary = " ".join(sentences).strip()

    return {
        "name": name or "Not specified",
        "email": email or "Not specified",
        "phone": phone,
        "education": edu_str,
        "experience": exp_str,
        "projects": projects_str,
        "projectTitles": project_titles[:5],
        "skills": dedup_skills[:12],
        "location": location,
        "professionalSummary": professional_summary,
    }