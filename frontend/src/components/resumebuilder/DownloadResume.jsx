import html2canvas from "html2canvas";
import jsPDF from "jspdf";
import { toast } from "react-hot-toast";
import resumeService from "../../services/resumeService";
import analysisService from "../../services/analysisService";
import { useNavigate } from "react-router-dom";
import useAuth from "../../hooks/useAuth";

import {
  FaDownload,
  FaPrint,
  FaFilePdf,
  FaBolt,
  FaSave,
} from "react-icons/fa";

function DownloadResume({ resumeData, isEditing, resumeId, onSaved }) {
  const navigate = useNavigate();
  const { updateUser } = useAuth();

  const generatePDFBlob = async () => {
    const resume = document.getElementById("resume-preview");
    if (!resume) {
      toast.error("Resume Preview Not Found");
      return null;
    }
    const canvas = await html2canvas(resume, {
      scale: 2,
      useCORS: true,
      backgroundColor: "#ffffff",
    });
    const imgData = canvas.toDataURL("image/png");
    const pdf = new jsPDF("p", "mm", "a4");
    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = (canvas.height * pageWidth) / canvas.width;
    pdf.addImage(imgData, "PNG", 0, 0, pageWidth, pageHeight);
    return pdf.output("blob");
  };

  const downloadPDF = async () => {

    const resume = document.getElementById("resume-preview");

    if (!resume) {
      alert("Resume Preview Not Found");
      return;
    }

    const canvas = await html2canvas(resume, {
      scale: 2,
      useCORS: true,
      backgroundColor: "#ffffff",
    });

    const imgData = canvas.toDataURL("image/png");

    const pdf = new jsPDF("p", "mm", "a4");

    const pageWidth = pdf.internal.pageSize.getWidth();

    const pageHeight =
      (canvas.height * pageWidth) / canvas.width;

    pdf.addImage(
      imgData,
      "PNG",
      0,
      0,
      pageWidth,
      pageHeight
    );

    pdf.save("Skillora_Resume.pdf");
  };

  const saveResume = async () => {
    toast.loading("Saving resume...", { id: "save-resume" });
    try {
      const pdfBlob = await generatePDFBlob();
      if (!pdfBlob) {
        toast.dismiss("save-resume");
        return;
      }
      
      const formData = new FormData();
      formData.append("file", pdfBlob, "resume.pdf");
      formData.append("resumeData", JSON.stringify(resumeData));
      
      let response;
      if (isEditing && resumeId) {
        formData.append("resume_id", resumeId);
        response = await resumeService.updateResume(resumeId, formData);
        toast.success("Resume updated successfully!", { id: "save-resume" });
      } else {
        response = await resumeService.uploadResume(formData);
        toast.success("Resume saved successfully!", { id: "save-resume" });
      }

      const savedId = response?.resume?.id || resumeId || response?.user?.resume?.id;
      if (savedId && onSaved) {
        onSaved(savedId);
      }

      if (response && response.user) {
        updateUser(response.user);
      }

      // Trigger analysis before navigating to analysis page
      let analysisData = null;
      if (savedId) {
        try {
          analysisData = await analysisService.analyzeResume(savedId);
          if (analysisData?.quality_analysis) {
            sessionStorage.setItem("skillora_quality_hints", JSON.stringify(analysisData.quality_analysis));
          }
        } catch (analysisErr) {
          console.warn("Analysis trigger warning:", analysisErr);
        }
      }

      // Navigate to analysis with saved state
      navigate("/resume-analysis", {
        state: {
          resumeId: savedId,
          analysisData: analysisData,
        }
      });

    } catch (err) {
      console.error(err);
      toast.error("Failed to save resume.", { id: "save-resume" });
    }
  };

  const printResume = () => {
    window.print();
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
              Download or print your resume
            </p>

          </div>

        </div>

        <FaBolt className="text-amber-400 text-sm" />

      </div>


      <div className="grid grid-cols-3 gap-2">

        <button
          onClick={saveResume}
          className="flex items-center justify-center gap-2 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-green-600 text-white text-xs font-bold hover:shadow-lg hover:shadow-green-200 transition"
        >
          <FaSave />
          {isEditing ? 'Update' : 'Save'}
        </button>

        <button
          onClick={downloadPDF}
          className="flex items-center justify-center gap-2 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white text-xs font-bold hover:shadow-lg hover:shadow-blue-200 transition"
        >
          <FaFilePdf />
          PDF
        </button>

        <button
          onClick={printResume}
          className="flex items-center justify-center gap-2 py-2.5 rounded-xl border border-slate-200 text-slate-700 text-xs font-bold hover:bg-slate-50 transition"
        >
          <FaPrint />
          Print
        </button>

      </div>


      <button
        onClick={downloadPDF}
        className="w-full mt-2 py-2 text-[10px] font-bold text-slate-500 hover:text-blue-600 transition"
      >
        Export ATS-Friendly Version →
      </button>

    </div>

  );
}

export default DownloadResume;