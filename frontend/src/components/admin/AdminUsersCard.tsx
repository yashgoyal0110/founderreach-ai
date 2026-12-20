"use client";

import { Fragment, useState } from "react";
import { Eye, EyeOff, KeyRound } from "lucide-react";
import { ApiError, apiRequest } from "@/lib/api";
import { AlertBanner, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";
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
  const [pwdUserId, setPwdUserId] = useState<string | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [pwdSaving, setPwdSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const patchUser = async (id: string, body: Record<string, unknown>) => {
    setBusyId(id);
    setError("");
    try {
      await apiRequest(`/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
      onReload();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not update user");
    } finally {
      setBusyId(null);
    }
  };

  const openPasswordForm = (id: string) => {
    setError("");
    setNotice("");
    setPwdUserId((cur) => (cur === id ? null : id));
    setNewPassword("");
    setShowPassword(false);
  };

  const submitPasswordChange = async (user: AdminUser) => {
    setError("");
    setNotice("");
    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setPwdSaving(true);
    try {
      await apiRequest(`/admin/users/${user.id}/password`, {
        method: "POST",
        body: JSON.stringify({ new_password: newPassword }),
      });
      setNotice(`Password updated for ${user.email}.`);
      setPwdUserId(null);
      setNewPassword("");
      setShowPassword(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not update password");
    } finally {
      setPwdSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <AdminAddUserCard onCreated={onReload} />
      <Card>
      <CardHeader><CardTitle>Users & Full Access Controls ({users.length})</CardTitle></CardHeader>
      <CardContent className="space-y-3 overflow-x-auto">
        {error && <AlertBanner tone="red" title="Error" message={error} />}
        {notice && <AlertBanner tone="green" title="Success" message={notice} />}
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
              <Fragment key={u.id}>
                <tr>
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
                    <div className="inline-flex items-center justify-end gap-2">
                      <Button variant="outline" size="sm" disabled={busyId === u.id} onClick={() => openPasswordForm(u.id)}>
                        <KeyRound className="h-3.5 w-3.5" />Password
                      </Button>
                      <Button variant="outline" size="sm" disabled={busyId === u.id} onClick={() => patchUser(u.id, { is_active: !u.is_active })}>
                        {u.is_active ? "Disable" : "Enable"}
                      </Button>
                    </div>
                  </td>
                </tr>
                {pwdUserId === u.id && (
                  <tr className="bg-muted/35">
                    <td colSpan={7} className="px-3 py-3">
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          submitPasswordChange(u);
                        }}
                        className="flex flex-wrap items-center justify-between gap-3"
                      >
                        <div className="text-xs text-muted-foreground">
                          Set new password for <span className="font-medium text-foreground">{u.email}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="relative">
                            <Input
                              type={showPassword ? "text" : "password"}
                              placeholder="New password (min 8 chars)"
                              aria-label={`New password for ${u.email}`}
                              value={newPassword}
                              onChange={(e) => setNewPassword(e.target.value)}
                              minLength={8}
                              required
                              className="h-8 w-64 pr-8 text-xs"
                            />
                            <button
                              type="button"
                              onClick={() => setShowPassword((s) => !s)}
                              aria-label={showPassword ? "Hide password" : "Show password"}
                              className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                            >
                              {showPassword ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                            </button>
                          </div>
                          <Button type="submit" size="sm" disabled={pwdSaving}>
                            {pwdSaving ? <InlineLoader /> : null}{pwdSaving ? "Updating..." : "Update Password"}
                          </Button>
                          <Button type="button" variant="ghost" size="sm" disabled={pwdSaving} onClick={() => setPwdUserId(null)}>
                            Cancel
                          </Button>
                        </div>
                      </form>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
    </div>
  );
}
