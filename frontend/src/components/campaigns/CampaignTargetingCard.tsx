"use client";

import type { CampaignConfig } from "@/lib/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";
import { TagInput } from "@/components/ui/TagInput";

const GEO_SUGGESTIONS = ["United States", "India", "United Kingdom", "Germany", "Canada", "Singapore", "Europe", "Remote"];
const STAGE_SUGGESTIONS = ["Seed", "Series A", "Series B", "Pre-Seed"];
const CONTACT_SUGGESTIONS = [
  "CTO", "CEO", "Founder", "VP Engineering", "Head of Engineering",
  "Engineering Manager", "Hiring Manager", "Talent Acquisition", "Technical Recruiter", "HR / People",
];
const ROLE_SUGGESTIONS = ["Backend Engineer", "Full Stack Engineer", "GenAI Engineer", "Robotics Engineer", "ML Engineer", "SDE Intern"];

export function CampaignTargetingCard({
  config,
  setConfig,
}: {
  config: CampaignConfig;
  setConfig: (c: CampaignConfig) => void;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Targeting & Audience</CardTitle>
        <CardDescription>Click quick suggestions or type and press Enter to add tags.</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid gap-5 md:grid-cols-2">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-muted-foreground">Geographies</label>
            <TagInput
              values={config.geographies}
              onChange={(geographies) => setConfig({ ...config, geographies })}
              placeholder="Add countries, cities, or Remote..."
              suggestions={GEO_SUGGESTIONS}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-muted-foreground">Target Roles</label>
            <TagInput
              values={config.target_roles}
              onChange={(target_roles) => setConfig({ ...config, target_roles })}
              placeholder="Add target roles..."
              suggestions={ROLE_SUGGESTIONS}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-muted-foreground">Industries</label>
            <TagInput
              values={config.industries}
              onChange={(industries) => setConfig({ ...config, industries })}
              placeholder="e.g. Robotics, Generative AI, DevTools..."
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-muted-foreground">Company Stages</label>
            <TagInput
              values={config.company_stages}
              onChange={(company_stages) => setConfig({ ...config, company_stages })}
              placeholder="Add funding stages..."
              suggestions={STAGE_SUGGESTIONS}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-muted-foreground">Decision-Makers</label>
            <TagInput
              values={config.target_contacts}
              onChange={(target_contacts) => setConfig({ ...config, target_contacts })}
              placeholder="Add contact titles..."
              suggestions={CONTACT_SUGGESTIONS}
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-muted-foreground">Technologies & Focus</label>
            <TagInput
              values={config.technologies}
              onChange={(technologies) => setConfig({ ...config, technologies })}
              placeholder="e.g. Python, ROS2, PyTorch, MuJoCo..."
            />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
