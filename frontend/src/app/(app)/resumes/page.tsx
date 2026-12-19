"use client";

import { useEffect, useState } from "react";
import { Upload } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import type { CandidateProfile, ResumeRecord } from "@/lib/types";
import { AlertBanner, EmptyState } from "@/components/ui/primitives";
import { InlineLoader, KestrelLoader } from "@/components/ui/KestrelLoader";
import { ResumeProfileEditor } from "@/components/resumes/ResumeProfileEditor";
import { ResumeVersionList } from "@/components/resumes/ResumeVersionList";

export default function ResumesPage() {
  const [resumes, setResumes] = useState<ResumeRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [profileDraft, setProfileDraft] = useState<CandidateProfile | null>(null);
  const [skillsText, setSkillsText] = useState("");

  const pick = (r: ResumeRecord) => {
    setSelectedId(r.id);
    setProfileDraft(r.profile_data || null);
    setSkillsText((r.profile_data?.explicit_skills || r.profile_data?.skills || []).join(", "));
  };

  const load = async () => {
    const list = await apiRequest<ResumeRecord[]>("/resumes");
    setResumes(list);
    const chosen = (selectedId && list.find((r) => r.id === selectedId)) || list.find((r) => r.is_active) || list[0] || null;
    if (chosen) pick(chosen);
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(""); setNotice(""); setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const up = await apiRequest<ResumeRecord>("/resumes/upload", { method: "POST", body: form });
      setNotice(`Uploaded ${up.original_filename} (v${up.version_number}).`);
      await load();
      pick(up);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Upload failed");
    } finally {
      setUploading(false); e.target.value = "";
    }
  };

  const handleSave = async () => {
    if (!selectedId || !profileDraft) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const explicit = skillsText.split(",").map((s) => s.trim()).filter(Boolean);
      const updated: CandidateProfile = {
        ...profileDraft, explicit_skills: explicit,
        skills: Array.from(new Set([...explicit, ...(profileDraft.inferred_skills || [])])),
      };
      const res = await apiRequest<ResumeRecord>(`/resumes/${selectedId}/profile`, {
        method: "PATCH", body: JSON.stringify({ profile: updated, change_summary: "Manual correction" }),
      });
      setNotice(`Saved profile v${res.current_profile_version_number}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const selected = resumes.find((r) => r.id === selectedId) || null;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Resume Intelligence</h1>
          <p className="text-sm text-muted-foreground">Upload PDF or DOCX resumes, review extracted fields, and maintain versions.</p>
        </div>
        <label className="inline-flex h-9 cursor-pointer items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90">
          {uploading ? <InlineLoader /> : <Upload className="h-4 w-4" />}{uploading ? "Parsing..." : "Upload PDF / DOCX"}
          <input type="file" accept=".pdf,.docx" onChange={handleUpload} disabled={uploading} className="hidden" />
        </label>
      </div>
      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {notice && <AlertBanner tone="green" title="Success" message={notice} />}
      {selected?.parse_error && <AlertBanner tone="amber" title={`Status: ${selected.parse_status}`} message={selected.parse_error} />}
      {loading ? (
        <KestrelLoader label="Loading resumes..." />
      ) : resumes.length === 0 ? (
        <EmptyState title="No resumes uploaded" description="Upload a PDF or DOCX resume to extract your structured candidate profile." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <ResumeVersionList
            resumes={resumes} selectedId={selectedId} onSelect={pick}
            onActivate={(id) => apiRequest(`/resumes/${id}/activate`, { method: "POST" }).then(load)}
            onDelete={(id) => apiRequest(`/resumes/${id}`, { method: "DELETE" }).then(() => { setSelectedId(null); load(); })}
          />
          <ResumeProfileEditor
            profileDraft={profileDraft} setProfileDraft={setProfileDraft}
            skillsText={skillsText} setSkillsText={setSkillsText}
            versionNumber={selected?.current_profile_version_number ?? null}
            saving={saving} onSave={handleSave}
          />
        </div>
      )}
    </div>
  );
}
