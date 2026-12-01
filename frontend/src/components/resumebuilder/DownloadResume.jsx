import { useState } from "react";
import html2canvas from "html2canvas";
import jsPDF from "jspdf";
import { toast } from "react-hot-toast";
import resumeService from "../../services/resumeService";
import useAuth from "../../hooks/useAuth";

import {
  FaDownload,
  FaFilePdf,
  FaBolt,
  FaSave,
  FaTimes,
} from "react-icons/fa";

function DownloadResume({
  resumeData,
  isEditing,
  resumeId,
  resumeName: initialResumeName = "",
  onSaved,
  onClose,
}) {
  const { updateUser } = useAuth();

  // Popup state: null | "save" | "pdf"
  const [popupMode, setPopupMode] = useState(null);
  const [nameInput, setNameInput] = useState("");
  const [saveAsNew, setSaveAsNew] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const getDefaultBaseName = () => {
    if (initialResumeName && initialResumeName.trim()) {
      return initialResumeName.replace(/\.pdf$/i, "").trim();
    }
    const candidateName = (
      resumeData?.personal?.fullName ||
      resumeData?.personal?.name ||
      ""
    ).trim();
    return candidateName ? `${candidateName} Resume` : "";
  };

  const openPopup = (mode) => {
    const base = getDefaultBaseName();
    if (mode === "pdf") {
      setNameInput(base ? `${base.replace(/\s+/g, "_")}.pdf` : "");
    } else {
      setNameInput(base);
    }
    setSaveAsNew(false);
    setPopupMode(mode);
  };

  const closePopup = () => {
    if (isSubmitting) return;
    setPopupMode(null);
  };

  const sanitizePdfFilename = (raw) => {
    const cleaned = raw
      .trim()
      .replace(/[\\/:*?"<>|]+/g, "_")
      .replace(/\s+/g, "_");
    const base = cleaned.replace(/\.pdf$/i, "") || "resume";
    return `${base}.pdf`;
  };

  const generatePDFResult = async () => {
    const resumeEl = document.getElementById("resume-preview");
    if (resumeEl) {
      try {
        const canvas = await html2canvas(resumeEl, {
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
        return { pdf, blob: pdf.output("blob") };
      } catch (canvasErr) {
        console.warn("html2canvas fallback to structured jsPDF:", canvasErr);
      }
    }

    // Reliable fallback if html2canvas fails on modern CSS or preview element
    const pdf = new jsPDF("p", "mm", "a4");
    const fullName =
      resumeData?.personal?.fullName || resumeData?.personal?.name || "Resume";
    pdf.setFontSize(20);
    pdf.text(fullName, 20, 20);
    pdf.setFontSize(10);
    let y = 30;

    const contactParts = [
      resumeData?.personal?.email,
      resumeData?.personal?.phone,
      resumeData?.personal?.address,
    ].filter(Boolean);
    if (contactParts.length) {
      pdf.text(contactParts.join(" | "), 20, y);
      y += 8;
    }

    const addBlock = (heading, text) => {
      if (!text) return;
      if (y > 265) {
        pdf.addPage();
        y = 20;
      }
      pdf.setFontSize(12);
      pdf.text(heading, 20, y);
      y += 6;
      pdf.setFontSize(10);
      const lines = pdf.splitTextToSize(String(text), 170);
      pdf.text(lines, 20, y);
      y += lines.length * 5 + 4;
    };

    if (resumeData?.personal?.summary) {
      addBlock("Professional Summary", resumeData.personal.summary);
    }

    if (Array.isArray(resumeData?.skills) && resumeData.skills.length > 0) {
      const skillsStr = resumeData.skills
        .map((s) => (typeof s === "object" ? s.name || s.skill : s))
        .filter(Boolean)
        .join(", ");
      addBlock("Technical Skills", skillsStr);
    }

    if (Array.isArray(resumeData?.experience) && resumeData.experience.length > 0) {
      const expText = resumeData.experience
        .map((e) =>
          [
            `${e.position || e.role || ""} at ${e.company || ""}`.trim(),
            e.description || "",
          ]
            .filter(Boolean)
            .join(" - ")
        )
        .join("\n");
      addBlock("Experience", expText);
    }

    if (Array.isArray(resumeData?.education) && resumeData.education.length > 0) {
      const eduText = resumeData.education
        .map((e) =>
          `${e.degree || ""} ${e.fieldOfStudy || ""} - ${e.college || e.school || ""} ${e.year || ""}`.trim()
        )
        .join("\n");
      addBlock("Education", eduText);
    }

    if (Array.isArray(resumeData?.projects) && resumeData.projects.length > 0) {
      const projText = resumeData.projects
        .map((p) =>
          [p.title || p.name || "", p.technologies || "", p.description || ""]
            .filter(Boolean)
            .join(" | ")
        )
        .join("\n");
      addBlock("Projects", projText);
    }

    return { pdf, blob: pdf.output("blob") };
  };

  const persistResumeToBackend = async ({ blob, displayName, uploadFilename }) => {
    const formData = new FormData();
    formData.append("file", blob, uploadFilename);
    formData.append("resumeName", displayName);
    formData.append("resumeData", JSON.stringify(resumeData));

    const shouldUpdateExisting = Boolean(isEditing && resumeId && !saveAsNew);
    let response;
    if (shouldUpdateExisting) {
      formData.append("resume_id", resumeId);
      response = await resumeService.updateResume(resumeId, formData);
    } else {
      response = await resumeService.uploadResume(formData);
    }

    const savedId =
      response?.resume?.id || (shouldUpdateExisting ? resumeId : null) || response?.user?.resume?.id;
    const savedName = response?.resume?.name || displayName;

    if (response?.user) {
      updateUser(response.user);
    }
    if (savedId && onSaved) {
      onSaved(savedId, savedName);
    }
    if (savedId) {
      sessionStorage.setItem("skillora_last_resume_id", savedId);
    }
    return { savedId, savedName, response };
  };

  const handlePopupSubmit = async (e) => {
    e.preventDefault();
    if (isSubmitting) return;

    const trimmed = nameInput.trim();
    if (!trimmed) {
      toast.error(
        popupMode === "pdf"
          ? "Please enter a PDF filename."
          : "Please enter a resume name."
      );
      return;
    }

    const activeMode = popupMode;
    const toastId = activeMode === "pdf" ? "save-pdf" : "save-resume";
    setIsSubmitting(true);
    toast.loading(
      activeMode === "pdf"
        ? "Generating PDF and saving to Resume History..."
        : "Saving resume to your profile...",
      { id: toastId }
    );

    try {
      const { pdf, blob } = await generatePDFResult();
      if (!blob) {
        throw new Error("Could not generate resume PDF.");
      }

      if (activeMode === "pdf") {
        const finalPdfFilename = sanitizePdfFilename(trimmed);
        // Save to backend Resume History and download to user's laptop simultaneously
        const [, ] = await Promise.all([
          persistResumeToBackend({
            blob,
            displayName: finalPdfFilename,
            uploadFilename: finalPdfFilename,
          }),
          Promise.resolve().then(() => {
            pdf.save(finalPdfFilename);
          }),
        ]);
        toast.success(
          `Downloaded "${finalPdfFilename}" and saved to Resume History!`,
          { id: toastId }
        );
      } else {
        const uploadFilename = sanitizePdfFilename(trimmed);
        await persistResumeToBackend({
          blob,
          displayName: trimmed,
          uploadFilename,
        });
        toast.success(
          `Resume "${trimmed}" saved to your profile and Resume History!`,
          { id: toastId }
        );
      }

      setPopupMode(null);
      if (onClose) onClose();
    } catch (err) {
      console.error("Save/Export error:", err);
      toast.error(
        err?.response?.data?.error ||
          err?.message ||
          "Failed to save resume. Please try again.",
        { id: toastId }
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center">
            <FaDownload />
          </div>

          <div>
            <h3 className="font-black text-sm text-slate-900">
              Export Resume
            </h3>

            <p className="text-[10px] text-slate-500">
              Save to your profile or export as PDF
            </p>
          </div>
        </div>

        <FaBolt className="text-amber-400 text-sm" />
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <button
          type="button"
          onClick={() => openPopup("save")}
          disabled={isSubmitting}
          className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-gradient-to-r from-emerald-500 to-green-600 text-white text-xs font-bold hover:shadow-lg hover:shadow-green-200 transition disabled:opacity-50 cursor-pointer"
        >
          <FaSave />
          Save Resume
        </button>

        <button
          type="button"
          onClick={() => openPopup("pdf")}
          disabled={isSubmitting}
          className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white text-xs font-bold hover:shadow-lg hover:shadow-blue-200 transition disabled:opacity-50 cursor-pointer"
        >
          <FaFilePdf />
          Save as PDF
        </button>
      </div>

      {/* NAME / FILENAME POPUP */}
      {popupMode && (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs"
          onClick={closePopup}
        >
          <div
            className="w-full max-w-sm rounded-2xl bg-white border border-slate-200 shadow-2xl p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2.5">
                <div
                  className={`w-9 h-9 rounded-xl flex items-center justify-center ${
                    popupMode === "pdf"
                      ? "bg-blue-50 text-blue-600"
                      : "bg-emerald-50 text-emerald-600"
                  }`}
                >
                  {popupMode === "pdf" ? <FaFilePdf /> : <FaSave />}
                </div>
                <div>
                  <h4 className="font-black text-base text-slate-900">
                    {popupMode === "pdf" ? "Save as PDF" : "Save Resume"}
                  </h4>
                  <p className="text-xs text-slate-500">
                    {popupMode === "pdf"
                      ? "Enter a filename to download & save to Resume History"
                      : "Enter a name to save this resume to your profile"}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={closePopup}
                disabled={isSubmitting}
                className="w-8 h-8 rounded-lg bg-slate-100 text-slate-500 hover:bg-red-50 hover:text-red-500 flex items-center justify-center transition cursor-pointer"
                aria-label="Close"
              >
                <FaTimes size={12} />
              </button>
            </div>

            <form onSubmit={handlePopupSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1.5">
                  {popupMode === "pdf" ? "PDF Filename" : "Resume Name"}
                </label>
                <input
                  type="text"
                  autoFocus
                  required
                  value={nameInput}
                  onChange={(e) => setNameInput(e.target.value)}
                  placeholder={
                    popupMode === "pdf"
                      ? "e.g. Meera_Resume.pdf"
                      : "e.g. Software Engineer Resume"
                  }
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 text-sm text-slate-800 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
                />
              </div>

              {isEditing && resumeId && (
                <label className="flex items-center gap-2 text-xs text-slate-600 font-medium cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={saveAsNew}
                    onChange={(e) => setSaveAsNew(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                  />
                  Save as a new copy in Resume History
                </label>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={closePopup}
                  disabled={isSubmitting}
                  className="px-4 py-2 rounded-xl border border-slate-200 text-slate-600 text-xs font-bold hover:bg-slate-50 transition cursor-pointer disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className={`px-4 py-2 rounded-xl text-white text-xs font-bold transition cursor-pointer disabled:opacity-50 ${
                    popupMode === "pdf"
                      ? "bg-gradient-to-r from-sky-500 to-blue-600 hover:brightness-105"
                      : "bg-gradient-to-r from-emerald-500 to-green-600 hover:brightness-105"
                  }`}
                >
                  {isSubmitting
                    ? "Saving..."
                    : popupMode === "pdf"
                    ? "Download & Save PDF"
                    : isEditing && !saveAsNew
                    ? "Update Resume"
                    : "Save Resume"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default DownloadResume;
