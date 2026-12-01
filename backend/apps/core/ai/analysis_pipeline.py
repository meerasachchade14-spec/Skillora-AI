# ---------------------------------------------------------
# Complete AI Analysis Pipeline
# ---------------------------------------------------------

from apps.core.ai.resume_parser import (
    extract_resume_text,
    preprocess_resume_text,
)

from apps.core.ai.skill_extractor import (
    extract_skills,
)

from apps.core.ai.job_analyzer import (
    analyze_job_description,
)

from apps.core.ai.matching_engine import (
    match_resume_with_job,
)

from apps.core.ai.skill_intelligence import (
    analyze_skill_gaps,
)

from apps.core.ai.career_insights import (
    generate_career_insights,
    generate_resume_summary,
)

from apps.core.ai.job_role_taxonomy import (
    JOB_ROLE_TAXONOMY,
    match_roles_for_skills,
)

from apps.core.ai.learning_roadmap import (
    generate_learning_roadmap,
)

from apps.core.ai.resume_quality_analyzer import (
    generate_quality_report,
)

from apps.core.ai.information_extractor import (
    extract_resume_information,
)


def analyze_resume_with_job(
    resume_file_path=None,
    job_description="",
    resume_text=None,
):
    """
    Complete AI-powered resume and job description
    analysis pipeline.

    Steps:

    1. Extract resume text
    2. Preprocess resume text
    3. Extract resume skills
    4. Analyze job description
    5. Match resume with job
    6. Analyze skill gaps
    7. Generate career insights
    8. Generate personalized learning roadmap
    """

    # -------------------------------------------------
    # Step 1: Extract Resume Text
    # -------------------------------------------------

    if not resume_text and resume_file_path:
        resume_text = extract_resume_text(
            resume_file_path
        )
        
    if not resume_text:
        resume_text = ""

    # -------------------------------------------------
    # Step 2: NLP Preprocessing
    # -------------------------------------------------

    processed_resume_text = (
        preprocess_resume_text(
            resume_text
        )
    )

    # -------------------------------------------------
    # Step 3: Extract Resume Skills
    # -------------------------------------------------

    resume_skills = extract_skills(
        resume_text
    )

    # -------------------------------------------------
    # Step 4: Analyze Job Description
    # -------------------------------------------------

    if not job_description or not job_description.strip():
        matched_roles = match_roles_for_skills(resume_skills.get("skills", []))
        top_role = matched_roles[0]["role"] if matched_roles else None
        if top_role and top_role in JOB_ROLE_TAXONOMY:
            role_info = JOB_ROLE_TAXONOMY[top_role]
            role_title = top_role.replace("-", " ").title()
            req_skills = ", ".join(role_info.get("required_skills", []))
            pref_skills = ", ".join(role_info.get("preferred_skills", []))
            job_description = (
                f"Job Title: {role_title}\n\n"
                f"Role Overview:\n{role_info.get('description', '')}\n\n"
                f"Required Skills:\n{req_skills}\n\n"
                f"Preferred Skills:\n{pref_skills}"
            )
        else:
            job_description = (
                "Job Title: Software Developer\n\n"
                "Role Overview:\nBuilds, reviews, and maintains software applications.\n\n"
                "Required Skills:\nPython, JavaScript, React, SQL, Git, REST API"
            )

    job_analysis = analyze_job_description(
        job_description
    )

    job_skills = job_analysis.get(
        "skills",
        [],
    )

    # -------------------------------------------------
    # Step 5: Resume-Job Matching
    # -------------------------------------------------

    matching_result = (
        match_resume_with_job(
            resume_text=processed_resume_text,
            job_description=job_description,
            resume_skills=resume_skills.get("skills", []),
            job_skills=job_skills,
        )
    )

    # -------------------------------------------------
    # Step 6: Skill Gap Analysis
    # -------------------------------------------------

    skill_gap_analysis = (
        analyze_skill_gaps(
            matched_skills=matching_result[
                "matched_skills"
            ],
            missing_skills=matching_result[
                "missing_skills"
            ],
        )
    )

    # -------------------------------------------------
    # Step 7: Career Insights
    # -------------------------------------------------

    career_insights = (
        generate_career_insights(
            match_score=matching_result[
                "final_match_score"
            ],
            matched_skills=matching_result[
                "matched_skills"
            ],
            skill_match_percentage=matching_result[
                "skill_match_percentage"
            ],
            skill_gap_analysis=skill_gap_analysis,
        )
    )

    # -------------------------------------------------
    # Step 8: Personalized Learning Roadmap
    # -------------------------------------------------

    learning_roadmap = (
        generate_learning_roadmap(
            skill_gap_analysis
        )
    )

    # -------------------------------------------------
    # Step 9: Resume Quality Analysis
    # -------------------------------------------------

    # Extract full structured information so detect_missing_sections()
    # can use both structured data AND keyword scanning (not just keywords).
    extracted_info_for_quality = extract_resume_information(resume_text) if resume_text.strip() else {}

    quality_analysis = generate_quality_report(
        resume_text=resume_text,
        extracted_info=extracted_info_for_quality,
        skills_data=resume_skills,
    )

    matched_roles = match_roles_for_skills(resume_skills.get("skills", []))
    best_role = matched_roles[0]["role"] if matched_roles else None

    resume_summary = generate_resume_summary(
        extracted_info=extracted_info_for_quality,
        skills_data=resume_skills,
        resume_text=resume_text,
        best_role=best_role,
    )

    # -------------------------------------------------
    # Complete Result
    # -------------------------------------------------

    return {
        "resume_analysis": {
            "resume_text": resume_text,
            "processed_text": processed_resume_text,
            "skills": resume_skills,
        },

        "extracted_info": extracted_info_for_quality,

        "resume_summary": resume_summary,

        "job_analysis": job_analysis,

        "matching_result": matching_result,

        "skill_gap_analysis": skill_gap_analysis,

        "career_insights": career_insights,

        "learning_roadmap": learning_roadmap,

        "quality_analysis": quality_analysis,
    }