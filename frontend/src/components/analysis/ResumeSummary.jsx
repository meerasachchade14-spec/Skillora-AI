import {
  FaUser,
  FaEnvelope,
  FaPhone,
  FaGraduationCap,
  FaBriefcase,
  FaMapMarkerAlt,
  FaIdCard,
  FaProjectDiagram,
  FaCode,
} from "react-icons/fa";

function ResumeSummary({ summary = {}, skills = [], extractedInfo = {} }) {
  const safeSummary = summary && typeof summary === "object" ? summary : {};
  const personal =
    (extractedInfo && typeof extractedInfo === "object" && (extractedInfo.personal || extractedInfo.basics)) || {};

  const resolvedName =
    (typeof safeSummary.name === "string" && safeSummary.name.trim()) ||
    (typeof personal.fullName === "string" && personal.fullName.trim()) ||
    (typeof personal.name === "string" && personal.name.trim()) ||
    "Not specified";

  const resolvedEmail =
    (typeof safeSummary.email === "string" && safeSummary.email.trim()) ||
    (typeof personal.email === "string" && personal.email.trim()) ||
    "Not specified";

  const resolvedPhone =
    (typeof safeSummary.phone === "string" && safeSummary.phone.trim()) ||
    (typeof personal.phone === "string" && personal.phone.trim()) ||
    "Not specified";

  const resolvedLocation =
    (typeof safeSummary.location === "string" && safeSummary.location.trim()) ||
    (typeof safeSummary.address === "string" && safeSummary.address.trim()) ||
    (typeof personal.address === "string" && personal.address.trim()) ||
    (typeof personal.location === "string" && personal.location.trim()) ||
    "Not specified";

  const resolvedProjects = (() => {
    if (typeof safeSummary.projects === "string" && safeSummary.projects.trim()) {
      return safeSummary.projects.trim();
    }
    if (Array.isArray(safeSummary.projectTitles) && safeSummary.projectTitles.length > 0) {
      return safeSummary.projectTitles.join(", ");
    }
    if (Array.isArray(extractedInfo?.projects) && extractedInfo.projects.length > 0) {
      const titles = extractedInfo.projects
        .map((p) => (typeof p === "object" ? p.title || p.name : p))
        .filter(Boolean);
      if (titles.length > 0) return titles.slice(0, 3).join(", ");
    }
    return "Not specified";
  })();

  const resolvedSkills = (() => {
    const raw =
      Array.isArray(safeSummary.skills) && safeSummary.skills.length > 0
        ? safeSummary.skills
        : Array.isArray(skills)
        ? skills
        : [];
    return raw
      .map((s) => (typeof s === "object" ? s?.name || s?.skill || "" : String(s || "")))
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 12);
  })();

  const professionalSummaryText = (() => {
    if (typeof safeSummary.professionalSummary === "string" && safeSummary.professionalSummary.trim()) {
      return safeSummary.professionalSummary.trim();
    }
    if (typeof safeSummary.summary === "string" && safeSummary.summary.trim()) {
      return safeSummary.summary.trim();
    }
    return "";
  })();

  const details = [
    {
      label: "Full Name",
      value: resolvedName,
      icon: FaUser,
    },
    {
      label: "Email",
      value: resolvedEmail,
      icon: FaEnvelope,
    },
    {
      label: "Phone",
      value: resolvedPhone,
      icon: FaPhone,
    },
    {
      label: "Education",
      value: (typeof safeSummary.education === "string" && safeSummary.education.trim()) || "Not specified",
      icon: FaGraduationCap,
    },
    {
      label: "Experience",
      value:
        (typeof safeSummary.experience === "string" && safeSummary.experience.trim()) ||
        "Fresher / No experience listed",
      icon: FaBriefcase,
    },
    {
      label: "Location",
      value: resolvedLocation,
      icon: FaMapMarkerAlt,
    },
    {
      label: "Projects",
      value: resolvedProjects,
      icon: FaProjectDiagram,
      fullWidth: true,
    },
  ];

  return (
    <div className="bg-white rounded-[28px] border border-slate-200 shadow-sm p-6 md:p-8">

      {/* HEADER */}
      <div className="flex items-center gap-3 mb-8">

        <div className="w-11 h-11 rounded-2xl bg-blue-50 flex items-center justify-center">
          <FaIdCard className="text-blue-600 text-lg" />
        </div>

        <div>

          <h2 className="text-2xl font-black text-slate-900">
            Resume Summary
          </h2>

          <p className="text-sm text-slate-500 mt-1">
            Personal and profile information extracted from your resume
          </p>

        </div>

      </div>

      {/* INFORMATION GRID */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">

        {details.map((item, index) => {

          const Icon = item.icon;

          return (

            <div
              key={index}
              className={`group flex items-center gap-4 rounded-2xl border border-slate-200 p-4 hover:border-blue-300 hover:bg-blue-50/40 transition-all duration-300 ${
                item.fullWidth ? "md:col-span-2" : ""
              }`}
            >

              <div className="w-11 h-11 shrink-0 rounded-xl bg-slate-50 group-hover:bg-blue-100 flex items-center justify-center transition">

                <Icon className="text-blue-600" />

              </div>

              <div className="min-w-0">

                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  {item.label}
                </p>

                <h3 className="font-bold text-slate-800 mt-1 break-words">
                  {item.value}
                </h3>

              </div>

            </div>

          );

        })}

      </div>

      {/* KEY SKILLS */}
      {resolvedSkills.length > 0 && (
        <div className="mt-6 rounded-2xl border border-slate-200 bg-slate-50/70 p-4 md:p-5">
          <div className="flex items-center gap-2 mb-3">
            <FaCode className="text-blue-600 text-sm" />
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Extracted Key Skills
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {resolvedSkills.map((skill, idx) => (
              <span
                key={idx}
                className="px-3 py-1 rounded-full bg-white border border-blue-100 text-blue-700 text-xs font-bold shadow-xs"
              >
                {skill}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* PROFESSIONAL SUMMARY */}
      <div className="mt-8 rounded-2xl bg-gradient-to-br from-blue-50 to-sky-50 border border-blue-100 p-6">

        <div className="flex items-center gap-3 mb-4">

          <div className="w-10 h-10 rounded-xl bg-white flex items-center justify-center shadow-sm">

            <FaUser className="text-blue-600" />

          </div>

          <div>

            <h3 className="font-black text-slate-900">
              Professional Summary
            </h3>

            <p className="text-xs text-slate-500 mt-1">
              AI-generated profile overview based on your resume
            </p>

          </div>

        </div>

        <p className="text-sm text-slate-700 leading-7">
          {professionalSummaryText ||
            "Upload or build a resume to automatically generate a personalized summary from your skills, education, experience, and projects."}
        </p>

      </div>

    </div>
  );
}

export default ResumeSummary;
