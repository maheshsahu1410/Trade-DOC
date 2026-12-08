"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthShell, Field } from "@/components/auth-shell";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { fetchMe, register } from "@/lib/api";
import { setSession } from "@/lib/auth";

function RegisterContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirect = searchParams.get("redirect") || "/trades";
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    organization_name: "",
    swift_bic: "",
    bank_code: "",
    branch_name: "",
    password: "",
    confirm: "",
    employee_trade_visibility: "assigned",
    admin_sees_all_trades: true,
    require_maker_checker: true,
    employees_can_invite: false,
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function set(key, value) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function onSubmit(e) {
    e.preventDefault();
    setError("");
    if (form.password !== form.confirm) {
      setError("Passwords do not match");
      return;
    }
    setLoading(true);
    try {
      await register({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        organization_name: form.organization_name.trim(),
        swift_bic: form.swift_bic.trim() || undefined,
        bank_code: form.bank_code.trim() || undefined,
        branch_name: form.branch_name.trim() || undefined,
        password: form.password,
        employee_trade_visibility: form.employee_trade_visibility,
        admin_sees_all_trades: form.admin_sees_all_trades,
        require_maker_checker: form.require_maker_checker,
        employees_can_invite: form.employees_can_invite,
      });
      const me = await fetchMe();
      if (me.memberships?.[0]) {
        setSession({ org_id: me.memberships[0].organization_id });
      }
      router.replace(redirect);
    } catch (err) {
      setError(err.message || "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  const loginHref = redirect && redirect !== "/trades" ? `/login?redirect=${encodeURIComponent(redirect)}` : "/login";

  return (
    <AuthShell
      title="Create account"
      subtitle="Register your organization as owner — configure who sees which trades"
      footer={
        <>
          Already have an account?{" "}
          <Link href={loginHref} className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4 animate-in-up">
        <Field label="Full name" id="full_name">
          <Input
            id="full_name"
            required
            value={form.full_name}
            onChange={(e) => set("full_name", e.target.value)}
          />
        </Field>
        <Field label="Work email" id="email">
          <Input
            id="email"
            type="email"
            required
            value={form.email}
            onChange={(e) => set("email", e.target.value)}
          />
        </Field>
        <Field label="Bank / Organization name" id="organization_name">
          <Input
            id="organization_name"
            required
            placeholder="e.g. Standard Chartered Bank (Singapore)"
            value={form.organization_name}
            onChange={(e) => set("organization_name", e.target.value)}
          />
        </Field>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Field label="Bank SWIFT BIC (Optional)" id="swift_bic">
            <Input
              id="swift_bic"
              placeholder="e.g. SCBLSGSGXXX"
              value={form.swift_bic}
              onChange={(e) => set("swift_bic", e.target.value.toUpperCase())}
            />
          </Field>
          <Field label="Branch / Bank Code (Optional)" id="bank_code">
            <Input
              id="bank_code"
              placeholder="e.g. BNK-SG-001"
              value={form.bank_code}
              onChange={(e) => set("bank_code", e.target.value.toUpperCase())}
            />
          </Field>
        </div>

        <div className="rounded-xl border border-border/80 bg-muted/20 p-4 space-y-3">
          <p className="text-sm font-semibold text-foreground">Access policy</p>
          <p className="text-xs text-muted-foreground">
            You can change these later in Settings. Defaults keep employee data private per trade.
          </p>
          <div className="space-y-2">
            <Label htmlFor="visibility">Employee trade visibility</Label>
            <select
              id="visibility"
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
              value={form.employee_trade_visibility}
              onChange={(e) => set("employee_trade_visibility", e.target.value)}
            >
              <option value="assigned">Assigned / created trades only</option>
              <option value="all">All organization trades</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.admin_sees_all_trades}
              onChange={(e) => set("admin_sees_all_trades", e.target.checked)}
            />
            Admins see all trades
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.require_maker_checker}
              onChange={(e) => set("require_maker_checker", e.target.checked)}
            />
            Require maker–checker (four eyes)
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.employees_can_invite}
              onChange={(e) => set("employees_can_invite", e.target.checked)}
            />
            Employees can invite teammates
          </label>
        </div>

        <Field label="Password" id="password">
          <Input
            id="password"
            type="password"
            required
            minLength={8}
            value={form.password}
            onChange={(e) => set("password", e.target.value)}
          />
          <p className="text-xs text-muted-foreground">Min 8 chars with upper, lower, and a digit</p>
        </Field>
        <Field label="Confirm password" id="confirm">
          <Input
            id="confirm"
            type="password"
            required
            value={form.confirm}
            onChange={(e) => set("confirm", e.target.value)}
          />
        </Field>
        <p className="text-xs text-muted-foreground">
          By creating an account you agree to use TradeDoc for authorized trade-document processing only.
        </p>
        {error ? <Alert variant="destructive">{error}</Alert> : null}
        {loading ? (
          <div className="h-1.5 overflow-hidden rounded-full bg-muted">
            <div className="h-full w-2/3 animate-pulse rounded-full bg-primary" />
          </div>
        ) : null}
        <Button type="submit" className="w-full" disabled={loading}>
          {loading ? "Creating organization…" : "Create organization"}
        </Button>
      </form>
    </AuthShell>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={null}>
      <RegisterContent />
    </Suspense>
  );
}
