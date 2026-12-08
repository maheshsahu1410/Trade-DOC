"use client";

import { useState } from "react";
import Link from "next/link";
import { AuthShell, Field } from "@/components/auth-shell";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { forgotPassword } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState(false);
  const [resetUrl, setResetUrl] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await forgotPassword(email.trim());
      setResetUrl(res.reset_url || "");
      setDone(true);
    } catch (err) {
      setError(err.message || "Request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthShell
      title="Forgot password"
      subtitle="We’ll email a reset link if the account exists"
      footer={
        <Link href="/login" className="font-medium text-primary hover:underline">
          Back to sign in
        </Link>
      }
    >
      {done ? (
        <div className="space-y-3 text-sm">
          <Alert variant="success">
            If that email exists, a reset link has been sent. Check your inbox
            {resetUrl ? " (or use the local link below in development)." : "."}
          </Alert>
          {resetUrl ? (
            <Alert>
              <p className="mb-2 text-xs text-muted-foreground">Development reset link:</p>
              <Link href={resetUrl} className="break-all font-medium text-primary hover:underline">
                {resetUrl}
              </Link>
            </Alert>
          ) : null}
          <Link href="/login" className="inline-block font-medium text-primary hover:underline">
            Return to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <Field label="Work email" id="email">
            <Input
              id="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          {error ? <Alert variant="destructive">{error}</Alert> : null}
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? "Sending…" : "Send reset link"}
          </Button>
        </form>
      )}
    </AuthShell>
  );
}
