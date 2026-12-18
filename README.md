# Skillora AI - AI-Powered Resume Intelligence & Career Guidance Platform

---

## Project Information

| Detail | Description |
|---|---|
| Project Name | Skillora AI |
| Project Type | AI-Based Web Application |
| Academic Level | 7th Semester |
| Course | B.E. Computer Engineering |
| Institute | LDRP Institute of Technology and Research |
| University | Kadi Sarva Vishwavidyalaya (KSV) |
| Academic Project | 7th Semester Group Project |

---

## Project Overview

Skillora AI is an AI-powered resume intelligence and career guidance platform that helps students and job seekers build resumes, analyze skills, identify skill gaps, and explore career opportunities using NLP and Machine Learning.

---

## Features

- **Secure Authentication** – Registration, OTP verification, login, password reset, and JWT-based authentication.
- **Resume Management** – Upload, parse, edit, save, and download resumes with Resume History.
- **Live Resume Preview** - It shows the live resume preview during entering details.
- **AI Resume Analysis** – Resume analysis, ATS scoring, and quality improvement suggestions.
- **Job Matching** – Compare resumes with job descriptions and evaluate compatibility.
- **Skill Gap Analysis** – Identify matched and missing skills based on job requirements.
- **Career Insights** – Career-related insights and guidance through the user dashboard.
- **Job Role Recommendations** – Explore relevant job roles based on extracted skills.
- **Learning Roadmap** – Get structured learning guidance to improve relevant skills.
- **Interview Preparation** – Technical and HR interview preparation material.
- **User Dashboard** – Centralized access to resume activity and career features.
- **Admin Dashboard** – Administrative features and user management.
- **User-Specific Data Management** – Store resumes and related information in MongoDB.

---

## Technology Stack

| Layer | Technology |
|-------|------------|
| Front-end | React 19, Vite, Tailwind CSS v4, React Router |
| Back-end | Python 3.10+, Django 4.x, Django REST Framework |
| Database | MongoDB (accessed via `pymongo` in `config/db.py`) |
| AI/ML | Sentence Transformers, spaCy, PyTorch, Scikit-learn |
| NLP & Semantic AI | `all-MiniLM-L6-v2`, TF-IDF |
| Document Processing | PDF/DOCX parsing, python-docx, PDF processing libraries |
| Dev Tools | VS Code, PowerShell, Cypress (E2E), PyTest (`APITestCase`) |
| Other Tools | Git, GitHub, Antigravity |

---

## AI/ML Models & Techniques

Skillora AI integrates the pretrained **Sentence Transformer (`all-MiniLM-L6-v2`)**, spaCy, and Scikit-learn TF-IDF with a custom hybrid matching engine to analyze resume content, compare job descriptions, and identify skill gaps.

---

## AI/ML Workflow

- Step-1. **Resume Parsing** – Extract text from PDF/DOCX files.
- Step-2. **Text Processing** – Clean and preprocess content using NLP.
- Step-3. **Skill Extraction** – Identify relevant skills using spaCy and custom matching logic.
- Step-4. **Semantic Analysis** – Generate embeddings using Sentence Transformers.
- Step-5. **Resume Matching** – Apply TF-IDF, semantic similarity, and skill matching.
- Step-6. **Career Guidance** – Generate compatibility insights, skill gaps, and learning recommendations.

---

## System Architecture

```text
+--------------------+        +-------------------+        +-------------------+
|   Front-end (Vite) | <---> |  Django REST API  | <---> |     MongoDB       |
|  React + Tailwind  |        |  JWT Auth, Views  |        |   collections:   |
+--------------------+        +-------------------+        |  users, resumes, |
                                                          |  analyses,       |
                                                          |  recommendations |
                                                          +-------------------+
```

- The front-end communicates with the backend API (development uses `http://localhost:8000`).
- The API layer handles authentication, file processing, AI inference, and data management.
- AI models are reused across requests where supported by the implementation.

---

## Folder Structure

```text
Skillora-AI/
├─ backend/                     # Django project
│  ├─ apps/
│  │  ├─ authentication/        # auth, OTP, bug-report
│  │  ├─ resume/                # upload, builder, history
│  │  ├─ analysis/              # AI analysis endpoints
│  │  ├─ jobs/                  # role recommendations
│  │  ├─ learning/              # learning roadmap
│  │  └─ interview/             # interview prep
│  ├─ config/
│  │   └─ db.py                 # MongoDB connection
│  ├─ manage.py
│  └─ requirements.txt
├─ frontend/                    # React/Vite source
│  ├─ src/
│  │  ├─ components/            # UI components (buttons, cards...)
│  │  ├─ pages/                 # Each page (Login, Dashboard, ...)
│  │  └─ api/                   # Wrapper around REST calls
│  ├─ public/
│  ├─ e2e/                      # Cypress config & specs
│  ├─ package.json
│  └─ vite.config.js
├─ run_full_tests.ps1           # PowerShell script that runs end-to-end suite
├─ test_report.md               # Generated after test run
└─ README.md                    # Project documentation
```

---

## Installation & Setup

```bash
# 1. Clone the repo
git clone https://github.com/your-org/skillora-ai.git
cd skillora-ai

# 2. Backend – create virtual environment and install dependencies
cd backend
py -3 -m venv venv
source venv/Scripts/activate   # PowerShell: ./venv/Scripts/Activate.ps1
pip install -r requirements.txt

# 3. Front-end – install npm packages
cd ../frontend
npm ci   # installs exact versions from lockfile

# 4. Environment variables
# Configure the required environment variables in your local .env file.

# 5. Start services (development)
# Backend API
cd ../backend
python manage.py runserver

# Front-end development server
cd ../frontend
npm run dev
```

The application will be reachable at the Vite development URL and the API at `http://localhost:8000/api/`.

---

## Future Scope

- **Model versioning** – Integrate a model registry to upgrade AI components.
- **Multi-language support** – Support resume parsing and analysis for non-English languages.
- **Real-time collaboration** – Allow multiple users to edit a resume together.
- **Export formats** – Support LaTeX and Markdown resume exports.
- **Analytics dashboard** – Provide visual insights on skill trends over time.

---

## Developed By

- **Meera Sachchade** – Computer Engineering Student (2023–2027)
- **Jhanvi Ramani** – Computer Engineering Student (2023–2027)

For project-related queries, please create an issue in the repository.

⭐ If you find this project interesting, consider giving the repository a star!
