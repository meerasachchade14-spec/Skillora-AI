import os
import random
from datetime import datetime
from pathlib import Path
from bson import ObjectId
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

from config.db import check_db_connection, get_db
from apps.core.serializers import (
    ResumeUploadSerializer, 
    SkillMatchSerializer, 
    RoadmapUpdateSerializer
)
from apps.authentication.views import get_user_profile_response_dict
from apps.core.ai.resume_parser import extract_resume_text
from apps.core.ai.information_extractor import extract_resume_information
from apps.core.ai.resume_quality_analyzer import generate_quality_report, improve_single_bullet
from apps.core.ai.interview_question_engine import generate_interview_questions
from apps.core.ai.hr_question_engine import generate_hr_questions
from apps.core.ai.job_role_taxonomy import JOB_ROLE_TAXONOMY, match_roles_for_skills
from apps.core.ai.career_insights import generate_resume_summary


def safe_media_path(relative_path):
    """
    Resolves a relative file path stored in the database into an absolute
    filesystem path that is guaranteed to be inside MEDIA_ROOT.

    This prevents path-traversal attacks where a malicious or corrupted
    ``file_path`` value (e.g. ``../../etc/passwd``) could escape MEDIA_ROOT.

    Returns the resolved absolute path string if safe.
    Raises PermissionError if the resolved path escapes MEDIA_ROOT.
    """
    media_root = Path(settings.MEDIA_ROOT).resolve()
    candidate = (media_root / relative_path).resolve()
    # Path.is_relative_to() was added in Python 3.9; use string prefix for 3.8 compat
    if not str(candidate).startswith(str(media_root)):
        raise PermissionError(
            f"Unsafe file path detected: '{relative_path}' resolves outside MEDIA_ROOT."
        )
    return str(candidate)

def text_from_resume_data(resume_data):
    """
    Reconstructs clean plain text from structured resumeData JSON.
    Essential when resumes are created or edited in Resume Builder (which exports canvas images).
    Ensures structured data (personal, education, experience, skills, projects, certifications,
    languages, achievements, volunteer, custom sections) is converted into readable text for AI analysis.
    """
    if not isinstance(resume_data, dict):
        return ""
    parts = []
    
    # 1. Personal Information (support both builder schema and standard json-resume basics)
    personal = resume_data.get("personal", {})
    if not personal and isinstance(resume_data.get("basics"), dict):
        personal = resume_data.get("basics")
        
    if isinstance(personal, dict):
        for k in ["fullName", "name", "title", "label", "email", "phone", "address", "summary", "linkedin", "github", "portfolio"]:
            val = personal.get(k)
            if val:
                parts.append(str(val))
                
    # 2. Skills
    skills = resume_data.get("skills", [])
    if skills and isinstance(skills, list):
        cleaned_skills = []
        for s in skills:
            if isinstance(s, dict):
                skill_name = s.get("name") or s.get("skill")
                if skill_name:
                    cleaned_skills.append(str(skill_name))
            elif s:
                cleaned_skills.append(str(s))
        if cleaned_skills:
            parts.append("Skills: " + ", ".join(cleaned_skills))
        
    # 3. Experience (support both 'experience' and 'work')
    experience = resume_data.get("experience") or resume_data.get("work") or []
    if isinstance(experience, list):
        for exp in experience:
            if isinstance(exp, dict):
                role = exp.get("role") or exp.get("position", "")
                company = exp.get("company", "")
                desc = exp.get("description", "")
                loc = exp.get("location", "")
                dur = f"{exp.get('startDate', '')} - {exp.get('endDate', 'Present')}" if exp.get('startDate') else exp.get('duration', '')
                exp_line = f"Experience: {role} at {company}".strip()
                if dur:
                    exp_line += f" ({dur})"
                if loc:
                    exp_line += f", {loc}"
                if desc:
                    exp_line += f". {desc}"
                parts.append(exp_line)
            
    # 4. Education
    education = resume_data.get("education", [])
    if isinstance(education, list):
        for edu in education:
            if isinstance(edu, dict):
                degree = edu.get("degree", "")
                field = edu.get("fieldOfStudy") or edu.get("branch", "")
                school = edu.get("college") or edu.get("school", "") or edu.get("institution", "")
                year = edu.get("year") or edu.get("endYear", "")
                cgpa = edu.get("cgpa") or edu.get("grade", "")
                desc = edu.get("description", "")
                edu_line = f"Education: {degree}"
                if field:
                    edu_line += f" in {field}"
                if school:
                    edu_line += f" at {school}"
                if year:
                    edu_line += f" ({year})"
                if cgpa:
                    edu_line += f", CGPA/Grade: {cgpa}"
                if desc:
                    edu_line += f". {desc}"
                parts.append(edu_line)
            
    # 5. Projects
    projects = resume_data.get("projects", [])
    if isinstance(projects, list):
        for proj in projects:
            if isinstance(proj, dict):
                title = proj.get("title") or proj.get("name", "")
                tech = proj.get("technologies") or proj.get("techStack", "")
                if isinstance(tech, list):
                    tech = ", ".join(tech)
                desc = proj.get("description", "")
                role = proj.get("role", "")
                proj_line = f"Project: {title}"
                if role:
                    proj_line += f" ({role})"
                if tech:
                    proj_line += f". Technologies: {tech}"
                if desc:
                    proj_line += f". {desc}"
                parts.append(proj_line)

    # 6. Certifications
    certifications = resume_data.get("certifications", [])
    if isinstance(certifications, list):
        for cert in certifications:
            if isinstance(cert, dict):
                name = cert.get("name") or cert.get("title", "")
                issuer = cert.get("organization") or cert.get("issuer", "")
                date = cert.get("issueDate") or cert.get("date", "")
                cert_line = f"Certification: {name}"
                if issuer:
                    cert_line += f" by {issuer}"
                if date:
                    cert_line += f" ({date})"
                parts.append(cert_line)

    # 7. Languages
    languages = resume_data.get("languages", [])
    if isinstance(languages, list):
        lang_strs = []
        for lang in languages:
            if isinstance(lang, dict):
                name = lang.get("language") or lang.get("name", "")
                prof = lang.get("proficiency", "")
                lang_strs.append(f"{name} ({prof})" if prof else name)
            elif lang:
                lang_strs.append(str(lang))
        if lang_strs:
            parts.append("Languages: " + ", ".join(lang_strs))

    # 8. Achievements
    achievements = resume_data.get("achievements", [])
    if isinstance(achievements, list):
        for ach in achievements:
            if isinstance(ach, dict):
                title = ach.get("title", "")
                org = ach.get("organization", "")
                desc = ach.get("description", "")
                ach_line = f"Achievement: {title}"
                if org:
                    ach_line += f" from {org}"
                if desc:
                    ach_line += f". {desc}"
                parts.append(ach_line)

    # 9. Volunteer
    volunteer = resume_data.get("volunteer", [])
    if isinstance(volunteer, list):
        for vol in volunteer:
            if isinstance(vol, dict):
                role = vol.get("role", "")
                org = vol.get("organization", "")
                desc = vol.get("description", "")
                vol_line = f"Volunteer: {role} at {org}"
                if desc:
                    vol_line += f". {desc}"
                parts.append(vol_line)

    # 10. Custom Sections
    custom_sections = resume_data.get("customSections", [])
    if isinstance(custom_sections, list):
        for cs in custom_sections:
            if isinstance(cs, dict):
                title = cs.get("title", "")
                content = cs.get("content") or cs.get("description", "")
                if title or content:
                    parts.append(f"{title}: {content}")
            
    return "\n".join(parts)



def calculate_resume_quality_score(resume_text, skills_data, extracted_info):
    """
    Calculates a deterministic 0-100 ATS resume quality and completeness score
    based strictly on the actual uploaded resume content (no random numbers, no fake job).
    """
    if not resume_text or not resume_text.strip():
        return 0

    score = 0
    words = resume_text.split()
    word_count = len(words)

    personal = extracted_info.get("personal", {}) if isinstance(extracted_info, dict) else {}
    education = extracted_info.get("education", []) if isinstance(extracted_info, dict) else []
    experience = extracted_info.get("experience", []) if isinstance(extracted_info, dict) else []
    projects = extracted_info.get("projects", []) if isinstance(extracted_info, dict) else []
    skills = skills_data.get("skills", []) if isinstance(skills_data, dict) else []
    categories = skills_data.get("categories", {}) if isinstance(skills_data, dict) else {}

    # 1. Contact Information Completeness (up to 15 points)
    if personal.get("fullName"):
        score += 5
    if personal.get("email"):
        score += 5
    if personal.get("phone"):
        score += 5

    # 2. Structural Section Coverage (up to 40 points)
    if education and len(education) > 0:
        score += 15
    elif "education" in resume_text.lower():
        score += 10

    if experience and len(experience) > 0:
        score += 15
    elif "experience" in resume_text.lower() or "internship" in resume_text.lower():
        score += 10

    if projects and len(projects) > 0:
        score += 10
    elif "project" in resume_text.lower():
        score += 7

    # 3. Technical Skills Breadth & Taxonomy Coverage (up to 30 points)
    skill_count = len(skills)
    if skill_count >= 8:
        score += 25
    elif skill_count >= 5:
        score += 20
    elif skill_count >= 3:
        score += 15
    elif skill_count >= 1:
        score += 10

    if len(categories) >= 3:
        score += 5
    elif len(categories) >= 1:
        score += 3

    # 4. Content Volume & Substance (up to 15 points)
    if word_count >= 250:
        score += 10
    elif word_count >= 100:
        score += 6
    elif word_count >= 50:
        score += 3

    import re
    has_metrics = bool(re.search(r'\d+%', resume_text) or re.search(r'\$\d+', resume_text) or re.search(r'\b\d+\s*(?:users|clients|projects|features|x|times)\b', resume_text, re.IGNORECASE))
    if has_metrics:
        score += 5

    return min(max(score, 10), 98)

