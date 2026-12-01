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
from docx import Document

def test_resume_workflows():
    print("=== STARTING COMPLETE WORKFLOW INTEGRATION TESTS ===")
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

    # Clean up existing test data
    db.resumes.delete_many({"user_id": test_user_id})
    db.resume_analyses.delete_many({"user_id": test_user_id})
    db.users.update_one({"_id": test_user_id}, {"$set": {"resume": {}}})

    sample_pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Title (Flow Test Resume) >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"

    # =========================================================================
    # WORKFLOW A: Upload PDF -> Live Resume Builder -> Analyze -> Resume Analysis
    # =========================================================================
    print("\n--- WORKFLOW A: Upload PDF -> Live Resume Builder -> Analyze -> Resume Analysis ---")
    
    # Step A1: User uploads PDF on Resume Upload page -> calls /api/resume/parse-to-builder
    pdf_upload = SimpleUploadedFile("sample_candidate_resume.pdf", sample_pdf_content, content_type="application/pdf")
    parse_a_resp = client.post("/api/resume/parse-to-builder", {"file": pdf_upload}, format="multipart")
    print(f"A1. POST /api/resume/parse-to-builder (PDF) status: {parse_a_resp.status_code}")
    assert parse_a_resp.status_code == 200, f"parse-to-builder failed: {parse_a_resp.data}"
    imported_data_a = parse_a_resp.data.get("resumeData", {})
    assert isinstance(imported_data_a, dict), "resumeData must be a dict"
    print("    Imported resumeData fields:", list(imported_data_a.keys()))

    # Step A2: Builder has the imported resume data, user clicks "Analyze"
    # Live Resume Builder converts current resume to PDF blob and saves + triggers AI analysis
    builder_resume_data_a = {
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

    pdf_file_a = SimpleUploadedFile("resume.pdf", sample_pdf_content, content_type="application/pdf")
    save_a_payload = {
        "file": pdf_file_a,
        "resumeData": json.dumps(builder_resume_data_a)
    }
    save_a_resp = client.post("/api/resume/upload", save_a_payload, format="multipart")
    print(f"A2. POST /api/resume/upload (Builder saving) status: {save_a_resp.status_code}")
    assert save_a_resp.status_code == 201
    saved_resume_a = save_a_resp.data.get("resume", {})
    resume_a_id = saved_resume_a.get("id")
    assert resume_a_id, "No resume ID returned from save"

    # Step A3: AI Analysis Pipeline Execution (POST /api/analysis/<resume_id>)
    analysis_a_resp = client.post(f"/api/analysis/{resume_a_id}", {}, format="json")
    print(f"A3. POST /api/analysis/{resume_a_id} status: {analysis_a_resp.status_code}")
    assert analysis_a_resp.status_code == 200
    analysis_a = analysis_a_resp.data

    # Step A4: Resume Analysis page retrieves results (GET /api/analysis/<resume_id>)
    get_a_resp = client.get(f"/api/analysis/{resume_a_id}")
    print(f"A4. GET /api/analysis/{resume_a_id} status: {get_a_resp.status_code}")
    assert get_a_resp.status_code == 200
    get_a_data = get_a_resp.data
    assert get_a_data.get("score") > 0, "ATS score must be > 0"
    assert get_a_data.get("summary", {}).get("name") == "Meera Thakkar"
    assert isinstance(get_a_data.get("summary", {}).get("professionalSummary"), str)
    assert "Meera Thakkar" in get_a_data.get("summary", {}).get("professionalSummary", "")
    assert "Skillora AI Platform" in get_a_data.get("summary", {}).get("professionalSummary", "")
    assert get_a_data.get("matching_result") is not None
    assert len(get_a_data.get("skills", [])) >= 5
    assert len(get_a_data.get("strengths", [])) > 0
    assert len(get_a_data.get("improvementTips", [])) > 0
    assert get_a_data.get("learning_roadmap", {}).get("total_skills_to_learn", 0) > 0
    print("    Workflow A verified: All sections populated with genuine AI analysis!")

    # =========================================================================
    # WORKFLOW B: Upload DOCX -> Live Resume Builder -> Save & Analyze -> Results
    # =========================================================================
    print("\n--- WORKFLOW B: Upload DOCX -> Live Resume Builder -> Save & Analyze -> Results ---")

    # Generate genuine DOCX file
    doc = Document()
    doc.add_heading("Alex Rivera", 0)
    doc.add_paragraph("alex.rivera@example.com | +1 555-123-4567 | San Francisco, CA")
    doc.add_heading("Professional Summary", level=1)
    doc.add_paragraph("Full Stack Software Engineer with deep expertise in Python, React, Docker, and PostgreSQL.")
    doc.add_heading("Skills", level=1)
    doc.add_paragraph("Python, Django, React, JavaScript, TypeScript, Docker, SQL, Git, AWS, REST API")
    doc.add_heading("Experience", level=1)
    doc.add_paragraph("Senior Backend Engineer at CloudTech Inc. Engineered distributed microservices and RESTful APIs.")
    doc.add_heading("Education", level=1)
    doc.add_paragraph("B.S. in Computer Science from University of California, Berkeley, 2023.")
    docx_io = BytesIO()
    doc.save(docx_io)
    docx_bytes = docx_io.getvalue()

    # Step B1: Upload DOCX to parse-to-builder
    docx_upload = SimpleUploadedFile("alex_rivera_resume.docx", docx_bytes, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    parse_b_resp = client.post("/api/resume/parse-to-builder", {"file": docx_upload}, format="multipart")
    print(f"B1. POST /api/resume/parse-to-builder (DOCX) status: {parse_b_resp.status_code}")
    assert parse_b_resp.status_code == 200, f"parse-to-builder DOCX failed: {parse_b_resp.data}"
    imported_data_b = parse_b_resp.data.get("resumeData", {})
    print("    Imported DOCX skills:", [s.get('name') if isinstance(s, dict) else s for s in imported_data_b.get("skills", [])])

    # Step B2: User reviews in Live Resume Builder and clicks "Save & Analyze"
    pdf_file_b = SimpleUploadedFile("alex_resume.pdf", sample_pdf_content, content_type="application/pdf")
    save_b_payload = {
        "file": pdf_file_b,
        "resumeData": json.dumps(imported_data_b)
    }
    save_b_resp = client.post("/api/resume/upload", save_b_payload, format="multipart")
    print(f"B2. POST /api/resume/upload status: {save_b_resp.status_code}")
    assert save_b_resp.status_code == 200 or save_b_resp.status_code == 201
    resume_b_id = save_b_resp.data.get("resume", {}).get("id")

    # Step B3: Trigger AI analysis
    analysis_b_resp = client.post(f"/api/analysis/{resume_b_id}", {}, format="json")
    print(f"B3. POST /api/analysis/{resume_b_id} status: {analysis_b_resp.status_code}")
    assert analysis_b_resp.status_code == 200
    analysis_b = analysis_b_resp.data
    assert analysis_b.get("matching_result") is not None
    assert analysis_b.get("quality_analysis") is not None
    assert analysis_b.get("summary", {}).get("name") == "Alex Rivera"
    assert isinstance(analysis_b.get("summary", {}).get("professionalSummary"), str)
    assert "Alex Rivera" in analysis_b.get("summary", {}).get("professionalSummary", "")
    print(f"    Workflow B verified: ATS Score {analysis_b.get('score')}%, Skills: {len(analysis_b.get('skills', []))}")

    # =========================================================================
    # WORKFLOW C: Create/edit resume in Live Resume Builder -> Save & Analyze -> Results
    # =========================================================================
    print("\n--- WORKFLOW C: Create/edit resume in Live Resume Builder -> Save & Analyze -> Results ---")

    # User modifies skills, adds cloud technologies in the builder
    updated_builder_data = dict(imported_data_b)
    updated_builder_data["skills"] = [
        {"name": "Python"},
        {"name": "Django"},
        {"name": "React"},
        {"name": "TypeScript"},
        {"name": "Docker"},
        {"name": "Kubernetes"},
        {"name": "AWS"},
        {"name": "PostgreSQL"},
        {"name": "GraphQL"},
        {"name": "Redis"}
    ]

    # Step C1: Save & Analyze from Builder updates the resume (PUT /api/resume/<id>)
    pdf_file_c = SimpleUploadedFile("alex_resume_v2.pdf", sample_pdf_content, content_type="application/pdf")
    update_c_payload = {
        "file": pdf_file_c,
        "resumeData": json.dumps(updated_builder_data)
    }
    update_c_resp = client.put(f"/api/resume/{resume_b_id}", update_c_payload, format="multipart")
    print(f"C1. PUT /api/resume/{resume_b_id} status: {update_c_resp.status_code}")
    assert update_c_resp.status_code == 200

    # Step C2: Trigger analysis on updated resume
    analysis_c_resp = client.post(f"/api/analysis/{resume_b_id}", {}, format="json")
    print(f"C2. POST /api/analysis/{resume_b_id} status: {analysis_c_resp.status_code}")
    assert analysis_c_resp.status_code == 200
    analysis_c = analysis_c_resp.data
    c_skills = [s.lower() for s in analysis_c.get("skills", [])]
    assert "kubernetes" in c_skills or "docker" in c_skills, "Newly added skills must appear in AI analysis"

    # Step C3: Retrieve on Resume Analysis page (GET /api/analysis/<id>)
    get_c_resp = client.get(f"/api/analysis/{resume_b_id}")
    print(f"C3. GET /api/analysis/{resume_b_id} status: {get_c_resp.status_code}")
    assert get_c_resp.status_code == 200
    print("    Workflow C verified: Updated resume content analyzed and displayed successfully!")

    print("\n=== ALL 3 WORKFLOW INTEGRATION TESTS PASSED SUCCESSFULLY! ===")

if __name__ == '__main__':
    test_resume_workflows()
