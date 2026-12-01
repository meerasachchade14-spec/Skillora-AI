import { useState, useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import useAuth from "../../hooks/useAuth";
import resumeService from "../../services/resumeService";
import analysisService from "../../services/analysisService";
import { toast } from "react-hot-toast";
import html2canvas from "html2canvas";
import jsPDF from "jspdf";
import { FaBolt, FaMagic, FaRobot } from "react-icons/fa";

import Stepper from "../../components/resumebuilder/Stepper";
import TemplateSelector from "../../components/resumebuilder/TemplateSelector";
import ThemeSelector from "../../components/resumebuilder/ThemeSelector";
import FontSelector from "../../components/resumebuilder/FontSelector";

import PersonalForm from "../../components/resumebuilder/PersonalForm";
import EducationForm from "../../components/resumebuilder/EducationForm";
import ExperienceForm from "../../components/resumebuilder/ExperienceForm";
import ProjectsForm from "../../components/resumebuilder/ProjectsForm";
import SkillsForm from "../../components/resumebuilder/SkillsForm";
import CertificationsForm from "../../components/resumebuilder/CertificationsForm";
import LanguagesForm from "../../components/resumebuilder/LanguagesForm";
import AchievementsForm from "../../components/resumebuilder/AchievementsForm";

import VolunteerForm from "../../components/resumebuilder/VolunteerForm";
import CustomSectionForm from "../../components/resumebuilder/CustomSectionForm";

import ResumePreview from "../../components/resumebuilder/ResumePreview";
import DownloadResume from "../../components/resumebuilder/DownloadResume";
import AIHintPanel from "../../components/resumebuilder/AIHintPanel";
import ErrorBoundary from "../../components/common/ErrorBoundary";
import { FaBars } from "react-icons/fa";
const steps = [
  "Personal",
  "Education",
  "Experience",
  "Projects",
  "Skills",
  "Certificates",
  "Languages",
  "Achievements",
  "Volunteer",
  "Custom Sections",
];

export default function ResumeBuilder() {
  // Mobile preview toggle state
  const [showPreview, setShowPreview] = useState(true);

  // ── Router + auth hooks first (must precede any useState that reads location.state) ──
  const location = useLocation();
  const navigate = useNavigate();
  const { user, updateUser } = useAuth();

  const [currentStep, setCurrentStep] = useState(() => {
    // Respect startStep from navigation state (e.g. from QualityAnalysis "Edit in Builder" button)
    const start = location.state?.startStep;
    return (typeof start === "number" && start >= 0 && start < steps.length) ? start : 0;
  });

  const [template, setTemplate] = useState("modern");
  const [theme, setTheme] = useState("blue");
  const [font, setFont] = useState("Poppins");

  const [showDownload, setShowDownload] = useState(false);
  // Track whether AI quality hints are available in sessionStorage
  const [hasQualityHints, setHasQualityHints] = useState(() => {
    return Boolean(sessionStorage.getItem("skillora_quality_hints"));
  });

  const [resumeId, setResumeId] = useState(location.state?.resumeId || null);
  const [resumeName, setResumeName] = useState(location.state?.resumeName || "");
  const [isEditing, setIsEditing] = useState(Boolean(location.state?.isEditing || location.state?.resumeId));
  const [isSaving, setIsSaving] = useState(false);

  // Show a contextual toast when arriving from the QualityAnalysis page via "Edit in Builder"
  useEffect(() => {
    if (location.state?.fromQualityHint) {
      const pending = JSON.parse(sessionStorage.getItem("skillora_pending_rewrite") || "[]");
      if (pending.length > 0) {
        toast(
          `💡 Suggested rewrite ready — paste it into your experience description below.`,
          { duration: 6000, icon: "✏️" }
        );
      }
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps


  const defaultResumeData = {
    personal: {},
    education: [],
    experience: [],
    projects: [],
    skills: [],
    certifications: [],
    languages: [],
    achievements: [],
    volunteer: [],
    customSections: [],
  };

  const normalizeResumeData = (raw) => {
    if (!raw || typeof raw !== "object") return { ...defaultResumeData };
    return {
      ...defaultResumeData,
      ...raw,
      personal: raw.personal && typeof raw.personal === "object" ? { ...raw.personal } : {},
      education: Array.isArray(raw.education) ? raw.education : [],
      experience: Array.isArray(raw.experience) ? raw.experience : [],
      projects: Array.isArray(raw.projects) ? raw.projects : [],
      skills: Array.isArray(raw.skills)
        ? raw.skills
            .map((s) => {
              if (typeof s === "string") return s.trim();
              if (s && typeof s === "object") return (s.name || s.skill || s.title || "").trim();
              return "";
            })
            .filter(Boolean)
        : [],
      certifications: Array.isArray(raw.certifications) ? raw.certifications : [],
      languages: Array.isArray(raw.languages) ? raw.languages : [],
      achievements: Array.isArray(raw.achievements) ? raw.achievements : [],
      volunteer: Array.isArray(raw.volunteer) ? raw.volunteer : [],
      customSections: Array.isArray(raw.customSections) ? raw.customSections : [],
    };
  };

  const [resumeData, setResumeData] = useState(() => {
    if (location.state?.resumeData) {
      return normalizeResumeData(location.state.resumeData);
    }
    return defaultResumeData;
  });

  // Synchronize state when a new resume is passed via location.state (e.g. sequential uploads)
  useEffect(() => {
    if (location.state?.resumeData) {
      setResumeData(normalizeResumeData(location.state.resumeData));
      setResumeId(location.state.resumeId || null);
      setResumeName(location.state.resumeName || "");
      setIsEditing(Boolean(location.state.resumeId));
      const start = location.state?.startStep;
      setCurrentStep((typeof start === "number" && start >= 0 && start < steps.length) ? start : 0);
    }
  }, [location.key, location.state?.uploadTimestamp]);

  useEffect(() => {
    if (!location.state?.resumeData && !location.state?.newResume && user?.resume?.id) {
      resumeService.getResumeDetails(user.resume.id)
        .then((details) => {
          if (details && details.resumeData && Object.keys(details.resumeData).length > 0) {
            setResumeData(normalizeResumeData(details.resumeData));
            setResumeId(user.resume.id);
            setResumeName(details.name || details.resumeName || details.filename || "");
            setIsEditing(true);
          }
        })
        .catch((err) => {
          console.log("Could not load user active resume into builder:", err.message);
        });
    }
  }, [user, location.state?.resumeData, location.state?.newResume]);

  const generatePdfBlob = async () => {
    try {
      const resume = document.getElementById("resume-preview");
      if (resume) {
        const canvas = await html2canvas(resume, {
          scale: 2,
          useCORS: true,
          backgroundColor: "#ffffff",
          logging: false,
        });
        const imgData = canvas.toDataURL("image/png");
        const pdf = new jsPDF("p", "mm", "a4");
        const pageWidth = pdf.internal.pageSize.getWidth();
        const pageHeight = (canvas.height * pageWidth) / canvas.width;
        pdf.addImage(imgData, "PNG", 0, 0, pageWidth, pageHeight);
        return pdf.output("blob");
      }
    } catch (canvasErr) {
      console.warn("html2canvas capture warning, generating structured PDF directly:", canvasErr);
    }
    // Reliable fallback: generate valid PDF directly with jsPDF
    const pdf = new jsPDF("p", "mm", "a4");
    const name = resumeData.personal?.fullName || resumeData.personal?.name || user?.name || "Resume";
    pdf.setFontSize(22);
    pdf.text(name, 20, 20);
    pdf.setFontSize(10);
    let y = 30;
    const contactParts = [
      resumeData.personal?.email || user?.email,
      resumeData.personal?.phone || user?.phone_number,
      resumeData.personal?.address
    ].filter(Boolean);
    if (contactParts.length) {
      pdf.text(contactParts.join(" | "), 20, y);
      y += 8;
    }
    if (resumeData.personal?.summary) {
      pdf.setFontSize(12);
      pdf.text("Professional Summary", 20, y);
      y += 6;
      pdf.setFontSize(10);
      const lines = pdf.splitTextToSize(resumeData.personal.summary, 170);
      pdf.text(lines, 20, y);
      y += (lines.length * 5) + 4;
    }
    if (resumeData.skills && resumeData.skills.length > 0) {
      pdf.setFontSize(12);
      pdf.text("Technical Skills", 20, y);
      y += 6;
      pdf.setFontSize(10);
      const skillsStr = resumeData.skills.map(s => typeof s === 'object' ? (s.name || s.skill) : s).filter(Boolean).join(", ");
      const skillLines = pdf.splitTextToSize(skillsStr, 170);
      pdf.text(skillLines, 20, y);
      y += (skillLines.length * 5) + 4;
    }
    return pdf.output("blob");
  };

  const handleSaveAndAnalyze = async () => {
    setIsSaving(true);
    toast.loading(isEditing ? "Updating resume..." : "Saving resume...", { id: "builder-save" });
    try {
      const pdfBlob = await generatePdfBlob();
      const formData = new FormData();
      formData.append("file", pdfBlob, "resume.pdf");
      formData.append("resumeData", JSON.stringify(resumeData));

      let response;
      if (isEditing && resumeId) {
        formData.append("resume_id", resumeId);
        response = await resumeService.updateResume(resumeId, formData);
        toast.success("Resume updated successfully!", { id: "builder-save" });
      } else {
        response = await resumeService.uploadResume(formData);
        toast.success("Resume saved successfully!", { id: "builder-save" });
        if (response?.resume?.id) {
          setResumeId(response.resume.id);
          setIsEditing(true);
        }
      }

      if (response && response.user) {
        updateUser(response.user);
      }

      const savedResumeId = response?.resume?.id || resumeId || response?.user?.resume?.id;
      if (!savedResumeId) {
        throw new Error("Resume was saved but no resume ID was returned by the server.");
      }

      // Trigger the existing AI resume analysis pipeline
      toast.loading("Analyzing resume with AI...", { id: "builder-save" });
      const analysisData = await analysisService.analyzeResume(savedResumeId);

      // Persist quality_analysis hints and last resume ID
      sessionStorage.setItem("skillora_last_resume_id", savedResumeId);
      if (analysisData?.quality_analysis) {
        sessionStorage.setItem("skillora_quality_hints", JSON.stringify(analysisData.quality_analysis));
        setHasQualityHints(true);
      }

      toast.success("Resume saved and analyzed successfully!", { id: "builder-save" });

      // Redirect user to the Resume Analysis page and pass actual results
      navigate("/resume-analysis", {
        state: {
          resumeId: savedResumeId,
          analysisData: analysisData,
        }
      });
    } catch (err) {
      console.error(err);
      toast.error(err.response?.data?.error || err.message || "Failed to save and analyze resume.", { id: "builder-save" });
    } finally {
      setIsSaving(false);
    }
  };

  const handleAnalyze = async () => {
    await handleSaveAndAnalyze();
  };

  const nextStep = () => {
    if (currentStep < steps.length - 1) {
      setCurrentStep((prev) => prev + 1);
    }
  };

  const prevStep = () => {
    if (currentStep > 0) {
      setCurrentStep((prev) => prev - 1);
    }
  };

  const updateSection = (section, data) => {
    setResumeData((prev) => ({
      ...prev,
      [section]: data,
    }));
  };

  const renderStep = () => {
    switch (currentStep) {
      case 0:
        return (
          <PersonalForm
            data={resumeData.personal}
            onChange={(data) => updateSection("personal", data)}
          />
        );

      case 1:
        return (
          <EducationForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 2:
        return (
          <ExperienceForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 3:
        return (
          <ProjectsForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 4:
        return (
          <SkillsForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 5:
        return (
          <CertificationsForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 6:
        return (
          <LanguagesForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 7:
        return (
          <AchievementsForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 8:
        return (
          <VolunteerForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      case 9:
        return (
          <CustomSectionForm
            resumeData={resumeData}
            setResumeData={setResumeData}
          />
        );

      default:
        return null;
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
        {/* Mobile Preview Toggle */}
        <button
          className="md:hidden p-2 m-2 rounded-md bg-white shadow-md"
          onClick={() => setShowPreview(!showPreview)}
          aria-label="Toggle preview"
        >
          <FaBars className="text-xl" />
        </button>

      {/* MAIN BUILDER CONTAINER */}
      <div className="max-w-[1800px] mx-auto px-4 sm:px-6 lg:px-8 py-6">

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">

          {/* =====================================================
              LEFT SIDE - BUILDER
          ====================================================== */}

          <main className="min-w-0">

            <div className="bg-white rounded-[28px] border border-slate-200 shadow-sm overflow-hidden">

              {/* HEADER */}
              <div className="px-6 py-5 border-b border-slate-100">

                <div className="flex items-center justify-between gap-4">

                  <div>
                    <p className="text-xs uppercase tracking-[0.18em] font-black text-blue-600">
                      Resume Builder
                    </p>

                    <h1 className="text-2xl sm:text-3xl font-black text-slate-900 mt-1">
                      Build Your Resume
                    </h1>

                    <p className="text-sm text-slate-500 mt-1">
                      Complete each section and watch your resume update live.
                    </p>
                  </div>

                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={handleAnalyze}
                      disabled={isSaving}
                      className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl border border-blue-200 bg-white text-blue-700 hover:bg-blue-50 font-bold text-xs shadow-sm transition hover:-translate-y-0.5 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                    >
                      <FaRobot className="text-blue-600" />
                      {isSaving ? "Analyzing..." : "Analyze"}
                    </button>

                    <button
                      type="button"
                      onClick={handleSaveAndAnalyze}
                      disabled={isSaving}
                      className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold text-xs shadow-md shadow-blue-200 transition hover:-translate-y-0.5 hover:shadow-lg disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                    >
                      <FaBolt className="text-amber-300" />
                      {isSaving ? "Saving & Analyzing..." : (isEditing ? "Update & Analyze" : "Save & Analyze")}
                    </button>

                    <div className="hidden sm:flex items-center gap-2 px-3 py-2 rounded-xl bg-blue-50 text-blue-700 text-xs font-bold">
                      Step {currentStep + 1} of {steps.length}
                    </div>
                  </div>

                </div>

              </div>


              {/* =====================================================
                  HORIZONTAL STEPPER
              ====================================================== */}

              <div className="px-6 pt-6">

                <Stepper
                  steps={steps}
                  currentStep={currentStep}
                  onStepClick={setCurrentStep}
                />

              </div>


              {/* =====================================================
                  DESIGN CONTROLS
              ====================================================== */}

              <div className="px-6 mt-6">

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">

                  <TemplateSelector
                    value={template}
                    onChange={setTemplate}
                  />

                  <ThemeSelector
                    value={theme}
                    onChange={setTheme}
                  />

                  <FontSelector
                    value={font}
                    onChange={setFont}
                  />

                </div>

              </div>


              {/* =====================================================
                  ACTIVE FORM
              ====================================================== */}

              <div className="p-6">

                <div className="min-h-125">
                  <ErrorBoundary
                    title="Form Error"
                    message="An error occurred rendering this section of the resume form."
                    onReset={() => setCurrentStep(0)}
                  >
                    {renderStep()}
                  </ErrorBoundary>
                </div>


                {/* =====================================================
                    NAVIGATION BUTTONS
                ====================================================== */}

                <div className="flex items-center justify-between gap-4 mt-8 pt-6 border-t border-slate-100">

                  <button
                    type="button"
                    onClick={prevStep}
                    disabled={currentStep === 0}
                    className="
                      inline-flex
                      items-center
                      justify-center
                      px-6
                      py-3
                      rounded-xl
                      bg-slate-100
                      text-slate-700
                      font-bold
                      text-sm
                      transition
                      hover:bg-slate-200
                      disabled:opacity-40
                      disabled:cursor-not-allowed
                    "
                  >
                    ← Previous
                  </button>


                  <button
                    type="button"
                    onClick={nextStep}
                    disabled={currentStep === steps.length - 1}
                    className="
                      inline-flex
                      items-center
                      justify-center
                      gap-2
                      px-7
                      py-3
                      rounded-xl
                      bg-gradient-to-r
                      from-blue-600
                      to-indigo-600
                      text-white
                      font-bold
                      text-sm
                      shadow-lg
                      shadow-blue-200
                      transition
                      hover:-translate-y-0.5
                      hover:shadow-xl
                      disabled:opacity-40
                      disabled:cursor-not-allowed
                    "
                  >
                    Next
                    <span>→</span>
                  </button>

                </div>

              </div>

            </div>

          </main>


          {/* =====================================================
              RIGHT SIDE - LIVE RESUME
          ====================================================== */}

          <aside className={`min-w-0 xl:sticky xl:top-6 ${showPreview ? "block" : "hidden"} md:block`}>

            {/* LIVE PREVIEW */}

            <div className="bg-white rounded-[28px] border border-slate-200 shadow-sm overflow-hidden">

              <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">

                <div>
                  <p className="text-xs uppercase tracking-[0.16em] font-black text-blue-600">
                    Live Preview
                  </p>

                  <h2 className="text-lg font-black text-slate-900">
                    Your Resume
                  </h2>
                </div>

                <div className="flex items-center gap-2">

                  <span className="relative flex h-2.5 w-2.5">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
                  </span>

                  <span className="text-xs font-bold text-emerald-600">
                    Live
                  </span>

                </div>

              </div>


              <div className="p-4">
                <ErrorBoundary
                  title="Preview Render Error"
                  message="Could not render the live resume preview. Please check your entered details."
                >
                  <ResumePreview
                    resumeData={resumeData}
                    template={template}
                    theme={theme}
                    font={font}
                  />
                </ErrorBoundary>
              </div>

            </div>


            {/* =====================================================
                QUICK ACTIONS
            ====================================================== */}

            <div className="mt-4 space-y-3">

              <button
                type="button"
                onClick={handleSaveAndAnalyze}
                disabled={isSaving}
                className="
                  flex
                  w-full
                  items-center
                  justify-center
                  gap-2
                  px-4
                  py-3.5
                  rounded-2xl
                  bg-gradient-to-r
                  from-blue-600
                  to-indigo-600
                  text-white
                  text-sm
                  font-bold
                  shadow-lg
                  shadow-blue-200
                  transition
                  hover:-translate-y-0.5
                  hover:shadow-xl
                  disabled:opacity-50
                  disabled:cursor-not-allowed
                  cursor-pointer
                "
              >
                <FaBolt className="text-amber-300" />
                {isSaving ? "Saving & Analyzing..." : (isEditing ? "Update & Analyze" : "Save & Analyze Resume")}
              </button>

              <button
                type="button"
                onClick={handleAnalyze}
                disabled={isSaving}
                className="
                  flex
                  w-full
                  items-center
                  justify-center
                  gap-2
                  px-4
                  py-3
                  rounded-2xl
                  bg-white
                  border border-blue-200
                  text-blue-700
                  text-sm
                  font-bold
                  shadow-sm
                  transition
                  hover:bg-blue-50
                  disabled:opacity-50
                  disabled:cursor-not-allowed
                  cursor-pointer
                "
              >
                <FaRobot className="text-blue-600" />
                Analyze Resume
              </button>

              {/* Refresh AI Quality Hints — available when a resume is already saved */}
              {resumeId && (
                <button
                  type="button"
                  onClick={async () => {
                    toast.loading("Scanning resume for AI quality hints…", { id: "hint-scan" });
                    try {
                      const data = await analysisService.getAnalysis(resumeId);
                      if (data?.quality_analysis) {
                        sessionStorage.setItem("skillora_quality_hints", JSON.stringify(data.quality_analysis));
                        setHasQualityHints(true);
                        toast.success("AI quality hints updated!", { id: "hint-scan" });
                      } else {
                        toast("No quality hints found. Try saving first.", { id: "hint-scan", icon: "ℹ️" });
                      }
                    } catch {
                      toast.error("Could not fetch hints. Try saving first.", { id: "hint-scan" });
                    }
                  }}
                  className="
                    flex
                    w-full
                    items-center
                    justify-center
                    gap-2
                    px-4
                    py-3
                    rounded-2xl
                    bg-indigo-50
                    text-indigo-700
                    text-sm
                    font-bold
                    border border-indigo-100
                    transition
                    hover:bg-indigo-100
                  "
                >
                  <FaMagic className="text-indigo-500" />
                  Refresh AI Quality Hints
                </button>
              )}

              <button
                type="button"
                onClick={() => {
                  setShowDownload(true);
                }}
                className="
                  flex
                  w-full
                  items-center
                  justify-center
                  gap-2
                  px-4
                  py-3.5
                  rounded-2xl
                  bg-slate-900
                  text-white
                  text-sm
                  font-bold
                  shadow-lg
                  shadow-slate-200
                  transition
                  hover:-translate-y-0.5
                  hover:bg-slate-800
                "
              >
                <span className="text-lg">↓</span>
                Download / Export Options
              </button>

            </div>

          </aside>

        </div>

      </div>



      {/* =====================================================
          DOWNLOAD MODAL
      ====================================================== */}

      {showDownload && (

        <div
          className="
            fixed
            inset-0
            z-50
            flex
            items-center
            justify-center
            p-4
            bg-slate-950/60
            backdrop-blur-sm
          "
          onClick={() => setShowDownload(false)}
        >

          <div
            className="
              relative
              w-full
              max-w-md
              rounded-[28px]
              bg-white
              shadow-2xl
              p-2
            "
            onClick={(e) => e.stopPropagation()}
          >

            {/* CLOSE BUTTON */}

            <button
              type="button"
              onClick={() => setShowDownload(false)}
              className="
                absolute
                top-4
                right-4
                z-10
                w-10
                h-10
                rounded-xl
                bg-slate-100
                text-slate-500
                flex
                items-center
                justify-center
                text-xl
                font-bold
                hover:bg-red-50
                hover:text-red-500
                transition
              "
              aria-label="Close Download Options"
            >
              ×
            </button>


            <DownloadResume
              resumeData={resumeData}
              isEditing={isEditing}
              resumeId={resumeId}
              resumeName={resumeName}
              onSaved={(newId, newName) => {
                setResumeId(newId);
                setIsEditing(true);
                if (newName) setResumeName(newName);
              }}
              onClose={() => setShowDownload(false)}
            />

          </div>

        </div>

      )}

      {/* AI QUALITY HINT PANEL (floating, step-aware, auto-fetches when resumeId is available) */}
      <AIHintPanel currentStep={currentStep} resumeId={resumeId || null} />

    </div>
  );
}