def get_demo_analysis_data(user_name, user_email, user_phone, user_skills, education_str, experience_str, score):
    """
    Returns minimal scaffolded analysis data when no resume file is present.
    Does NOT inject dummy strengths, weaknesses, or improvement tips — those
    must be derived from the actual uploaded resume by the AI quality analyzer.
    """
    skills_list = [s.get('name') if isinstance(s, dict) else str(s) for s in user_skills]

    return {
        "score": score,
        "summary": {
            "name": user_name or "User",
            "email": user_email,
            "phone": user_phone or "",
            "education": education_str or "Not specified",
            "experience": experience_str or "Fresher / No experience listed"
        },
        "skills": skills_list,
        "missingSkills": [],
        "strengths": [],
        "weaknesses": [],
        "improvementTips": [],
        "quality_analysis": {
            "weak_bullets": [],
            "missing_sections": [],
            "quality_issues": [],
            "overall_grade": "Insufficient Data",
            "total_issues": 0,
            "has_issues": False,
        }
    }

def get_demo_roadmap_data(role="Software Engineer"):
    return {
        "title": f"AI Learning Roadmap for {role}",
        "progress": 35,
        "steps": [
            {
                "id": "step-1",
                "name": "Core Language Mastery",
                "status": "completed",
                "description": "Master programming fundamentals, data structures, and algorithms.",
                "resources": "LeetCode, freeCodeCamp Python/JS tutorials",
                "skills": ["Algorithms", "Data Structures", "Problem Solving"]
            },
            {
                "id": "step-2",
                "name": "Web Development & Frameworks",
                "status": "in-progress",
                "description": "Build responsive web applications using React, HTML/CSS, and Django.",
                "resources": "Official React Documentation, Django Girls Tutorial",
                "skills": ["React.js", "Django", "HTML5", "CSS3"]
            },
            {
                "id": "step-3",
                "name": "Databases & API Design",
                "status": "todo",
                "description": "Learn SQL/NoSQL databases, schema designs, and RESTful API integrations.",
                "resources": "MDN Web Docs: REST APIs, PostgreSQL Tutorial",
                "skills": ["SQL", "MongoDB", "REST APIs"]
            },
            {
                "id": "step-4",
                "name": "DevOps & Cloud Deployment",
                "status": "todo",
                "description": "Understand containerization with Docker and deployment onto AWS/GCP.",
                "resources": "Docker handbook, AWS Free Tier guides",
                "skills": ["Docker", "AWS", "CI/CD"]
            }
        ]
    }

def get_demo_job_data(skills):
    # Dynamic generation based on skills
    jobs = [
        {
            "id": "job-1",
            "title": "Junior Python Developer",
            "company": "TechLogix Solutions",
            "location": "Mumbai, India (Hybrid)",
            "matchScore": 92,
            "salary": "₹6,00,000 - ₹8,00,000",
            "description": "We are looking for a Junior Python Developer who is passionate about backend engineering, Django, and database designs.",
            "type": "Full-time",
            "link": "#"
        },
        {
            "id": "job-2",
            "title": "Frontend React Developer",
            "company": "Appify Technologies",
            "location": "Bengaluru, India (Remote)",
            "matchScore": 88,
            "salary": "₹8,00,000 - ₹11,00,000",
            "description": "Join our fast-paced UI team to design and develop interactive consumer dashboards in React.js and Tailwind CSS.",
            "type": "Full-time",
            "link": "#"
        },
        {
            "id": "job-3",
            "title": "Associate Software Engineer",
            "company": "Global Systems Inc.",
            "location": "Pune, India (On-site)",
            "matchScore": 82,
            "salary": "₹5,00,000 - ₹7,00,000",
            "description": "Entry level engineering role focusing on full-stack development, version control, and contributing to agile deliverables.",
            "type": "Full-time",
            "link": "#"
        }
    ]
    return jobs

def get_demo_insights_data(score=85):
    return {
        "readinessScore": score,
        "salaryPrediction": {
            "min": 450000,
            "max": 850000,
            "average": 650000,
            "currency": "INR"
        },
        "timeline": [
            {"milestone": "Resume Optimization", "date": "Completed", "description": "Profile parsed and ATS-optimized."},
            {"milestone": "Core Skill Acquisition", "date": "Next 1-2 Months", "description": "Acquiring missing skills such as Docker and AWS."},
            {"milestone": "Project Building", "date": "Next 3 Months", "description": "Constructing portfolio projects to prove technical capabilities."},
            {"milestone": "Mock Interviews", "date": "Next 4 Months", "description": "Enrolling in mock technical interviews and DSA preps."}
        ],
        "demandTrend": [
            {"skill": "React.js", "demandLevel": "High"},
            {"skill": "Django", "demandLevel": "Medium-High"},
            {"skill": "AWS Cloud", "demandLevel": "High"},
            {"skill": "Docker Containers", "demandLevel": "Medium"}
        ]
    }


# --- VIEWS ---

class ResumeUploadView(APIView):
    """
    POST /api/resume/upload
    Uploads a resume file (linked to user), saves it in media folder, 
    persists metadata in resumes collection, and sets it as user's active resume.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        serializer = ResumeUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        file_obj = serializer.validated_data['file']
        
        import json
        resume_data_input = request.data.get('resumeData')
        if isinstance(resume_data_input, str):
            try:
                resume_data = json.loads(resume_data_input)
            except Exception:
                resume_data = None
        else:
            resume_data = resume_data_input
            
        db = get_db()
        
        # Check if updating an existing resume to avoid duplicates
        existing_resume_id = request.data.get('resume_id') or request.data.get('resumeId')
        existing_resume = None
        if existing_resume_id:
            try:
                existing_resume = db.resumes.find_one({'_id': ObjectId(existing_resume_id), 'user_id': ObjectId(request.user.id)})
            except Exception:
                existing_resume = None

        # Enforce directory existence
        os.makedirs(os.path.join(settings.MEDIA_ROOT, 'resumes'), exist_ok=True)
        
        # Save file to media/resumes/
        timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
        file_name = f"{timestamp}_{file_obj.name}"
        file_path = os.path.join('resumes', file_name)
        
        saved_path = default_storage.save(file_path, ContentFile(file_obj.read()))
        try:
            full_disk_path = safe_media_path(saved_path)
        except PermissionError:
            default_storage.delete(saved_path)
            return Response({"error": "Invalid file path."}, status=status.HTTP_400_BAD_REQUEST)
        full_url = request.build_absolute_uri(settings.MEDIA_URL + saved_path.replace("\\", "/"))
        resume_name = (request.data.get('resumeName') or request.data.get('name') or '').strip() or file_obj.name

        # Clean old file if updating
        if existing_resume and existing_resume.get('file_path'):
            old_path = existing_resume.get('file_path')
            if default_storage.exists(old_path):
                default_storage.delete(old_path)

        # 1. Text extraction - Do not depend on image-only PDF extraction!
        raw_text = ""
        if resume_data:
            raw_text = text_from_resume_data(resume_data)
        
        if not raw_text.strip() and os.path.exists(full_disk_path):
            try:
                raw_text = extract_resume_text(full_disk_path)
            except Exception as e:
                print(f"File text extraction warning: {e}")
                raw_text = ""

        # 2. Structured information extraction
        if resume_data:
            extracted_info = resume_data
        else:
            extracted_info = extract_resume_information(raw_text) if raw_text.strip() else {}

        # 3. Skills extraction
        from apps.core.ai.skill_extractor import extract_skills
        skills_data = extract_skills(raw_text) if raw_text.strip() else {"skills": [], "categories": {}}
        if resume_data and isinstance(resume_data.get('skills'), list):
            for s in resume_data['skills']:
                s_name = s.get('name') if isinstance(s, dict) else str(s)
                if s_name and s_name.strip() and s_name.lower() not in [x.lower() for x in skills_data['skills']]:
                    skills_data['skills'].append(s_name.strip())

        # 4. ATS Quality Score calculation
        ats_score = calculate_resume_quality_score(raw_text, skills_data, extracted_info)
        upload_date = datetime.utcnow().strftime('%d %B %Y')
        
        if existing_resume:
            resume_id = str(existing_resume['_id'])
            db.resumes.update_one(
                {'_id': existing_resume['_id']},
                {'$set': {
                    'filename': file_obj.name,
                    'resumeName': resume_name,
                    'atsScore': ats_score,
                    'uploadDate': upload_date,
                    'file_path': saved_path,
                    'file_url': full_url,
                    'resumeData': extracted_info,
                    'updated_at': datetime.utcnow()
                }}
            )
            # Invalidate old cached analysis so fresh analysis is generated
            db.resume_analyses.delete_many({'resume_id': existing_resume['_id']})
        else:
            # Save new resume document to MongoDB
            resume_doc = {
                'user_id': ObjectId(request.user.id),
                'filename': file_obj.name,
                'resumeName': resume_name,
                'atsScore': ats_score,
                'uploadDate': upload_date,
                'file_path': saved_path,
                'file_url': full_url,
                'resumeData': extracted_info,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }
            db.resumes.insert_one(resume_doc)
            resume_id = str(resume_doc['_id'])
        
        # Update user's active resume and merge skills
        user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
        current_skills = user_doc.get('skills', []) if user_doc else []
        current_skill_names = [s.get('name', '').lower() if isinstance(s, dict) else str(s).lower() for s in current_skills]
        
        updated_skills = list(current_skills)
        for s in skills_data.get('skills', []):
            if s and s.lower() not in current_skill_names:
                updated_skills.append({'name': s})
                current_skill_names.append(s.lower())

        db.users.update_one(
            {'_id': ObjectId(request.user.id)},
            {'$set': {
                'resume': {
                    'id': resume_id,
                    'name': resume_name,
                    'filename': file_obj.name,
                    'atsScore': ats_score,
                    'uploadDate': upload_date,
                    'fileUrl': full_url
                },
                'skills': updated_skills,
                'updated_at': datetime.utcnow()
            }}
        )
        
        # Get updated user profile dict
        updated_user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
        
        status_code = status.HTTP_200_OK if existing_resume else status.HTTP_201_CREATED
        return Response({
            "message": "Resume updated successfully." if existing_resume else "Resume uploaded successfully.",
            "resume": {
                "id": resume_id,
                "name": resume_name,
                "resumeName": resume_name,
                "filename": file_obj.name,
                "atsScore": ats_score,
                "uploadDate": upload_date,
                "fileUrl": full_url,
                "resumeData": extracted_info
            },
            "user": get_user_profile_response_dict(updated_user_doc)
        }, status=status_code)



class ResumeListView(APIView):
    """
    GET /api/resume
    Retrieves the logged-in user's resume history.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        db = get_db()
        cursor = db.resumes.find({'user_id': ObjectId(request.user.id)}).sort('created_at', -1)
        
        resumes_list = []
        for doc in cursor:
            display_name = doc.get('resumeName') or doc.get('filename')
            resumes_list.append({
                "id": str(doc['_id']),
                "name": display_name,
                "resumeName": display_name,
                "filename": doc.get('filename'),
                "date": doc.get('uploadDate'),
                "uploadDate": doc.get('uploadDate'),
                "score": doc.get('atsScore', 85),
                "atsScore": doc.get('atsScore', 85),
                "status": "Analyzed",
                "fileUrl": doc.get('file_url')
            })
            
        return Response(resumes_list, status=status.HTTP_200_OK)


