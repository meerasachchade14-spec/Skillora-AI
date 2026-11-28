import os
import sys
import json
from io import BytesIO

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from django.conf import settings
if 'testserver' not in settings.ALLOWED_HOSTS:
    settings.ALLOWED_HOSTS.append('testserver')

from bson import ObjectId
from rest_framework.test import APIClient
from django.core.files.uploadedfile import SimpleUploadedFile
from config.db import get_db

def test_resume_workflows():
    print("=== STARTING WORKFLOW INTEGRATION TESTS ===")
    client = APIClient()
    db = get_db()

    # Find or create a test user
    test_user_doc = db.users.find_one({"email": "test.resume.flow@example.com"})
    if not test_user_doc:
        test_user_id = db.users.insert_one({
            "name": "Flow Tester",
            "email": "test.resume.flow@example.com",
            "password": "hashed_secret_password",
            "role": "Student",
            "skills": [{"name": "Python"}, {"name": "JavaScript"}],
            "resume": {}
        }).inserted_id
        test_user_doc = db.users.find_one({"_id": test_user_id})
    else:
        test_user_id = test_user_doc["_id"]

    # Mock authenticated user on client
    from apps.authentication.models import MongoUser
    auth_user = MongoUser(test_user_doc)
    client.force_authenticate(user=auth_user)

    # Clean up any existing resumes/analyses for this test user
    db.resumes.delete_many({"user_id": test_user_id})
    db.resume_analyses.delete_many({"user_id": test_user_id})
    db.users.update_one({"_id": test_user_id}, {"$set": {"resume": {}}})

    print("\n--- TEST WORKFLOW 1: Upload Resume -> Parse to Builder -> Save & Analyze -> Resume Analysis Results ---")
    
    # Step 1: Parse to Builder (simulating user dropping a resume file on Resume Upload page)
    # Using existing test.docx or a sample PDF
    sample_pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Title (Flow Test Resume) >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
    pdf_upload = SimpleUploadedFile("my_uploaded_resume.pdf", sample_pdf_content, content_type="application/pdf")

    parse_resp = client.post("/api/resume/parse-to-builder", {"file": pdf_upload}, format="multipart")
    print(f"1. POST /api/resume/parse-to-builder status: {parse_resp.status_code}")
    assert parse_resp.status_code == 200, f"parse-to-builder failed: {parse_resp.data}"
    parsed_data = parse_resp.data.get("resumeData", {})
    print("   Parsed resumeData keys:", list(parsed_data.keys()))

    # Step 2: Live Resume Builder now has imported data (or edited data)
    builder_resume_data = {
        "personal": {
            "fullName": "Meera Thakkar",
            "email": "test.resume.flow@example.com",
            "phone": "+91 9876543210",
            "address": "Ahmedabad, India",
            "summary": "Passionate Software Engineer skilled in Python, Django, React, and MongoDB."
        },
        "education": [
            {
                "degree": "B.E. Computer Engineering",
                "college": "LDRP Institute of Technology and Research",
                "year": "2025",
                "cgpa": "8.8"
            }
        ],
        "experience": [
            {
                "role": "Frontend Developer Intern",
                "company": "Tech Innovators",
                "duration": "Jan 2024 - Jun 2024",
                "description": "Developed dynamic responsive web interfaces using React.js, Tailwind CSS, and RESTful APIs."
            }
        ],
        "projects": [
            {
                "title": "Skillora AI Platform",
                "technologies": "React, Django, MongoDB, Tailwind CSS",
                "description": "Engineered an AI-powered resume builder, quality analyzer, and ATS matcher."
            }
        ],
        "skills": [
            {"name": "Python"},
            {"name": "Django"},
            {"name": "React"},
            {"name": "JavaScript"},
            {"name": "MongoDB"},
            {"name": "SQL"},
            {"name": "Git"},
            {"name": "REST API"}
        ]
    }

    # Step 3: Save & Analyze from Builder
    # The builder sends generated PDF and structured JSON
    pdf_file = SimpleUploadedFile("resume.pdf", sample_pdf_content, content_type="application/pdf")
    save_payload = {
        "file": pdf_file,
        "resumeData": json.dumps(builder_resume_data)
    }
    save_resp = client.post("/api/resume/upload", save_payload, format="multipart")
    print(f"2. POST /api/resume/upload status: {save_resp.status_code}")
    assert save_resp.status_code == 201, f"Resume save failed: {save_resp.data}"
    
    saved_resume = save_resp.data.get("resume", {})
    resume_id = saved_resume.get("id")
    assert resume_id, "No resume ID returned from save"
    print(f"   Saved Resume ID: {resume_id}, ATS Score: {saved_resume.get('atsScore')}")

    # Verify user profile in MongoDB now has active resume with correct ID
    updated_user = db.users.find_one({"_id": test_user_id})
    user_resume = updated_user.get("resume", {})
    assert str(user_resume.get("id")) == str(resume_id), f"User active resume not synced: {user_resume}"
    print(f"   User active resume synced in DB: {user_resume.get('filename')} (ID: {user_resume.get('id')})")

    # Step 4: AI Analysis Pipeline Execution (POST /api/analysis/<resume_id>)
    analysis_post_resp = client.post(f"/api/analysis/{resume_id}", {}, format="json")
    print(f"3. POST /api/analysis/{resume_id} status: {analysis_post_resp.status_code}")
    assert analysis_post_resp.status_code == 200, f"Analysis trigger failed: {analysis_post_resp.data}"
    
    analysis_data = analysis_post_resp.data
    print(f"   Analysis ATS/Match Score: {analysis_data.get('score')}")
    print(f"   Skills Extracted: {analysis_data.get('skills')}")
    print(f"   Matching Result (TF-IDF, Semantic, Skill): {analysis_data.get('matching_result')}")
    print(f"   Missing Skills: {analysis_data.get('missingSkills')}")
    print(f"   Career Insights Strengths: {len(analysis_data.get('strengths', []))} items")
    print(f"   Improvement Tips: {len(analysis_data.get('improvementTips', []))} items")
    print(f"   Quality Analysis Grade: {analysis_data.get('quality_analysis', {}).get('overall_grade')}")
    roadmap_skills_count = analysis_data.get('learning_roadmap', {}).get('total_skills_to_learn', 0)
    print(f"   Learning Roadmap: {roadmap_skills_count} recommended learning milestones")

    # Assert genuine AI analysis results
    assert analysis_data.get("matching_result") is not None, "matching_result should not be None"
    assert analysis_data.get("matching_result", {}).get("final_match_score", 0) > 0, "final_match_score must be > 0"
    assert analysis_data.get("learning_roadmap") is not None, "learning_roadmap should be generated"
    assert roadmap_skills_count > 0, "Learning roadmap should have recommended milestones"
    assert analysis_data.get("quality_analysis") is not None, "quality_analysis should be generated"
    assert len(analysis_data.get("skills", [])) >= 5, "Skills should be properly extracted"

    # Step 5: Resume Analysis Page Retrieval (GET /api/analysis/<resume_id>)
    analysis_get_resp = client.get(f"/api/analysis/{resume_id}")
    print(f"4. GET /api/analysis/{resume_id} status: {analysis_get_resp.status_code}")
    assert analysis_get_resp.status_code == 200, f"Analysis get failed: {analysis_get_resp.data}"
    get_data = analysis_get_resp.data
    assert get_data.get("matching_result") is not None, "Cached matching_result should not be None"
    assert get_data.get("score") == analysis_data.get("score"), "Cached score mismatch"
    print("   GET verification passed. All sections populated.")

    print("\n--- TEST WORKFLOW 2: Live Resume Builder -> Edit & Update -> Save & Analyze -> Results ---")
    
    # User edits resume in builder (adds new skills, updates role)
    builder_resume_data["skills"].append({"name": "Docker"})
    builder_resume_data["skills"].append({"name": "AWS"})
    
    pdf_file_updated = SimpleUploadedFile("resume_v2.pdf", sample_pdf_content, content_type="application/pdf")
    update_payload = {
        "file": pdf_file_updated,
        "resumeData": json.dumps(builder_resume_data)
    }
    update_resp = client.put(f"/api/resume/{resume_id}", update_payload, format="multipart")
    print(f"1. PUT /api/resume/{resume_id} status: {update_resp.status_code}")
    assert update_resp.status_code == 200, f"Resume update failed: {update_resp.data}"

    # Verify user profile still has the resume ID
    updated_user_v2 = db.users.find_one({"_id": test_user_id})
    assert str(updated_user_v2.get("resume", {}).get("id")) == str(resume_id), "Resume ID missing after update"
    print(f"   User active resume verified after update: {updated_user_v2.get('resume')}")

    # Re-run analysis for updated resume
    analysis_repost_resp = client.post(f"/api/analysis/{resume_id}", {}, format="json")
    print(f"2. POST /api/analysis/{resume_id} status: {analysis_repost_resp.status_code}")
    assert analysis_repost_resp.status_code == 200
    updated_analysis = analysis_repost_resp.data
    assert "docker" in [s.lower() for s in updated_analysis.get("skills", [])], "Docker should be in updated skills"
    print(f"   Updated Analysis Skills: {updated_analysis.get('skills')}")
    print(f"   Updated Score: {updated_analysis.get('score')}")

    print("\n=== ALL WORKFLOW INTEGRATION TESTS PASSED SUCCESSFULLY! ===")

if __name__ == '__main__':
    test_resume_workflows()
