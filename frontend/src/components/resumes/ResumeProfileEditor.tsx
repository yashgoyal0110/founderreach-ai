"use client";

import type { CandidateProfile } from "@/lib/types";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";

export function ResumeProfileEditor({
  profileDraft,
  setProfileDraft,
  skillsText,
  setSkillsText,
  versionNumber,
  saving,
  onSave,
}: {
  profileDraft: CandidateProfile | null;
  setProfileDraft: (p: CandidateProfile) => void;
  skillsText: string;
  setSkillsText: (s: string) => void;
  versionNumber: number | null;
  saving: boolean;
  onSave: () => void;
}) {
  return (
    <Card className="lg:col-span-2">
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <div>
          <CardTitle>Extracted Candidate Profile {versionNumber ? `(v${versionNumber})` : ""}</CardTitle>
          <CardDescription>Verify and edit extracted fields. Campaigns lock the profile version.</CardDescription>
        </div>
        <Button onClick={onSave} disabled={saving || !profileDraft} size="sm">
          {saving ? "Saving..." : "Save Corrections"}
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {profileDraft ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              {(["name", "email", "location", "phone", "github_url", "linkedin_url"] as const).map((field) => (
                <div key={field}>
                  <label className="text-xs font-medium capitalize">{field.replace(/_/g, " ")}</label>
                  <Input
                    value={profileDraft[field] || ""}
                    onChange={(e) => setProfileDraft({ ...profileDraft, [field]: e.target.value })}
                    className="mt-1"
                  />
                </div>
              ))}
            </div>
            <div>
              <label className="text-xs font-medium">Professional Summary</label>
              <Textarea
                value={profileDraft.professional_summary || ""}
                onChange={(e) => setProfileDraft({ ...profileDraft, professional_summary: e.target.value })}
                className="mt-1"
              />
            </div>
            <div>
              <label className="text-xs font-medium">Explicit Skills (comma-separated, strictly from resume)</label>
              <Input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} className="mt-1" />
              {(profileDraft.inferred_skills || []).length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                  <span>Inferred:</span>
                  {profileDraft.inferred_skills.map((sk) => <Badge key={sk} tone="blue">{sk}</Badge>)}
                </div>
              )}
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-md border border-border p-3 text-xs">
                <p className="font-semibold uppercase tracking-wide text-muted-foreground">Experience ({profileDraft.experience.length})</p>
                <div className="mt-2 space-y-2">
                  {profileDraft.experience.length === 0 ? <p className="text-muted-foreground">None extracted.</p> : profileDraft.experience.map((ex, i) => (
                    <div key={i} className="border-b border-border pb-2 last:border-0">
                      <p className="font-medium">{ex.role} · {ex.company}</p>
                      <p className="text-muted-foreground">{ex.start_date} – {ex.end_date}</p>
                      <p className="mt-0.5">{ex.description}</p>
                    </div>
                  ))}
                </div>
              </div>
              <div className="rounded-md border border-border p-3 text-xs">
                <p className="font-semibold uppercase tracking-wide text-muted-foreground">Projects ({profileDraft.projects.length})</p>
                <div className="mt-2 space-y-2">
                  {profileDraft.projects.length === 0 ? <p className="text-muted-foreground">None extracted.</p> : profileDraft.projects.map((pr, i) => (
                    <div key={i} className="border-b border-border pb-2 last:border-0">
                      <p className="font-medium">{pr.name}</p>
                      <p className="mt-0.5">{pr.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">Select a resume version to inspect its structured profile.</p>
        )}
      </CardContent>
    </Card>
  );
}