class ResumeDetailView(APIView):
    """
    GET /api/resume/<resume_id>
    Retrieves the specific resume document along with its parsed JSON.
    
    PUT /api/resume/<resume_id>
    Updates the resume data and PDF file.
    
    DELETE /api/resume/<resume_id>
    Deletes the specific resume document. Scoped to authenticated user.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get(self, request, resume_id):
        db = get_db()
        try:
            resume_obj_id = ObjectId(resume_id)
        except Exception:
            return Response({"error": "Invalid resume ID."}, status=status.HTTP_400_BAD_REQUEST)
            
        resume = db.resumes.find_one({'_id': resume_obj_id})
        if not resume:
            return Response({"error": "Resume not found."}, status=status.HTTP_404_NOT_FOUND)
            
        if str(resume.get('user_id')) != request.user.id:
            return Response({"error": "You do not have permission to view this resume."}, status=status.HTTP_403_FORBIDDEN)
            
        resume_data = resume.get('resumeData')
        
        # If resumeData doesn't exist, try to parse it from the saved PDF
        if not resume_data and resume.get('file_path'):
            file_path = resume.get('file_path')
            try:
                full_disk_path = safe_media_path(file_path)
            except PermissionError as e:
                print(f"Path traversal blocked in ResumeDetailView.get: {e}")
                full_disk_path = None
            if full_disk_path and os.path.exists(full_disk_path):
                try:
                    raw_text = extract_resume_text(full_disk_path)
                    resume_data = extract_resume_information(raw_text)
                    # Save back to DB
                    db.resumes.update_one({'_id': resume_obj_id}, {'$set': {'resumeData': resume_data}})
                except Exception as e:
                    print(f"Extraction error: {e}")
                    resume_data = {}
            else:
                resume_data = {}
                
        display_name = resume.get('resumeName') or resume.get('filename')
        return Response({
            "id": str(resume['_id']),
            "name": display_name,
            "resumeName": display_name,
            "filename": resume.get('filename'),
            "uploadDate": resume.get('uploadDate'),
            "fileUrl": resume.get('file_url'),
            "resumeData": resume_data or {}
        }, status=status.HTTP_200_OK)

    def put(self, request, resume_id):
        import json
        db = get_db()
        try:
            resume_obj_id = ObjectId(resume_id)
        except Exception:
            return Response({"error": "Invalid resume ID."}, status=status.HTTP_400_BAD_REQUEST)
            
        resume = db.resumes.find_one({'_id': resume_obj_id})
        if not resume:
            return Response({"error": "Resume not found."}, status=status.HTTP_404_NOT_FOUND)
            
        if str(resume.get('user_id')) != request.user.id:
            return Response({"error": "You do not have permission to update this resume."}, status=status.HTTP_403_FORBIDDEN)
            
        resume_data_input = request.data.get('resumeData')
        if isinstance(resume_data_input, str):
            try:
                resume_data = json.loads(resume_data_input)
            except Exception:
                resume_data = None
        else:
            resume_data = resume_data_input
            
        update_fields = {'updated_at': datetime.utcnow()}
        if resume_data:
            update_fields['resumeData'] = resume_data
        resume_name = (request.data.get('resumeName') or request.data.get('name') or '').strip()
        if resume_name:
            update_fields['resumeName'] = resume_name
            
        file_obj = request.FILES.get('file')
        if file_obj:
            old_file_path = resume.get('file_path')
            if old_file_path and default_storage.exists(old_file_path):
                default_storage.delete(old_file_path)
                
            timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
            file_name = f"{timestamp}_{file_obj.name}"
            # Ensure resumes directory exists
            os.makedirs(os.path.join(settings.MEDIA_ROOT, 'resumes'), exist_ok=True)
            file_path = os.path.join('resumes', file_name)
            saved_path = default_storage.save(file_path, ContentFile(file_obj.read()))
            try:
                safe_media_path(saved_path)  # Validate new path is inside MEDIA_ROOT
            except PermissionError:
                default_storage.delete(saved_path)
                return Response({"error": "Invalid file path."}, status=status.HTTP_400_BAD_REQUEST)
            full_url = request.build_absolute_uri(settings.MEDIA_URL + saved_path.replace("\\", "/"))
            
            update_fields['file_path'] = saved_path
            update_fields['file_url'] = full_url
            update_fields['filename'] = file_obj.name
            if not resume_name and not resume.get('resumeName'):
                update_fields['resumeName'] = file_obj.name
            
        # Recalculate score and extract skills from the latest saved resume data
        from apps.core.ai.skill_extractor import extract_skills
        effective_resume_data = resume_data or resume.get('resumeData')
        raw_text = ""
        if effective_resume_data:
            raw_text = text_from_resume_data(effective_resume_data)

        if not raw_text.strip():
            target_path = update_fields.get('file_path') or resume.get('file_path')
            if target_path:
                try:
                    full_disk = safe_media_path(target_path)
                except PermissionError as e:
                    print(f"Path traversal blocked in ResumeDetailView.put: {e}")
                    full_disk = None
                if full_disk and os.path.exists(full_disk):
                    try:
                        raw_text = extract_resume_text(full_disk)
                    except Exception:
                        raw_text = ""

        skills_data = extract_skills(raw_text) if raw_text.strip() else {"skills": [], "categories": {}}
        if effective_resume_data and isinstance(effective_resume_data.get('skills'), list):
            for s in effective_resume_data['skills']:
                s_name = s.get('name') if isinstance(s, dict) else str(s)
                if s_name and s_name.strip() and s_name.lower() not in [x.lower() for x in skills_data['skills']]:
                    skills_data['skills'].append(s_name.strip())

        extracted_info = effective_resume_data or (extract_resume_information(raw_text) if raw_text.strip() else {})
        ats_score = calculate_resume_quality_score(raw_text, skills_data, extracted_info)
        update_fields['atsScore'] = ats_score

        db.resumes.update_one({'_id': resume_obj_id}, {'$set': update_fields})
        
        # Invalidate old cached analysis so next analysis call uses the latest saved data
        db.resume_analyses.delete_many({'resume_id': resume_obj_id})

        # Fetch updated resume doc for syncing
        updated_resume = db.resumes.find_one({'_id': resume_obj_id}) or {}

        # Update user active resume and merge skills
        user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
        current_skills = user_doc.get('skills', []) if user_doc else []
        current_skill_names = [s.get('name', '').lower() if isinstance(s, dict) else str(s).lower() for s in current_skills]
        
        updated_skills = list(current_skills)
        for s in skills_data.get('skills', []):
            if s and s.lower() not in current_skill_names:
                updated_skills.append({'name': s})
                current_skill_names.append(s.lower())

        display_name = updated_resume.get('resumeName') or updated_resume.get('filename')
        user_update = {
            'skills': updated_skills,
            'updated_at': datetime.utcnow(),
            'resume': {
                'id': resume_id,
                'name': display_name,
                'filename': updated_resume.get('filename') or (file_obj.name if file_obj else 'resume.pdf'),
                'atsScore': ats_score,
                'uploadDate': updated_resume.get('uploadDate') or datetime.utcnow().strftime('%d %B %Y'),
                'fileUrl': updated_resume.get('file_url') or ''
            }
        }
        db.users.update_one({'_id': ObjectId(request.user.id)}, {'$set': user_update})

        updated_user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})

        return Response({
            "message": "Resume updated successfully.",
            "resume": {
                "id": resume_id,
                "name": display_name,
                "resumeName": display_name,
                "filename": updated_resume.get('filename'),
                "atsScore": updated_resume.get('atsScore'),
                "uploadDate": updated_resume.get('uploadDate'),
                "fileUrl": updated_resume.get('file_url'),
                "resumeData": updated_resume.get('resumeData', {})
            },
            "user": get_user_profile_response_dict(updated_user_doc)
        }, status=status.HTTP_200_OK)


    def delete(self, request, resume_id):
        db = get_db()
        try:
            resume_obj_id = ObjectId(resume_id)
        except Exception:
            return Response({"error": "Invalid resume ID."}, status=status.HTTP_400_BAD_REQUEST)
            
        # Security: verify ownership before deletion
        resume = db.resumes.find_one({'_id': resume_obj_id})
        if not resume:
            return Response({"error": "Resume not found."}, status=status.HTTP_404_NOT_FOUND)
            
        if str(resume.get('user_id')) != request.user.id:
            return Response({"error": "You do not have permission to delete this resume."}, status=status.HTTP_403_FORBIDDEN)
            
        # Delete the resume document
        db.resumes.delete_one({'_id': resume_obj_id})
        
        # Clean up related analysis and matching history
        db.resume_analyses.delete_many({'resume_id': resume_obj_id})
        db.matcher_history.delete_many({'resume_id': resume_obj_id})
        
        # Delete file from local storage if exists
        file_path = resume.get('file_path')
        if file_path:
            if default_storage.exists(file_path):
                default_storage.delete(file_path)
                
        # If deleted resume was active, clear active resume on user profile
        user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
        active_resume = user_doc.get('resume', {})
        if active_resume.get('id') == resume_id:
            db.users.update_one(
                {'_id': ObjectId(request.user.id)},
                {'$set': {'resume': {}, 'updated_at': datetime.utcnow()}}
            )
            
        return Response({"message": "Resume deleted successfully."}, status=status.HTTP_200_OK)


class ResumeAnalysisView(APIView):
    """
    POST / GET /api/analysis/<resume_id>
    Retrieves or generates resume analysis results. Scoped to authenticated user.
    """
    permission_classes = [IsAuthenticated]

    def get_user_details(self, user):
        latest_exp = user.experience[0] if user.experience else None
        graduation = user.education.get('graduation', {}) if user.education else {}
        
        edu_str = f"{graduation.get('degree', '')} in {graduation.get('branch', '')}" if graduation else "Degree Not Listed"
        exp_str = f"{latest_exp.get('role', '')} at {latest_exp.get('company', '')}" if latest_exp else "Fresher / No experience listed"
        return edu_str, exp_str

    def _generate_analysis(self, request, resume, resume_obj_id, job_description=""):
        db = get_db()
        from apps.core.ai.analysis_pipeline import analyze_resume_with_job
        from apps.core.ai.skill_extractor import extract_skills
        from apps.core.ai.information_extractor import extract_resume_information
        import os
        from django.conf import settings
        
        structured_data = resume.get('resumeData') or {}
        structured_text = text_from_resume_data(structured_data) if structured_data else ""
        
        disk_text = ""
        full_disk_path = None
        if resume.get('file_path'):
            try:
                full_disk_path = safe_media_path(resume.get('file_path'))
            except PermissionError as e:
                print(f"Path traversal blocked in _generate_analysis: {e}")
                full_disk_path = None
            if full_disk_path and os.path.exists(full_disk_path):
                try:
                    disk_text = extract_resume_text(full_disk_path)
                except Exception as e:
                    print(f"Error reading disk resume file: {e}")
                    disk_text = ""

        # DO NOT DEPEND ON IMAGE-ONLY PDF TEXT EXTRACTION!
        # Prefer structured_text when Resume Builder supplied rich structured data
        # (even if jsPDF fallback produced partial text > 50 chars); otherwise use disk_text.
        if structured_text.strip() and (
            len(disk_text.strip()) <= 50
            or len(structured_text.strip()) >= len(disk_text.strip())
        ):
            resume_text = structured_text
        elif len(disk_text.strip()) > 50:
            resume_text = disk_text
        else:
            resume_text = disk_text or structured_text or ""

        # Extract structured info
        has_structured = bool(
            structured_data
            and (
                structured_data.get('education')
                or structured_data.get('experience')
                or structured_data.get('personal')
                or structured_data.get('skills')
                or structured_data.get('basics')
                or structured_data.get('work')
                or structured_data.get('projects')
            )
        )
        if has_structured:
            extracted_info = dict(structured_data)
            # Backfill missing personal fields (like candidate name) from disk_text if available
            if disk_text.strip():
                disk_extracted = extract_resume_information(disk_text)
                personal = dict(extracted_info.get("personal") or {})
                for k in ("fullName", "email", "phone", "address", "summary"):
                    if not personal.get(k) and disk_extracted.get("personal", {}).get(k):
                        personal[k] = disk_extracted["personal"][k]
                if personal:
                    extracted_info["personal"] = personal
        elif resume_text.strip():
            extracted_info = extract_resume_information(resume_text)
        else:
            extracted_info = {}

        # Extract skills
        resume_skills_dict = extract_skills(resume_text) if resume_text.strip() else {"skills": [], "categories": {}}
        if structured_data and isinstance(structured_data.get('skills'), list):
            for s in structured_data['skills']:
                s_name = s.get('name') if isinstance(s, dict) else str(s)
                if s_name and s_name.strip() and s_name.lower() not in [x.lower() for x in resume_skills_dict['skills']]:
                    resume_skills_dict['skills'].append(s_name.strip())

        # Determine best-fit role from taxonomy using actual resume skills
        matched_roles = match_roles_for_skills(resume_skills_dict.get('skills', []))
        top_role_data = matched_roles[0] if matched_roles else None
        best_role_key = top_role_data['role'] if top_role_data else None

        # Determine target job description:
        # If user provided a specific job_description, use it.
        # Otherwise, match resume skills against the job role taxonomy to find the candidate's
        # best-fit career role and construct the benchmark job description.
        target_jd = job_description.strip() if (job_description and job_description.strip()) else ""
        if not target_jd:
            if top_role_data:
                role_key = top_role_data['role']
                role_info = JOB_ROLE_TAXONOMY.get(role_key, {})
                role_title = role_key.replace('-', ' ').title()
                role_desc = role_info.get('description', '')
                req_skills = ", ".join(role_info.get('required_skills', []))
                pref_skills = ", ".join(role_info.get('preferred_skills', []))
                target_jd = (
                    f"Job Title: {role_title}\n\n"
                    f"Role Overview:\n{role_desc}\n\n"
                    f"Required Skills:\n{req_skills}\n\n"
                    f"Preferred Skills:\n{pref_skills}"
                )
            else:
                target_jd = (
                    "Job Title: Software Developer\n\n"
                    "Role Overview:\nBuilds, reviews, and maintains software applications.\n\n"
                    "Required Skills:\nPython, JavaScript, React, SQL, Git, REST API"
                )

        try:
            analysis_result = analyze_resume_with_job(
                resume_file_path=full_disk_path if len(disk_text.strip()) > 50 else None,
                job_description=target_jd,
                resume_text=resume_text
            )
            resume_analysis = analysis_result["resume_analysis"]
            career_insights = analysis_result["career_insights"]
            skill_gap = analysis_result["skill_gap_analysis"]
            job_analysis = analysis_result.get("job_analysis", {})
            matching_result = analysis_result.get("matching_result", {})
            learning_roadmap = analysis_result.get("learning_roadmap", {})
            quality_analysis = analysis_result.get("quality_analysis", {})

            if job_description and job_description.strip():
                score = career_insights.get("match_score", resume.get("atsScore") or 85)
            else:
                score = resume.get('atsScore') or calculate_resume_quality_score(resume_text, resume_skills_dict, extracted_info)

            # Enrich pipeline quality_analysis with full extracted_info
            from apps.core.ai.resume_quality_analyzer import generate_quality_report as _qr
            quality_analysis = _qr(
                resume_text=resume_text,
                extracted_info=extracted_info,
                skills_data=resume_skills_dict,
            )
        except Exception as e:
            print(f"AI Pipeline Error: {e}")
            return Response({"error": "Failed to analyze resume."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Build comprehensive actionable tips
        improvement_tips = []
        for issue in quality_analysis.get('quality_issues', []):
            if issue.get('priority') == 'High':
                improvement_tips.append(issue.get('description', issue.get('title')))
        for ms in quality_analysis.get('missing_sections', []):
            if ms.get('priority') == 'High':
                improvement_tips.append(ms.get('description', f"Missing {ms.get('label')} section."))
        for rec in career_insights.get('improvement_areas', []):
            rec_text = rec.get('recommendation') if isinstance(rec, dict) else str(rec)
            if rec_text and rec_text not in improvement_tips:
                improvement_tips.append(rec_text)
        if not improvement_tips:
            improvement_tips.append(
                "Tailor your resume against target job descriptions to identify role-specific keywords."
            )

        # Generate summary strictly from the actual resume content using AI/ML pipeline outputs
        if resume_text.strip() or extracted_info:
            summary_payload = generate_resume_summary(
                extracted_info=extracted_info,
                skills_data=resume_skills_dict,
                resume_text=resume_text,
                best_role=best_role_key,
            )
        else:
            edu_str, exp_str = self.get_user_details(request.user)
            summary_payload = {
                "name": request.user.name or "Not specified",
                "email": request.user.email or "Not specified",
                "phone": request.user.phone_number or "",
                "education": edu_str,
                "experience": exp_str,
                "projects": "Not specified",
                "projectTitles": [],
                "skills": [],
                "location": "",
                "professionalSummary": "",
            }

        analysis_data = {
            "score": score,
            "summary": summary_payload,
            "skills": resume_skills_dict.get("skills", []),
            "missingSkills": [s["skill"] if isinstance(s, dict) else s for s in skill_gap.get("missing_skills", [])],
            "strengths": career_insights.get("strengths", []),
            "weaknesses": [s["recommendation"] if isinstance(s, dict) else str(s) for s in career_insights.get("improvement_areas", [])],
            "improvementTips": improvement_tips,
            "resume_analysis": resume_analysis,
            "job_analysis": job_analysis,
            "matching_result": matching_result,
            "skill_gap_analysis": skill_gap,
            "career_insights": career_insights,
            "learning_roadmap": learning_roadmap,
            "extracted_info": extracted_info,
            "quality_analysis": quality_analysis,
        }

        db.resume_analyses.delete_many({'resume_id': resume_obj_id})
        analysis_doc = {
            'user_id': ObjectId(request.user.id),
            'resume_id': resume_obj_id,
            **analysis_data,
            'created_at': datetime.utcnow()
        }
        db.resume_analyses.insert_one(analysis_doc)
        return analysis_doc

    def get(self, request, resume_id):
        db = get_db()
        try:
            resume_obj_id = ObjectId(resume_id)
        except Exception:
            return Response({"error": "Invalid resume ID format."}, status=status.HTTP_400_BAD_REQUEST)
            
        # Security: verify ownership of resume
        resume = db.resumes.find_one({'_id': resume_obj_id})
        if not resume:
            return Response({"error": "Resume not found."}, status=status.HTTP_404_NOT_FOUND)
            
        if str(resume.get('user_id')) != request.user.id:
            return Response({"error": "Access Denied: Resume ownership mismatch."}, status=status.HTTP_403_FORBIDDEN)
            
        # Retrieve analysis results
        analysis = db.resume_analyses.find_one({'resume_id': resume_obj_id})
        if not analysis or not analysis.get('matching_result'):
            # Fallback to create analysis
            job_description = request.query_params.get("jobDescription", "")
            analysis = self._generate_analysis(request, resume, resume_obj_id, job_description)
            if isinstance(analysis, Response):
                return analysis

        # Back-fill quality_analysis for cached docs that pre-date this feature,
        # or for any cached doc where quality_analysis is empty / missing.
        existing_qa = analysis.get("quality_analysis") or {}
        if not existing_qa or existing_qa.get("overall_grade") in (None, "", "Insufficient Data"):
            try:
                from apps.core.ai.resume_quality_analyzer import generate_quality_report as _qr
                from apps.core.ai.skill_extractor import extract_skills as _es
                # Prefer cached resume_text, fall back to structured_data reconstruction
                cached_text = (analysis.get("resume_analysis") or {}).get("resume_text", "")
                if not cached_text:
                    structured_data = resume.get("resumeData") or {}
                    cached_text = text_from_resume_data(structured_data) if structured_data else ""
                    if not cached_text and resume.get("file_path"):
                        try:
                            full_path = safe_media_path(resume.get("file_path"))
                        except PermissionError:
                            full_path = None
                        if full_path and os.path.exists(full_path):
                            try:
                                cached_text = extract_resume_text(full_path)
                            except Exception:
                                cached_text = ""
                cached_extracted = analysis.get("extracted_info") or {}
                if not cached_extracted and cached_text.strip():
                    cached_extracted = extract_resume_information(cached_text)
                cached_skills = _es(cached_text) if cached_text.strip() else {"skills": [], "categories": {}}
                fresh_qa = _qr(
                    resume_text=cached_text,
                    extracted_info=cached_extracted,
                    skills_data=cached_skills,
                )
                # Patch the cached document in-place so the next GET is instant
                db.resume_analyses.update_one(
                    {"_id": analysis["_id"]},
                    {"$set": {"quality_analysis": fresh_qa}}
                )
                analysis["quality_analysis"] = fresh_qa
            except Exception as _e:
                print(f"[QualityAnalysis backfill] Error: {_e}")

        # Repair/back-fill summary for cached docs with missing/non-string professionalSummary
        existing_summary = analysis.get("summary") or {}
        prof_sum = existing_summary.get("professionalSummary") if isinstance(existing_summary, dict) else None
        needs_summary_refresh = (
            not isinstance(existing_summary, dict)
            or not isinstance(prof_sum, str)
            or not prof_sum.strip()
            or "projects" not in existing_summary
        )
        if needs_summary_refresh:
            try:
                from apps.core.ai.skill_extractor import extract_skills as _es
                cached_text = (analysis.get("resume_analysis") or {}).get("resume_text", "")
                structured_data = resume.get("resumeData") or {}
                if not cached_text:
                    cached_text = text_from_resume_data(structured_data) if structured_data else ""
                if not cached_text and resume.get("file_path"):
                    try:
                        full_path = safe_media_path(resume.get("file_path"))
                    except PermissionError:
                        full_path = None
                    if full_path and os.path.exists(full_path):
                        try:
                            cached_text = extract_resume_text(full_path)
                        except Exception:
                            cached_text = ""

                cached_extracted = analysis.get("extracted_info") or structured_data or {}
                if not cached_extracted and cached_text.strip():
                    cached_extracted = extract_resume_information(cached_text)
                elif cached_text.strip() and isinstance(cached_extracted, dict):
                    # If cached extracted_info missed fullName/sections, re-extract from text when no builder summary
                    if not (cached_extracted.get("personal") or {}).get("fullName"):
                        re_ext = extract_resume_information(cached_text)
                        if re_ext.get("personal", {}).get("fullName"):
                            cached_extracted = dict(cached_extracted)
                            cached_extracted["personal"] = {
                                **re_ext.get("personal", {}),
                                **(cached_extracted.get("personal") or {}),
                                "fullName": re_ext["personal"]["fullName"],
                            }

                cached_skills_list = analysis.get("skills", [])
                if isinstance(cached_skills_list, dict):
                    cached_skills_list = cached_skills_list.get("skills", [])
                if not cached_skills_list and cached_text.strip():
                    cached_skills_data = _es(cached_text)
                else:
                    cached_skills_data = {"skills": cached_skills_list, "categories": {}}

                if cached_text.strip() or cached_extracted:
                    matched_roles = match_roles_for_skills(cached_skills_data.get("skills", []))
                    best_role = matched_roles[0]["role"] if matched_roles else None
                    fresh_summary = generate_resume_summary(
                        extracted_info=cached_extracted,
                        skills_data=cached_skills_data,
                        resume_text=cached_text,
                        best_role=best_role,
                    )
                    db.resume_analyses.update_one(
                        {"_id": analysis["_id"]},
                        {"$set": {"summary": fresh_summary, "extracted_info": cached_extracted}}
                    )
                    analysis["summary"] = fresh_summary
                    analysis["extracted_info"] = cached_extracted
            except Exception as _e:
                print(f"[Summary backfill] Error: {_e}")

        skills = analysis.get('skills', [])
        if isinstance(skills, dict):
            skills = skills.get('skills', [])

        # Format response
        return Response({
            "id": str(analysis['_id']),
            "resumeId": str(analysis['resume_id']),
            "score": analysis.get('score'),
            "atsScore": analysis.get('score'),
            "summary": analysis.get('summary'),
            "skills": skills,
            "missingSkills": analysis.get('missingSkills'),
            "strengths": analysis.get('strengths'),
            "weaknesses": analysis.get('weaknesses'),
            "improvementTips": analysis.get('improvementTips'),
            "resume_analysis": analysis.get("resume_analysis"),
            "job_analysis": analysis.get("job_analysis"),
            "matching_result": analysis.get("matching_result"),
            "skill_gap_analysis": analysis.get("skill_gap_analysis"),
            "career_insights": analysis.get("career_insights"),
            "learning_roadmap": analysis.get("learning_roadmap"),
            "extracted_info": analysis.get("extracted_info", {}),
            "quality_analysis": analysis.get("quality_analysis", {}),
        }, status=status.HTTP_200_OK)

    def post(self, request, resume_id):
        # Trigger re-analysis
        db = get_db()
        try:
            resume_obj_id = ObjectId(resume_id)
        except Exception:
            return Response({"error": "Invalid resume ID."}, status=status.HTTP_400_BAD_REQUEST)
            
        resume = db.resumes.find_one({'_id': resume_obj_id})
        if not resume:
            return Response({"error": "Resume not found."}, status=status.HTTP_404_NOT_FOUND)
            
        if str(resume.get('user_id')) != request.user.id:
            return Response({"error": "Access Denied."}, status=status.HTTP_403_FORBIDDEN)
            
        # Delete old analysis if any
        db.resume_analyses.delete_many({'resume_id': resume_obj_id})
        
        # Generate fresh analysis
        job_description = request.data.get("jobDescription", "")
        analysis_doc = self._generate_analysis(request, resume, resume_obj_id, job_description)
        
        if isinstance(analysis_doc, Response):
            return analysis_doc
        
        skills = analysis_doc.get('skills', [])
        if isinstance(skills, dict):
            skills = skills.get('skills', [])

        return Response({
            "id": str(analysis_doc['_id']),
            "resumeId": str(analysis_doc['resume_id']),
            "score": analysis_doc.get('score'),
            "atsScore": analysis_doc.get('score'),
            "summary": analysis_doc.get('summary'),
            "skills": skills,
            "missingSkills": analysis_doc.get('missingSkills'),
            "strengths": analysis_doc.get('strengths'),
            "weaknesses": analysis_doc.get('weaknesses'),
            "improvementTips": analysis_doc.get('improvementTips'),
            "resume_analysis": analysis_doc.get("resume_analysis"),
            "job_analysis": analysis_doc.get("job_analysis"),
            "matching_result": analysis_doc.get("matching_result"),
            "skill_gap_analysis": analysis_doc.get("skill_gap_analysis"),
            "career_insights": analysis_doc.get("career_insights"),
            "learning_roadmap": analysis_doc.get("learning_roadmap"),
            "extracted_info": analysis_doc.get("extracted_info", {}),
            "quality_analysis": analysis_doc.get("quality_analysis", {}),
        }, status=status.HTTP_200_OK)


class SkillMatchView(APIView):
    """
    POST /api/skills/match
    GET /api/skills/match
    Calculates skills gap matching and stores/retrieves history.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = SkillMatchSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        job_description = serializer.validated_data['job_description']
        job_title = serializer.validated_data.get('job_title', 'Target Job')
        
        db = get_db()
        user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
        active_resume = user_doc.get('resume', {})
        resume_id = active_resume.get('id')
        
        # We need the user's resume text or file path
        resume_text = None
        if resume_id:
            resume = db.resumes.find_one({'_id': ObjectId(resume_id)})
            if resume and resume.get('resumeData'):
                resume_text = text_from_resume_data(resume.get('resumeData'))
            elif resume and resume.get('file_path'):
                full_disk = os.path.join(settings.MEDIA_ROOT, resume.get('file_path'))
                if os.path.exists(full_disk):
                    try:
                        resume_text = extract_resume_text(full_disk)
                    except Exception:
                        resume_text = None
                
        # If no resume text is found, fallback to user skills
        if not resume_text:
            user_skills = [s.get('name') if isinstance(s, dict) else str(s) for s in (request.user.skills or [])]
            resume_text = ", ".join(user_skills) if user_skills else "Software Engineer"
            
        # Run real AI pipeline
        from apps.core.ai.analysis_pipeline import analyze_resume_with_job
        try:
            analysis_result = analyze_resume_with_job(
                job_description=job_description,
                resume_text=resume_text
            )
            matching_result = analysis_result["matching_result"]
            career_insights = analysis_result["career_insights"]
            
            match_score = matching_result.get("final_match_score", 85)
            matched = [s.title() for s in matching_result.get("matched_skills", [])]
            missing = [s.title() for s in matching_result.get("missing_skills", [])]
            recommendations = [rec["recommendation"] for rec in career_insights.get("improvement_areas", [])]
            
            # If nothing returned, fallback gracefully
            if not matched and not missing:
                missing = ["Specific skills from job description"]
                recommendations = ["Consider adding more context to your resume."]
        except Exception as e:
            print(f"Error in real AI matching: {e}")
            match_score = 75
            matched = []
            missing = ["Error generating AI matches"]
            recommendations = ["Try uploading a more detailed resume."]

        # Save to database
        match_doc = {
            'user_id': ObjectId(request.user.id),
            'resume_id': ObjectId(resume_id) if resume_id else None,
            'job_title': job_title,
            'job_description': job_description,
            'match_score': match_score,
            'matched_skills': matched,
            'missing_skills': missing,
            'recommendations': recommendations,
            'created_at': datetime.utcnow()
        }
        db.matcher_history.insert_one(match_doc)
        
        return Response({
            "id": str(match_doc['_id']),
            "jobTitle": job_title,
            "matchScore": match_score,
            "matchedSkills": matched,
            "missingSkills": missing,
            "recommendations": recommendations,
            "createdAt": match_doc['created_at'].strftime('%Y-%m-%d %H:%M:%S')
        }, status=status.HTTP_201_CREATED)

    def get(self, request):
        db = get_db()
        cursor = db.matcher_history.find({'user_id': ObjectId(request.user.id)}).sort('created_at', -1)
        
        history = []
        for doc in cursor:
            history.append({
                "id": str(doc['_id']),
                "jobTitle": doc.get('job_title', 'Target Job'),
                "matchScore": doc.get('match_score', 85),
                "matchedSkills": doc.get('matched_skills', []),
                "missingSkills": doc.get('missing_skills', []),
                "recommendations": doc.get('recommendations', []),
                "createdAt": doc.get('created_at').strftime('%Y-%m-%d %H:%M:%S') if doc.get('created_at') else ''
            })
        return Response(history, status=status.HTTP_200_OK)


