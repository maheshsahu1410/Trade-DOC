"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AuthShell, Field } from "@/components/auth-shell";
import { PasswordInput } from "@/components/password-input";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { changePassword, fetchMe, keepPassword } from "@/lib/api";
import { clearSession, isAuthenticated } from "@/lib/auth";

export default function ChoosePasswordPage() {
  const router = useRouter();
  const [mode, setMode] = useState("ask"); // ask | change
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function run() {
      if (!isAuthenticated()) {
        clearSession();
        router.replace("/login");
        return;
      }
      try {
        const me = await fetchMe();
        if (cancelled) return;
        if (!me.must_choose_password) {
          router.replace("/");
          return;
        }
        setReady(true);
      } catch {
        if (cancelled) return;
        clearSession();
        router.replace("/login");
      }
    }
    void run();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function onKeep() {
    setBusy(true);
    setError("");
    try {
      await keepPassword();
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save choice");
    } finally {
      setBusy(false);
    }
  }

  async function onChange(e) {
    e.preventDefault();
    setError("");
    if (next !== confirm) {
      setError("New passwords do not match");
      return;
    }
    setBusy(true);
    try {
      await changePassword(current, next);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
        Checking session…
      </div>
    );
  }

  if (mode === "change") {
    return (
      <AuthShell
        title="Change password"
        subtitle="Choose a new password for your account. You’ll only be asked this once."
      >
        <form onSubmit={onChange} className="space-y-4">
          <Field label="Current password" id="current">
            <PasswordInput
              id="current"
              autoComplete="current-password"
              required
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
          </Field>
          <Field label="New password" id="next">
            <PasswordInput
              id="next"
              autoComplete="new-password"
              required
              minLength={8}
              value={next}
              onChange={(e) => setNext(e.target.value)}
            />
          </Field>
          <Field label="Confirm new password" id="confirm">
            <PasswordInput
              id="confirm"
              autoComplete="new-password"
              required
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </Field>
          <p className="text-xs text-muted-foreground">
            Min 8 characters with upper, lower, and a digit.
          </p>
          {error ? <Alert variant="destructive">{error}</Alert> : null}
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button
              type="button"
              variant="outline"
              className="w-full"
              disabled={busy}
              onClick={() => {
                setMode("ask");
                setError("");
              }}
            >
              Back
            </Button>
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? "Saving…" : "Save new password"}
            </Button>
          </div>
        </form>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Welcome"
      subtitle="This is your first sign-in. Keep the password your admin set, or choose a new one now."
    >
      <div className="space-y-3">
        {error ? <Alert variant="destructive">{error}</Alert> : null}
        <Button className="w-full" disabled={busy} onClick={() => setMode("change")}>
          Change password
        </Button>
        <Button variant="outline" className="w-full" disabled={busy} onClick={onKeep}>
          {busy ? "Saving…" : "Keep current password"}
        </Button>
        <p className="text-center text-xs text-muted-foreground">
          You won’t see this prompt again after you choose.
        </p>
      </div>
    </AuthShell>
  );
}
