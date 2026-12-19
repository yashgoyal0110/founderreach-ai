"use client";

import { useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export interface GeminiCfg {
  api_key_configured: boolean;
  api_key_source: string;
  default_model: string;
  generation_model: string;
  evaluation_model: string;
  research_model: string;
  fallback_model: string;
  temperature: number;
  max_output_tokens: number;
  timeout_seconds: number;
  requests_per_minute_limit: number;
  enable_search_grounding: boolean;
  enable_url_context: boolean;
}

export function AdminGeminiCard({
  gemini,
  setGemini,
  availableModels,
  onSaved,
  onError,
}: {
  gemini: GeminiCfg;
  setGemini: (g: GeminiCfg) => void;
  availableModels: string[];
  onSaved: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [busy, setBusy] = useState(false);

  const modelChoices = Array.from(
    new Set([
      gemini.generation_model,
      gemini.evaluation_model,
      gemini.research_model,
      gemini.fallback_model,
      ...availableModels,
    ].filter(Boolean))
  );

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await apiRequest<GeminiCfg>("/admin/settings/gemini", {
        method: "PUT",
        body: JSON.stringify({
          ...gemini,
          default_model: gemini.generation_model,
          api_key: apiKeyInput.trim() || undefined,
        }),
      });
      setGemini(updated);
      setApiKeyInput("");
      onSaved("Saved multi-model Gemini routing configuration.");
    } catch (err) {
      onError(err instanceof ApiError ? err.detail : "Failed to save Gemini settings");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>Gemini Multi-Model Routing</CardTitle>
          <Badge tone={gemini.api_key_configured ? "green" : "amber"}>
            {gemini.api_key_configured ? `Key Active (${gemini.api_key_source})` : "API Key Missing"}
          </Badge>
        </div>
        <CardDescription>Assign dedicated Gemini models for Generation, Evaluation/Auditing, Company & People Research, and Fallback.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={save} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {(
              [
                ["generation_model", "Email Generation & Prompt Refine"],
                ["evaluation_model", "Auditing, Matching & Parsing"],
                ["research_model", "Companies & People Research"],
                ["fallback_model", "Automatic Fallback Model"],
              ] as const
            ).map(([field, label]) => (
              <div key={field}>
                <label className="text-[11px] font-medium text-muted-foreground">{label}</label>
                <select
                  value={gemini[field]}
                  onChange={(e) => setGemini({ ...gemini, [field]: e.target.value })}
                  className="mt-1 flex h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs focus:border-primary/60 focus:outline-none"
                >
                  {modelChoices.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </div>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="text-[11px] font-medium text-muted-foreground">Rotate API Key (optional)</label>
              <Input type="password" placeholder="AIza... (blank to keep)" value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} className="mt-1" />
            </div>
            <div>
              <label className="text-[11px] font-medium text-muted-foreground">Temperature</label>
              <Input type="number" step="0.1" value={gemini.temperature} onChange={(e) => setGemini({ ...gemini, temperature: Number(e.target.value) })} className="mt-1" />
            </div>
            <div>
              <label className="text-[11px] font-medium text-muted-foreground">Max Output Tokens</label>
              <Input type="number" value={gemini.max_output_tokens} onChange={(e) => setGemini({ ...gemini, max_output_tokens: Number(e.target.value) })} className="mt-1" />
            </div>
            <div>
              <label className="text-[11px] font-medium text-muted-foreground">RPM Rate Limit</label>
              <Input type="number" value={gemini.requests_per_minute_limit} onChange={(e) => setGemini({ ...gemini, requests_per_minute_limit: Number(e.target.value) })} className="mt-1" />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap gap-5 text-xs">
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={gemini.enable_search_grounding} onChange={(e) => setGemini({ ...gemini, enable_search_grounding: e.target.checked })} className="accent-primary" />
                Enable Google Search Grounding
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={gemini.enable_url_context} onChange={(e) => setGemini({ ...gemini, enable_url_context: e.target.checked })} className="accent-primary" />
                Enable URL Context
              </label>
            </div>
            <Button type="submit" size="sm" disabled={busy}>{busy ? "Saving..." : "Save Model Settings"}</Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
