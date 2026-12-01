import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import resumeService from "../../services/resumeService";
import { toast } from "react-hot-toast";
import useAuth from "../../hooks/useAuth";
import {
  FaFilePdf,
  FaCalendarAlt,
  FaChartLine,
  FaEye,
  FaDownload,
  FaTrash,
  FaEdit,
} from "react-icons/fa";


function ResumeHistory() {
  const navigate = useNavigate();
  const { user, updateUser } = useAuth();
  const [resumes, setResumes] = useState([]);
  const [loading, setLoading] = useState(false);

  const fetchResumes = async () => {
    setLoading(true);
    try {
      const data = await resumeService.getResumes();
      if (Array.isArray(data)) {
        setResumes(data);
      } else {
        setResumes([]);
      }
    } catch (err) {
      console.error("Error fetching resumes:", err);
      setResumes([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchResumes();
  }, [user]);

  const handleDelete = async (resume) => {
    if (!resume?.id) return;
    
    try {
      await resumeService.deleteResume(resume.id);
      toast.success("Resume deleted successfully.");
      
      // If deleted active resume, refresh user context
      if (user?.resume?.id === resume.id) {
        updateUser({
          ...user,
          resume: {}
        });
      }
      fetchResumes();
    } catch (err) {
      console.error(err);
      toast.error("Failed to delete resume.");
    }
  };

  const handleOpen = (resume) => {
    if (resume?.fileUrl) {
      window.open(resume.fileUrl, "_blank");
    } else {
      toast.error("File link not available for this resume.");
    }
  };

  const handleDownload = (resume) => {
    if (resume?.fileUrl) {
      const link = document.createElement("a");
      link.href = resume.fileUrl;
      const rawName = resume.filename || resume.name || "resume.pdf";
      link.download = /\.(pdf|docx?)$/i.test(rawName) ? rawName : `${rawName}.pdf`;
      link.target = "_blank";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      toast.success("Resume download initiated.");
    } else {
      toast.error("Download link not available for this resume.");
    }
  };

  const handleEdit = async (resume) => {
    if (!resume?.id) {
      toast.error("Cannot edit resume without ID.");
      return;
    }
    try {
      toast.loading("Loading resume data...", { id: "load-edit" });
      const details = await resumeService.getResumeDetails(resume.id);
      toast.dismiss("load-edit");
      
      if (details && details.resumeData) {
        navigate('/resume-builder', {
          state: {
            resumeData: details.resumeData,
            isEditing: true,
            resumeId: resume.id,
            resumeName: details.name || details.resumeName || resume.name || ""
          }
        });
      } else {
        toast.error("Could not load resume data for editing.");
      }
    } catch (err) {
      toast.dismiss("load-edit");
      console.error(err);
      toast.error("Failed to load resume for editing.");
    }
  };


  return (
    <div className="bg-white rounded-2xl shadow-sm p-6 border border-slate-100">

      {/* Header */}
      <div className="flex items-center gap-3 mb-4 pb-3 border-b border-slate-100 text-left">
        <div className="w-10 h-10 rounded-xl bg-purple-50 text-purple-600 flex items-center justify-center text-lg border border-purple-100 shadow-xs">
          <FaFilePdf />
        </div>

        <div>
          <h2 className="text-sm font-bold text-slate-800 tracking-tight">
            Resume History
          </h2>
          <p className="text-xs text-slate-400 font-medium mt-0.5">
            View, download, edit, or delete previously uploaded and saved resumes
          </p>
        </div>
      </div>


      {/* Resume Cards */}

      <div className="space-y-5">
        {loading && <p className="text-center text-slate-500 text-sm">Loading resumes...</p>}
        {!loading && resumes.length === 0 && (
          <p className="text-center text-slate-400 text-sm py-4">No uploaded resumes found.</p>
        )}
        {!loading && resumes.map((resume, index) => (

          <div
            key={resume.id || index}
            className="bg-slate-50 rounded-2xl p-5 hover:shadow-lg transition"
          >

            <div className="flex justify-between items-start">

              <div>

                <h3 className="font-bold text-slate-800">
                  {resume.name}
                </h3>

                <div className="flex items-center gap-2 mt-3 text-gray-500">

                  <FaCalendarAlt />

                  {resume.date}

                </div>

              </div>

              <span
                className={`px-3 py-1 rounded-full text-sm font-semibold ${
                  resume.status === "Analyzed"
                    ? "bg-green-100 text-green-600"
                    : "bg-yellow-100 text-yellow-700"
                }`}
              >
                {resume.status}
              </span>

            </div>

            {/* ATS Score */}

            <div className="mt-5">

              <div className="flex justify-between mb-2">

                <div className="flex items-center gap-2">

                  <FaChartLine className="text-sky-600" />

                  <span className="font-medium">
                    ATS Score
                  </span>

                </div>

                <span className="font-bold text-sky-600">
                  {resume.score}%
                </span>

              </div>

              <div className="w-full h-3 bg-slate-200 rounded-full">

                <div
                  className="h-3 rounded-full bg-gradient-to-r from-sky-500 to-blue-600"
                  style={{
                    width: `${resume.score}%`,
                  }}
                />

              </div>

            </div>

            {/* Actions */}

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-6">

              <button 
                onClick={() => handleOpen(resume)}
                className="flex items-center justify-center gap-2 py-3 rounded-xl bg-sky-100 text-sky-700 hover:bg-sky-200 transition cursor-pointer"
              >

                <FaEye />

                View

              </button>

              <button 
                onClick={() => handleEdit(resume)}
                className="flex items-center justify-center gap-2 py-3 rounded-xl bg-indigo-100 text-indigo-700 hover:bg-indigo-200 transition cursor-pointer"
              >

                <FaEdit />

                Edit

              </button>

              <button 
                onClick={() => handleDownload(resume)}
                className="flex items-center justify-center gap-2 py-3 rounded-xl bg-green-100 text-green-700 hover:bg-green-200 transition cursor-pointer"
              >

                <FaDownload />

                Download

              </button>

              <button 
                onClick={() => handleDelete(resume)}
                className="flex items-center justify-center gap-2 py-3 rounded-xl bg-red-100 text-red-600 hover:bg-red-200 transition cursor-pointer"
              >

                <FaTrash />

                Delete

              </button>

            </div>

          </div>

        ))}

      </div>

    </div>
  );
}

export default ResumeHistory;