class RoadmapView(APIView):
    """
    GET /api/roadmap
    POST/PUT /api/roadmap
    Retrieves/initializes and updates roadmaps for user.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        db = get_db()
        roadmap = db.roadmaps.find_one({'user_id': ObjectId(request.user.id)})
        
        if not roadmap:
            # Determine role from profile
            user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
            role = user_doc.get('role', 'Software Engineer')
            
            # Use real AI data if available
            latest_analysis = db.resume_analyses.find_one({'user_id': ObjectId(request.user.id)}, sort=[('created_at', -1)])
            
            if latest_analysis and latest_analysis.get('learning_roadmap'):
                ai_roadmap = latest_analysis.get('learning_roadmap')
                roadmap_data = {
                    "title": ai_roadmap.get("roadmap_title", f"AI Learning Roadmap for {role}"),
                    "progress": 0,
                    "steps": [
                        {
                            "id": f"step-{i+1}",
                            "name": step.get("phase", f"Phase {i+1}"),
                            "status": "todo" if i > 0 else "in-progress",
                            "description": step.get("focus", ""),
                            "resources": "Online tutorials and courses",
                            "skills": step.get("skills_to_acquire", [])
                        }
                        for i, step in enumerate(ai_roadmap.get("phases", []))
                    ]
                }
            else:
                roadmap_data = get_demo_roadmap_data(role)
            
            roadmap_doc = {
                'user_id': ObjectId(request.user.id),
                **roadmap_data,
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }
            db.roadmaps.insert_one(roadmap_doc)
            roadmap = roadmap_doc
            
        return Response({
            "id": str(roadmap['_id']),
            "title": roadmap.get('title'),
            "progress": roadmap.get('progress', 0),
            "steps": roadmap.get('steps', []),
            "updatedAt": roadmap.get('updated_at', datetime.utcnow()).strftime('%Y-%m-%d %H:%M:%S')
        }, status=status.HTTP_200_OK)

    def put(self, request):
        # Also support POST/PUT updates
        serializer = RoadmapUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        db = get_db()
        roadmap = db.roadmaps.find_one({'user_id': ObjectId(request.user.id)})
        if not roadmap:
            return Response({"error": "Roadmap not initialized."}, status=status.HTTP_404_NOT_FOUND)
            
        update_data = {}
        if 'progress' in serializer.validated_data:
            update_data['progress'] = serializer.validated_data['progress']
        if 'steps' in serializer.validated_data:
            update_data['steps'] = serializer.validated_data['steps']
            
        if update_data:
            update_data['updated_at'] = datetime.utcnow()
            db.roadmaps.update_one({'_id': roadmap['_id']}, {'$set': update_data})
            roadmap = db.roadmaps.find_one({'_id': roadmap['_id']})
            
        return Response({
            "id": str(roadmap['_id']),
            "title": roadmap.get('title'),
            "progress": roadmap.get('progress', 0),
            "steps": roadmap.get('steps', []),
            "updatedAt": roadmap.get('updated_at').strftime('%Y-%m-%d %H:%M:%S')
        }, status=status.HTTP_200_OK)

    def post(self, request):
        return self.put(request)


class JobRecommendationsView(APIView):
    """
    GET /api/jobs/recommended

    Returns AI-powered job role recommendations derived from the user's
    actual extracted resume skills.

    Pipeline:
      1. Try to source skills from the user's latest resume analysis
         (skill_extractor output stored when the resume was analysed).
      2. Fall back to skills stored on the user's profile document.
      3. Run match_roles_for_skills() across the full job-role taxonomy.
      4. Return the top-N roles with compatibility score, explanation,
         matched skills, missing skills, domain and experience level.

    Results are always recalculated from live data — cached documents are
    invalidated whenever a newer resume analysis exists.
    """
    permission_classes = [IsAuthenticated]

    # Maximum number of roles returned per request
    _TOP_N = 6

    def get(self, request):
        from apps.core.ai.job_role_taxonomy import match_roles_for_skills

        db = get_db()

        # ------------------------------------------------------------------
        # Step 1: Resolve the candidate's skills
        # ------------------------------------------------------------------
        # Prefer skills extracted from the most recent resume analysis
        # because they are normalised by the skill taxonomy extractor and
        # more reliable than free-text profile entries.

        latest_analysis = db.resume_analyses.find_one(
            {'user_id': ObjectId(request.user.id)},
            sort=[('created_at', -1)]
        )

        candidate_skills = []
        source = "profile"

        if latest_analysis:
            # Primary path: resume_analysis.skills = {'skills': [...], 'categories': {...}}
            skills_data = latest_analysis.get('resume_analysis', {}).get('skills', {})
            if isinstance(skills_data, dict):
                candidate_skills = skills_data.get('skills', [])
            elif isinstance(skills_data, list):
                candidate_skills = skills_data

            # Secondary fallback: flat 'skills' key stored directly on the
            # analysis doc (populated when analysis runs without a job description)
            if not candidate_skills:
                flat_skills = latest_analysis.get('skills', [])
                if isinstance(flat_skills, list):
                    candidate_skills = [
                        s.get('name') if isinstance(s, dict) else str(s)
                        for s in flat_skills if s
                    ]

            if candidate_skills:
                source = "resume"

        # Final fallback: profile skills stored on the user document
        if not candidate_skills:
            profile_skills = request.user.skills or []
            candidate_skills = [
                s.get('name') if isinstance(s, dict) else str(s)
                for s in profile_skills
                if s
            ]

        # ------------------------------------------------------------------
        # Step 2: Check if a cached result is still fresh
        # (invalidate if a newer resume analysis appeared after caching)
        # ------------------------------------------------------------------
        cached = db.job_recommendations.find_one(
            {'user_id': ObjectId(request.user.id)}
        )
        cache_valid = False

        if cached and cached.get('source') == source:
            if source == "resume" and latest_analysis:
                analysis_ts = latest_analysis.get('created_at')
                cached_ts   = cached.get('created_at')
                # Cache valid if it was built AFTER the current latest analysis
                if cached_ts and analysis_ts and cached_ts >= analysis_ts:
                    cache_valid = True
            elif source == "profile":
                cache_valid = True   # Profile changes are infrequent; use cache

        if cache_valid:
            return Response(cached.get('jobs', []), status=status.HTTP_200_OK)

        # ------------------------------------------------------------------
        # Step 3: Run taxonomy matching
        # ------------------------------------------------------------------
        matched_roles = match_roles_for_skills(candidate_skills)

        # Keep only roles that have at least one matched required skill,
        # unless the candidate has zero skills (then show top roles anyway).
        if candidate_skills:
            filtered = [r for r in matched_roles if r['required_match_pct'] > 0]
            if not filtered:
                filtered = matched_roles
        else:
            filtered = matched_roles

        top_roles = filtered[:self._TOP_N]

        # ------------------------------------------------------------------
        # Step 4: Build response payload
        # ------------------------------------------------------------------
        COLORS = [
            'bg-blue-600', 'bg-purple-600', 'bg-emerald-600',
            'bg-rose-500',  'bg-orange-500', 'bg-teal-600',
        ]

        def _build_explanation(role_data, candidate_skills_set):
            """
            Generate a plain-language explanation for why this role was
            recommended based on matched vs missing required skills.
            """
            pct      = role_data['required_match_pct']
            matched  = role_data['matched_required']
            missing  = role_data['missing_required']
            bonus    = role_data['bonus_matches']

            if pct >= 80:
                strength = "Strong match"
            elif pct >= 50:
                strength = "Good match"
            elif pct >= 25:
                strength = "Partial match"
            else:
                strength = "Aspirational match"

            parts = [f"{strength} ({pct:.0f}% of required skills)."]

            if matched:
                parts.append(
                    f"You already have: {', '.join(matched[:5])}."
                )
            if missing:
                parts.append(
                    f"Key skills to add: {', '.join(missing[:4])}."
                )
            if bonus:
                parts.append(
                    f"Bonus: {', '.join(bonus[:3])} also align with this role."
                )
            if not candidate_skills_set:
                parts = [
                    "No resume skills detected. Upload your resume for a "
                    "personalised score. This role suits freshers learning "
                    f"{', '.join(role_data.get('missing_required', [])[:3])}."
                ]
            return " ".join(parts)

        candidate_set = {s.lower().strip() for s in candidate_skills}

        jobs = []
        for idx, role_data in enumerate(top_roles):
            role_key     = role_data['role']
            display_name = role_key.replace('-', ' ').title()

            jobs.append({
                "id":                   f"ai-role-{idx + 1}",
                "role":                 display_name,
                "title":                display_name,
                "domain":               role_data['domain'],
                "experience_level":     role_data['experience_level'],
                "description":          role_data['description'],
                "compatibility_score":  role_data['required_match_pct'],
                "matchScore":           role_data['required_match_pct'],
                "match":                role_data['required_match_pct'],
                "matched_skills":       role_data['matched_required'],
                "missing_skills":       role_data['missing_required'],
                "bonus_skills":         role_data['bonus_matches'],
                "explanation":          _build_explanation(role_data, candidate_set),
                "skills_source":        source,
                # UI display helpers
                "logo":                 display_name[0].upper(),
                "color":                COLORS[idx % len(COLORS)],
                "location":             "India (Hybrid / Remote)",
                "type":                 "Full-time",
                "link":                 "#",
            })

        # ------------------------------------------------------------------
        # Step 5: Persist and return
        # ------------------------------------------------------------------
        now = datetime.utcnow()
        db.job_recommendations.replace_one(
            {'user_id': ObjectId(request.user.id)},
            {
                'user_id':    ObjectId(request.user.id),
                'jobs':       jobs,
                'source':     source,
                'created_at': now,
            },
            upsert=True
        )

        return Response(jobs, status=status.HTTP_200_OK)



class CareerInsightsView(APIView):
    """
    GET /api/career-insights
    Retrieves or generates career insights (readiness score, salaries, timeline, trends).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        db = get_db()
        insights_doc = db.career_insights.find_one({'user_id': ObjectId(request.user.id)})
        
        if not insights_doc:
            user_doc = db.users.find_one({'_id': ObjectId(request.user.id)})
            active_resume = user_doc.get('resume', {})
            ats_score = active_resume.get('atsScore', 85) if active_resume else 80
            
            # Use real AI data if available
            latest_analysis = db.resume_analyses.find_one({'user_id': ObjectId(request.user.id)}, sort=[('created_at', -1)])
            
            if latest_analysis and latest_analysis.get('career_insights'):
                ai_insights = latest_analysis.get('career_insights')
                insights_data = {
                    "readinessScore": ai_insights.get("match_score", ats_score),
                    "salaryPrediction": {
                        "min": 450000,
                        "max": 850000,
                        "average": 650000,
                        "currency": "INR"
                    },
                    "timeline": [
                        {"milestone": "Resume Optimization", "date": "Completed", "description": "Profile parsed and ATS-optimized."}
                    ] + [
                        {"milestone": f"Improve {area.get('skill', 'Skill')}", "date": "Next 1-2 Months", "description": area.get("recommendation", "")}
                        for area in ai_insights.get("improvement_areas", [])[:3]
                    ],
                    "demandTrend": [
                        {"skill": s.get("skill", "Technology"), "demandLevel": "High"}
                        for s in latest_analysis.get("skill_gap_analysis", {}).get("missing_skills", [])[:4]
                    ]
                }
            else:
                insights_data = get_demo_insights_data(ats_score)
                
            insights_doc = {
                'user_id': ObjectId(request.user.id),
                **insights_data,
                'created_at': datetime.utcnow()
            }
            db.career_insights.insert_one(insights_doc)
            
        return Response({
            "id": str(insights_doc['_id']),
            "readinessScore": insights_doc.get('readinessScore'),
            "salaryPrediction": insights_doc.get('salaryPrediction'),
            "timeline": insights_doc.get('timeline'),
            "demandTrend": insights_doc.get('demandTrend')
        }, status=status.HTTP_200_OK)


