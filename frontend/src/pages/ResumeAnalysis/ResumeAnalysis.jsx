import { useState, useEffect } from "react";
import { useLocation } from "react-router-dom";
import useAuth from "../../hooks/useAuth";
import analysisService from "../../services/analysisService";

import AnalysisHeader from "../../components/analysis/AnalysisHeader";
import ResumeScore from "../../components/analysis/ResumeScore";
import ATSBreakdown from "../../components/analysis/ATSBreakdown";
import ResumeSummary from "../../components/analysis/ResumeSummary";
import SkillsAnalysis from "../../components/analysis/SkillsAnalysis";
import ExperienceAnalysis from "../../components/analysis/ExperienceAnalysis";
import EducationAnalysis from "../../components/analysis/EducationAnalysis";
import ProjectsAnalysis from "../../components/analysis/ProjectsAnalysis";
import CertificationsAchievements from "../../components/analysis/CertificationsAchievements";
import KeywordAnalysis from "../../components/analysis/KeywordAnalysis";
import MissingSkills from "../../components/analysis/MissingSkills";
import ProfileInsights from "../../components/analysis/ProfileInsights";
import ImprovementTips from "../../components/analysis/ImprovementTips";
import QualityAnalysis from "../../components/analysis/QualityAnalysis";

import AnalysisNavigation from "../../components/analysis/AnalysisNavigation";

import "./ResumeAnalysis.css";

