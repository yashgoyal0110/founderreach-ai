"use client";

import { useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";

export interface WritingPolicyState {
  version_number: number;
  system_prompt: string;
  min_word_count: number;
  max_word_count: number;
  forbidden_phrases: string[];
  disallow_em_dash: boolean;
  default_tone: string;
  min_accuracy_score: number;
  min_personalization_score: number;
  min_style_score: number;
  max_regeneration_attempts: number;
}

export function AdminPolicyCard({
  policy,
  setPolicy,
  onSaved,
  onError,
}: {
  policy: WritingPolicyState;
  setPolicy: (p: WritingPolicyState) => void;
  onSaved: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [notes, setNotes] = useState("Updated global writing rules");
  const [busy, setBusy] = useState(false);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await apiRequest<WritingPolicyState>("/admin/writing-policy", {
        method: "PUT",
        body: JSON.stringify({ ...policy, change_notes: notes }),
      });
      setPolicy(res);
      onSaved(`Published global writing policy v${res.version_number}.`);
    } catch (err) {
      onError(err instanceof ApiError ? err.detail : "Failed to save writing policy");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Versioned Global Writing Policy (Active: v{policy.version_number})</CardTitle>
        <CardDescription>All changes create a new immutable prompt version.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={save} className="space-y-3">
          <div>
            <label className="text-xs font-medium">Global System Prompt</label>
            <Textarea rows={4} value={policy.system_prompt} onChange={(e) => setPolicy({ ...policy, system_prompt: e.target.value })} className="mt-1" />
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div><label className="text-xs font-medium">Min Words</label><Input type="number" value={policy.min_word_count} onChange={(e) => setPolicy({ ...policy, min_word_count: Number(e.target.value) })} className="mt-1" /></div>
            <div><label className="text-xs font-medium">Max Words</label><Input type="number" value={policy.max_word_count} onChange={(e) => setPolicy({ ...policy, max_word_count: Number(e.target.value) })} className="mt-1" /></div>
            <div><label className="text-xs font-medium">Max Retries (1-3)</label><Input type="number" min={1} max={3} value={policy.max_regeneration_attempts} onChange={(e) => setPolicy({ ...policy, max_regeneration_attempts: Number(e.target.value) })} className="mt-1" /></div>
          </div>
          <div>
            <label className="text-xs font-medium">Forbidden Phrases (comma-separated)</label>
            <Textarea rows={2} value={policy.forbidden_phrases.join(", ")} onChange={(e) => setPolicy({ ...policy, forbidden_phrases: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} className="mt-1" />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={policy.disallow_em_dash} onChange={(e) => setPolicy({ ...policy, disallow_em_dash: e.target.checked })} />
              Strictly forbid em dashes (— / --)
            </label>
            <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Version change notes" className="max-w-xs" />
            <Button type="submit" size="sm" disabled={busy}>{busy ? "Publishing..." : "Publish New Version"}</Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