class ResumeParseToBuilderView(APIView):
    """
    POST /api/resume/parse-to-builder
    Parses a resume for the Resume Builder without saving as active.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        serializer = ResumeUploadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        file_obj = serializer.validated_data['file']
        
        # Save file to a temporary location to process it
        os.makedirs(os.path.join(settings.MEDIA_ROOT, 'temp_resumes'), exist_ok=True)
        timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
        file_name = f"temp_{timestamp}_{file_obj.name}"
        file_path = os.path.join('temp_resumes', file_name)
        file_obj.seek(0)
        saved_path = default_storage.save(file_path, ContentFile(file_obj.read()))

        try:
            full_disk_path = safe_media_path(saved_path)
        except PermissionError:
            default_storage.delete(saved_path)
            return Response({"error": "Invalid file path."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            raw_text = extract_resume_text(full_disk_path)
            structured_data = extract_resume_information(raw_text)
            from apps.core.ai.skill_extractor import extract_skills
            skills_found = extract_skills(raw_text).get("skills", [])
            existing_skill_names = [
                s.get("name", "").lower() if isinstance(s, dict) else str(s).lower()
                for s in structured_data.get("skills", [])
            ]
            for sf in skills_found:
                if sf and sf.lower() not in existing_skill_names:
                    structured_data.setdefault("skills", []).append(sf.title())
                    existing_skill_names.append(sf.lower())

            # Enforce that all skills in structured_data are pure strings for the frontend builder
            structured_data["skills"] = [
                (s.get("name") if isinstance(s, dict) else str(s)).strip()
                for s in structured_data.get("skills", [])
                if (s.get("name") if isinstance(s, dict) else str(s)).strip()
            ]
        except Exception as e:
            structured_data = {}
            print(f"Extraction error: {e}")
        finally:
            # Always clean up the temp file
            if default_storage.exists(saved_path):
                default_storage.delete(saved_path)

        return Response({"resumeData": structured_data}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Interview Questions View
# POST /api/interview-questions
# Body: { job_role?: str, job_description?: str }
# Generates dynamic technical interview questions based on the user's
# actual resume skills and the selected target role or job description.
# ---------------------------------------------------------------------------

class InterviewQuestionsView(APIView):
    """
    POST /api/interview-questions
    Accepts an optional job_role (taxonomy key) and/or job_description.
    Reads the user's real resume skills from DB, runs the matching
    pipeline to derive matched/missing skills, then generates
    Beginner / Intermediate / Advanced questions via the AI engine.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def get(self, request):
        """Return the list of available job roles from the taxonomy."""
        roles = [
            {"key": key, "label": key.title()}
            for key in sorted(JOB_ROLE_TAXONOMY.keys())
        ]
        return Response({"roles": roles}, status=status.HTTP_200_OK)

    def post(self, request):
        job_role        = (request.data.get("job_role") or "").strip()
        job_description = (request.data.get("job_description") or "").strip()

        if not job_role and not job_description:
            return Response(
                {"error": "Provide at least one of 'job_role' or 'job_description'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        db = get_db()
        user_doc     = db.users.find_one({"_id": ObjectId(request.user.id)})
        active_resume = user_doc.get("resume", {}) if user_doc else {}
        resume_id    = active_resume.get("id")

        # ------------------------------------------------------------------
        # 1. Build resume text (same pattern as SkillMatchView)
        # ------------------------------------------------------------------
        resume_text = None
        if resume_id:
            resume = db.resumes.find_one({"_id": ObjectId(resume_id)})
            if resume and resume.get("resumeData"):
                resume_text = text_from_resume_data(resume.get("resumeData"))
            elif resume and resume.get("file_path"):
                full_disk = os.path.join(settings.MEDIA_ROOT, resume.get("file_path"))
                if os.path.exists(full_disk):
                    try:
                        resume_text = extract_resume_text(full_disk)
                    except Exception:
                        resume_text = None

        # Fallback to user profile skills when no resume text is available
        if not resume_text:
            user_skills = [
                s.get("name") if isinstance(s, dict) else str(s)
                for s in (user_doc.get("skills") or [] if user_doc else [])
            ]
            resume_text = ", ".join(user_skills) if user_skills else "Software Engineer"

        # ------------------------------------------------------------------
        # 2. Build a job description string to run against the AI pipeline
        # ------------------------------------------------------------------
        role_name = job_role or "Software Engineer"
        if job_role and job_role in JOB_ROLE_TAXONOMY:
            role_data = JOB_ROLE_TAXONOMY[job_role]
            # Enrich the description with taxonomy skills so the matcher
            # has richer signal even if the user typed no JD.
            jd_for_pipeline = (
                job_description
                or (
                    role_data.get("description", "")
                    + " Required skills: "
                    + ", ".join(role_data.get("required_skills", []))
                    + ". Preferred skills: "
                    + ", ".join(role_data.get("preferred_skills", []))
                )
            )
        else:
            jd_for_pipeline = job_description or role_name

        # ------------------------------------------------------------------
        # 3. Run the AI analysis pipeline to get matched / missing skills
        # ------------------------------------------------------------------
        try:
            from apps.core.ai.analysis_pipeline import analyze_resume_with_job
            analysis = analyze_resume_with_job(
                job_description=jd_for_pipeline,
                resume_text=resume_text,
            )
            matching = analysis.get("matching_result", {})
            resume_skills_raw = analysis.get("resume_analysis", {}).get("skills", {})
            resume_skills  = resume_skills_raw.get("skills", [])
            matched_skills = matching.get("matched_skills", [])
            missing_skills = matching.get("missing_skills", [])
        except Exception as exc:
            print(f"[InterviewQuestionsView] pipeline error: {exc}")
            # Graceful fallback: use user profile skills only
            from apps.core.ai.skill_extractor import extract_skills
            skills_data   = extract_skills(resume_text)
            resume_skills = skills_data.get("skills", [])
            matched_skills = resume_skills
            missing_skills = []

        # ------------------------------------------------------------------
        # 4. Generate technical interview questions
        # ------------------------------------------------------------------
        result = generate_interview_questions(
            resume_skills  = resume_skills,
            role_name      = role_name,
            matched_skills = matched_skills,
            missing_skills = missing_skills,
            questions_per_level = 4,
        )

        # ------------------------------------------------------------------
        # 5. Load structured resume data for HR question personalisation
        # ------------------------------------------------------------------
        resume_data_struct = {}
        if resume_id:
            resume_doc = db.resumes.find_one({"_id": ObjectId(resume_id)})
            if resume_doc and resume_doc.get("resumeData"):
                resume_data_struct = resume_doc["resumeData"]

        personal   = resume_data_struct.get("personal",   {})
        projects   = resume_data_struct.get("projects",   [])
        education  = resume_data_struct.get("education",  [])
        experience = resume_data_struct.get("experience", [])

        # ------------------------------------------------------------------
        # 6. Generate HR & behavioral questions
        # ------------------------------------------------------------------
        try:
            hr_result = generate_hr_questions(
                role_name             = role_name,
                personal              = personal,
                projects              = projects,
                education             = education,
                experience            = experience,
                matched_skills        = matched_skills,
                questions_per_category = 2,
            )
        except Exception as exc:
            print(f"[InterviewQuestionsView] HR engine error: {exc}")
            hr_result = {"questions": [], "total": 0, "resume_context": {}}

        # Merge HR data into the technical result
        result["hr_behavioral"]    = hr_result.get("questions", [])
        result["resume_context"]   = hr_result.get("resume_context", {})
        result["summary"]["total_questions"] += hr_result.get("total", 0)

        return Response(result, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Bullet Improve View
# POST /api/resume/improve-bullets
# Body: { "bullets": ["Responsible for building the API", ...] }
# Returns improvement suggestions for each bullet.
# Never invents content — only rewrites using the actual text.
# ---------------------------------------------------------------------------

class BulletImproveView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request):
        bullets = request.data.get("bullets", [])

        if not isinstance(bullets, list):
            return Response(
                {"error": "'bullets' must be a list of strings."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Cap at 20 bullets to avoid abuse
        bullets = [str(b).strip() for b in bullets if b and str(b).strip()][:20]

        results = [improve_single_bullet(b) for b in bullets]

        return Response({"results": results}, status=status.HTTP_200_OK)


class HealthCheckView(APIView):
    """
    GET /api/health/
    Verifies backend API availability and MongoDB connectivity.
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request):
        if check_db_connection(force=True):
            return Response(
                {"status": "ok", "database": "connected"},
                status=status.HTTP_200_OK,
            )
        return Response(
            {
                "status": "degraded",
                "database": "disconnected",
                "error": "Database service is temporarily unavailable. Please ensure MongoDB is running.",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
