"use client";

import { useState } from "react";
import { apiRequest } from "@/lib/api";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { AdminAddUserCard } from "@/components/admin/AdminAddUserCard";

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  daily_send_limit: number;
  campaign_count: number;
  sent_email_count: number;
  total_tokens_used: number;
}

export function AdminUsersCard({ users, onReload }: { users: AdminUser[]; onReload: () => void }) {
  const [busyId, setBusyId] = useState<string | null>(null);

  const patchUser = async (id: string, body: Record<string, unknown>) => {
    setBusyId(id);
    try {
      await apiRequest(`/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
      onReload();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      <AdminAddUserCard onCreated={onReload} />
      <Card>
      <CardHeader><CardTitle>Users & Full Access Controls ({users.length})</CardTitle></CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-border text-left text-xs text-muted-foreground">
            <tr>
              <th className="py-2 pr-3">User</th>
              <th className="py-2 pr-3">Role</th>
              <th className="py-2 pr-3">Daily Limit</th>
              <th className="py-2 pr-3">Campaigns</th>
              <th className="py-2 pr-3">Sent</th>
              <th className="py-2 pr-3">Tokens</th>
              <th className="py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="py-2.5 pr-3">
                  <div className="font-medium">{u.full_name}</div>
                  <div className="text-xs text-muted-foreground">{u.email}</div>
                </td>
                <td className="py-2.5 pr-3">
                  <select
                    value={u.role}
                    disabled={busyId === u.id}
                    onChange={(e) => patchUser(u.id, { role: e.target.value })}
                    className="h-8 rounded-md border border-border bg-background px-2 text-xs"
                  >
                    <option value="user">user</option>
                    <option value="super_admin">super_admin</option>
                  </select>
                </td>
                <td className="py-2.5 pr-3">
                  <Input
                    type="number"
                    min={1}
                    max={200}
                    defaultValue={u.daily_send_limit}
                    onBlur={(e) => {
                      const val = Number(e.target.value);
                      if (val >= 1 && val <= 200 && val !== u.daily_send_limit) patchUser(u.id, { daily_send_limit: val });
                    }}
                    className="h-8 w-20 text-xs"
                  />
                </td>
                <td className="py-2.5 pr-3">{u.campaign_count}</td>
                <td className="py-2.5 pr-3">{u.sent_email_count}</td>
                <td className="py-2.5 pr-3">{u.total_tokens_used.toLocaleString()}</td>
                <td className="py-2.5 text-right">
                  <Button variant="outline" size="sm" disabled={busyId === u.id} onClick={() => patchUser(u.id, { is_active: !u.is_active })}>
                    {u.is_active ? "Disable" : "Enable"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
    </div>
  );
}
