"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthShell, Field } from "@/components/auth-shell";
import { PasswordInput } from "@/components/password-input";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { fetchMe, login } from "@/lib/api";
import { setSession } from "@/lib/auth";
import { useRedirectIfAuthed } from "@/lib/use-redirect-if-authed";

function LoginContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirect = searchParams.get("redirect") || "/";
  useRedirectIfAuthed(redirect);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email.trim(), password);
      const me = await fetchMe();
      if (me.memberships?.[0]) {
        setSession({ org_id: me.memberships[0].organization_id });
      }
      router.replace(me.must_choose_password ? "/choose-password" : redirect);
    } catch (err) {
      setError(err.message || "Login failed");
    } finally {
      setLoading(false);
    }
  }

  const registerHref = redirect && redirect !== "/" ? `/register?redirect=${encodeURIComponent(redirect)}` : "/register";

  return (
    <AuthShell
      title="Sign in"
      subtitle="Access your organization’s LC document workbench"
      footer={
        <>
          No account?{" "}
          <Link href={registerHref} className="font-medium text-primary hover:underline">
            Create organization
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4">
        {redirect.includes("/trades/join") ? (
          <div className="rounded-lg border border-primary/30 bg-primary/5 p-3 text-xs text-foreground mb-2">
            <strong>Bilateral Trade Invitation:</strong> Sign in with your Seller's Bank account, or click <strong>"Create organization"</strong> below to register your bank.
          </div>
        ) : null}
        <Field label="Work email" id="email">
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password" id="password">
          <PasswordInput
            id="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <div className="flex justify-end">
          <Link href="/forgot-password" className="text-xs font-medium text-primary hover:underline">
            Forgot password?
          </Link>
        </div>
        {error ? <Alert variant="destructive">{error}</Alert> : null}
        <Button type="submit" className="w-full" disabled={loading}>
          {loading ? "Signing in…" : "Sign in"}
        </Button>
      </form>
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginContent />
    </Suspense>
  );
}
