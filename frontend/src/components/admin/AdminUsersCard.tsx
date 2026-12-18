"use client";

import { Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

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

export function AdminUsersCard({ users, onToggle }: { users: AdminUser[]; onToggle: (u: AdminUser) => void }) {
  return (
    <Card>
      <CardHeader><CardTitle>User Management ({users.length})</CardTitle></CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-border text-left text-xs text-muted-foreground">
            <tr>
              <th className="py-2 pr-3">User</th>
              <th className="py-2 pr-3">Role</th>
              <th className="py-2 pr-3">Campaigns</th>
              <th className="py-2 pr-3">Sent</th>
              <th className="py-2 pr-3">Tokens</th>
              <th className="py-2 text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="py-2.5 pr-3">
                  <div className="font-medium">{u.full_name}</div>
                  <div className="text-xs text-muted-foreground">{u.email}</div>
                </td>
                <td className="py-2.5 pr-3 text-xs">{u.role}</td>
                <td className="py-2.5 pr-3">{u.campaign_count}</td>
                <td className="py-2.5 pr-3">{u.sent_email_count}</td>
                <td className="py-2.5 pr-3">{u.total_tokens_used.toLocaleString()}</td>
                <td className="py-2.5 text-right">
                  <Button variant="outline" size="sm" onClick={() => onToggle(u)}>
                    {u.is_active ? "Disable" : "Enable"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}
