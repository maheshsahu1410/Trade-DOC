"use client";

import { useCallback, useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { PasswordInput } from "@/components/password-input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { inviteOrgMember, listOrgRoles } from "@/lib/api";

const FALLBACK_ROLES = [
  { id: "operator", label: "Operator — upload / process", system: true },
  { id: "reviewer", label: "Reviewer — approve", system: true },
  { id: "admin", label: "Admin — manage org", system: true },
];

export function InviteEmployeeForm({ canInviteOwner = false, rolesRefreshKey = 0, onInvited }) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("operator");
  const [roleOptions, setRoleOptions] = useState(FALLBACK_ROLES);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [tempPassword, setTempPassword] = useState("");

  const loadRoles = useCallback(async () => {
    try {
      const rows = await listOrgRoles();
      if (Array.isArray(rows) && rows.length) {
        setRoleOptions(rows.map((r) => ({ id: r.id, label: r.label || r.name, system: !!r.system })));
        return;
      }
    } catch {
      /* older API */
    }
    const fallback = [...FALLBACK_ROLES];
    if (canInviteOwner) fallback.push({ id: "owner", label: "Owner", system: true });
    setRoleOptions(fallback);
  }, [canInviteOwner]);

  useEffect(() => {
    void loadRoles();
  }, [loadRoles, rolesRefreshKey]);

  useEffect(() => {
    if (!roleOptions.some((r) => r.id === role)) {
      setRole(roleOptions[0]?.id || "operator");
    }
  }, [roleOptions, role]);

  async function onSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    setErr("");
    setTempPassword("");
    try {
      const payload = {
        full_name: fullName.trim(),
        email: email.trim(),
        role,
      };
      if (password.trim()) payload.password = password.trim();
      const res = await inviteOrgMember(payload);
      const shown = res.role_label || res.role;
      setMsg(
        res.created_new_user
          ? password.trim()
            ? `Invited ${res.email} as ${shown} with the password you set.`
            : `Invited ${res.email} as ${shown}. Share the temporary password below.`
          : `Added existing user ${res.email} as ${shown}.`
      );
      if (res.temporary_password) setTempPassword(res.temporary_password);
      setFullName("");
      setEmail("");
      setPassword("");
      setRole("operator");
      onInvited?.(res);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Invite failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="space-y-3" onSubmit={onSubmit}>
      <div className="space-y-2">
        <Label htmlFor="inviteName">Full name</Label>
        <Input
          id="inviteName"
          required
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          placeholder="Priya Sharma"
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="inviteEmail">Work email</Label>
        <Input
          id="inviteEmail"
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="priya@bank.example"
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="invitePassword">Password</Label>
        <PasswordInput
          id="invitePassword"
          autoComplete="new-password"
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Leave blank to auto-generate"
        />
        <p className="text-xs text-muted-foreground">
          Optional. Min 8 chars with upper, lower, and a digit. Blank = temporary password.
        </p>
      </div>
      <div className="space-y-2">
        <Label>Role</Label>
        <Select value={role} onValueChange={setRole}>
          <SelectTrigger>
            <SelectValue placeholder="Select role" />
          </SelectTrigger>
          <SelectContent>
            {roleOptions.map((r) => (
              <SelectItem key={r.id} value={r.id}>
                {r.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      {msg ? <Alert variant="success">{msg}</Alert> : null}
      {tempPassword ? (
        <Alert>
          Temporary password: <span className="font-mono font-semibold">{tempPassword}</span>
        </Alert>
      ) : null}
      {err ? <Alert variant="destructive">{err}</Alert> : null}
      <Button type="submit" disabled={busy || !fullName.trim() || !email.trim()}>
        <UserPlus className="h-4 w-4" />
        {busy ? "Adding…" : "Add employee"}
      </Button>
    </form>
  );
}
