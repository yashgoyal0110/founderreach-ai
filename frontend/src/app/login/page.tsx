"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Compass } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Password reset toggle
  const [resetMode, setResetMode] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetMsg, setResetMsg] = useState("");

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Invalid credentials");
    } finally {
      setBusy(false);
    }
  };

  const handleRequestReset = async () => {
    setError("");
    setResetMsg("");
    try {
      const res = await apiRequest<{ message: string; dev_reset_token?: string }>("/auth/password-reset/request", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setResetMsg(res.dev_reset_token ? `${res.message} Dev token: ${res.dev_reset_token}` : res.message);
      if (res.dev_reset_token) setResetToken(res.dev_reset_token);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Reset request failed");
    }
  };

  const handleConfirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({ token: resetToken, new_password: newPassword }),
      });
      setResetMsg("Password updated. You can now sign in.");
      setResetMode(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Reset confirmation failed");
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="flex items-center gap-2.5 mb-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-[#C2572B] to-[#E3834A] text-white shadow-sm">
              <Compass className="h-4 w-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight">Kestrel</span>
          </div>
          <CardTitle className="text-lg">{resetMode ? "Reset Password" : "Sign in to your workspace"}</CardTitle>
          <CardDescription>
            {resetMode ? "Request a reset token and set a new password." : "Enter the email and password provided by your administrator."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {error && <div className="mb-4 rounded-lg bg-rose-500/10 p-3 text-xs text-rose-600 dark:text-rose-300">{error}</div>}
          {resetMsg && <div className="mb-4 rounded-lg bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-300 break-all">{resetMsg}</div>}

          {!resetMode ? (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="text-xs font-medium text-muted-foreground">Email</label>
                <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required className="mt-1" />
              </div>
              <div>
                <label className="text-xs font-medium text-muted-foreground">Password</label>
                <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required className="mt-1" />
              </div>
              <Button type="submit" disabled={busy} className="w-full">
                {busy ? <><InlineLoader /> Signing in...</> : "Sign In"}
              </Button>
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <button type="button" onClick={() => setResetMode(true)} className="hover:text-primary">
                  Forgot password?
                </button>
                <span>Invite-only access</span>
              </div>
            </form>
          ) : (
            <form onSubmit={handleConfirmReset} className="space-y-3">
              <div>
                <label className="text-xs font-medium">Account Email</label>
                <div className="mt-1 flex gap-2">
                  <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
                  <Button type="button" variant="outline" onClick={handleRequestReset}>
                    Send Token
                  </Button>
                </div>
              </div>
              <div>
                <label className="text-xs font-medium">Reset Token</label>
                <Input value={resetToken} onChange={(e) => setResetToken(e.target.value)} required className="mt-1" />
              </div>
              <div>
                <label className="text-xs font-medium">New Password</label>
                <Input type="password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required className="mt-1" />
              </div>
              <Button type="submit" className="w-full">Update Password</Button>
              <button type="button" onClick={() => setResetMode(false)} className="w-full text-center text-xs text-muted-foreground hover:text-foreground">
                Back to sign in
              </button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