function ResumeAnalysis() {
  const { user } = useAuth();
  const location = useLocation();
  const [activeSection, setActiveSection] = useState("overall-score");

  const latestExp = user?.experience?.[0];
  const graduation = user?.education?.graduation;

  const targetResumeId = location.state?.resumeId || sessionStorage.getItem("skillora_last_resume_id") || user?.resume?.id || null;
  const passedAnalysis = location.state?.analysisData || null;

  const defaultAnalysis = {
    score: user?.resume?.atsScore || 0,
    summary: {
      name: user?.name || "Not specified",
      email: user?.email || "Not specified",
      phone: user?.phone_number || "",
      education: graduation?.degree
        ? `${graduation.degree} (${graduation.branch || ""})`
        : "Not specified",
      experience: latestExp
        ? `${latestExp.role} at ${latestExp.company}`
        : "Fresher / No experience listed",
      projects: "Not specified",
      professionalSummary: "",
    },
    skills: (user?.skills && user.skills.length > 0)
      ? user.skills.map((s) => typeof s === 'object' ? s.name : s)
      : [],
    missingSkills: [],
    strengths: [],
    weaknesses: [],
    improvementTips: []
  };

  const [analysis, setAnalysis] = useState(() => passedAnalysis || defaultAnalysis);
  const [loading, setLoading] = useState(false);

  const handleRerunAnalysis = async () => {
    const idToUse = targetResumeId || user?.resume?.id;
    if (!idToUse) return;
    setLoading(true);
    try {
      const data = await analysisService.analyzeResume(idToUse);
      setAnalysis(data);
      if (data?.quality_analysis) {
        sessionStorage.setItem("skillora_quality_hints", JSON.stringify(data.quality_analysis));
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // If analysisData was already passed via route navigation, set and cache hints
    if (passedAnalysis) {
      setAnalysis(passedAnalysis);
      if (passedAnalysis?.quality_analysis) {
        sessionStorage.setItem("skillora_quality_hints", JSON.stringify(passedAnalysis.quality_analysis));
      }
      return;
    }

    const resumeIdToFetch = targetResumeId || user?.resume?.id;
    if (resumeIdToFetch) {
      const getAnalysis = async () => {
        setLoading(true);
        try {
          // Try GET first (cached result) — only triggers fresh analysis on backend if no cache
          const data = await analysisService.getAnalysis(resumeIdToFetch);
          setAnalysis(data);
          // Persist quality hints for the AI Hint Panel in the Resume Builder
          if (data?.quality_analysis) {
            sessionStorage.setItem("skillora_quality_hints", JSON.stringify(data.quality_analysis));
          }
        } catch (err) {
          try {
            // Fallback: POST to generate fresh analysis
            const data = await analysisService.analyzeResume(resumeIdToFetch);
            setAnalysis(data);
            if (data?.quality_analysis) {
              sessionStorage.setItem("skillora_quality_hints", JSON.stringify(data.quality_analysis));
            }
          } catch (err2) {
            console.log("Using fallback analysis data:", err2.message);
            setAnalysis(defaultAnalysis);
          }
        } finally {
          setLoading(false);
        }
      };
      getAnalysis();
    } else {
      setAnalysis(defaultAnalysis);
    }
  }, [user, targetResumeId, passedAnalysis]);

  if (loading) {
    return (
      <div className="resume-analysis-page flex flex-col items-center justify-center min-h-[500px] space-y-4 p-6">
        <div className="w-16 h-16 border-4 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
        <p className="text-slate-500 font-bold text-lg animate-pulse">Analyzing your resume...</p>
      </div>
    );
  }




  const sections = {

    "overall-score": (
      <div className="space-y-6">
        <ResumeScore
          score={analysis.score}
        />
        <ResumeSummary
          summary={analysis.summary}
          skills={analysis.skills}
          extractedInfo={analysis.extracted_info}
        />
      </div>
    ),


    "resume-summary": (

      <ResumeSummary
        summary={analysis.summary}
        skills={analysis.skills}
        extractedInfo={analysis.extracted_info}
      />

    ),


    "ats-analysis": (
      <ATSBreakdown matchingResult={analysis.matching_result} />
    ),

    "skills": (
      <SkillsAnalysis
        skills={analysis.skills}
      />
    ),

    "experience": (
      <ExperienceAnalysis experience={analysis.extracted_info?.experience} />
    ),

    "education": (
      <EducationAnalysis education={analysis.extracted_info?.education} />
    ),

    "projects": (
      <ProjectsAnalysis projects={analysis.extracted_info?.projects} />
    ),

    "certifications-achievements": (
      <CertificationsAchievements
        certifications={analysis.extracted_info?.certifications}
        achievements={analysis.extracted_info?.achievements}
      />
    ),

    "keyword-match": (
      <KeywordAnalysis matchingResult={analysis.matching_result} />
    ),

    "missing-skills": (
      <MissingSkills
        skills={analysis.missingSkills}
        skillGapAnalysis={analysis.skill_gap_analysis}
        learningRoadmap={analysis.learning_roadmap}
      />
    ),

    "profile-insights": (
      <ProfileInsights
        strengths={analysis.strengths}
        weaknesses={analysis.weaknesses}
        careerInsights={analysis.career_insights}
      />
    ),

    "improvement-tips": (
      <ImprovementTips
        tips={analysis.improvementTips}
        score={analysis.score}
        qualityAnalysis={analysis.quality_analysis}
      />
    ),

    "quality-analysis": (
      <QualityAnalysis
        qualityAnalysis={analysis.quality_analysis}
        resumeId={targetResumeId || user?.resume?.id}
        onRerun={handleRerunAnalysis}
      />
    ),

  };


  return (
    <div className="resume-analysis-page space-y-6 p-6">
      {/* HEADER */}
      <AnalysisHeader />

      {/* ACTIVE RESUME BANNER */}
      {(user?.resume?.filename || targetResumeId) ? (
        <div className="bg-gradient-to-r from-blue-50 to-sky-50 border border-blue-100 rounded-2xl px-5 py-3.5 flex items-center justify-between shadow-sm fade-in">
          <div className="flex items-center gap-3">
            <span className="text-xl">📄</span>
            <div>
              <p className="text-sm font-bold text-slate-800">
                Active Resume: <span className="text-blue-600 font-extrabold">{user?.resume?.filename || "resume.pdf"}</span>
              </p>
              <p className="text-xs text-slate-500 font-medium mt-0.5">
                Automatically matching your career profiles with {analysis.score || user?.resume?.atsScore || 85}% ATS score.
              </p>
            </div>
          </div>
          <span className="text-[10px] font-extrabold uppercase tracking-wider bg-blue-100 text-blue-700 px-3 py-1 rounded-full border border-blue-200">
            Active
          </span>
        </div>
      ) : (
        <div className="bg-amber-50 border border-amber-200 rounded-2xl px-5 py-3.5 flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-3">
            <span className="text-xl">⚠️</span>
            <div>
              <p className="text-sm font-bold text-slate-800">
                No active resume found
              </p>
              <p className="text-xs text-slate-500 font-medium mt-0.5">
                Showing general demo data. Upload your resume in Profile or Resume Upload to see personalized insights.
              </p>
            </div>
          </div>
          <span className="text-[10px] font-extrabold uppercase tracking-wider bg-amber-100 text-amber-700 px-3 py-1 rounded-full border border-amber-200">
            Demo Mode
          </span>
        </div>
      )}

      {/* HORIZONTAL NAVIGATION */}
      <AnalysisNavigation
        activeSection={activeSection}
        setActiveSection={setActiveSection}
      />

      {/* ACTIVE SECTION */}
      <main className="analysis-content">
        {sections[activeSection]}
      </main>
    </div>
  );

}


export default ResumeAnalysis;