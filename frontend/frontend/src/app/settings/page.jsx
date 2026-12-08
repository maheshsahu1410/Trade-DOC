"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { changePassword, getOrgSettings, updateOrgSettings } from "@/lib/api";
import { PageHeading } from "@/components/info-tip";
import { CustomRolesManager } from "@/components/custom-roles-manager";
import { EmployeesList } from "@/components/employees-list";
import { InviteEmployeeForm } from "@/components/invite-employee-form";

function SettingsInner({ user }) {
  const membership = user?.memberships?.[0];
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [rbac, setRbac] = useState(null);
  const [rbacMsg, setRbacMsg] = useState("");
  const [rbacErr, setRbacErr] = useState("");
  const [rbacBusy, setRbacBusy] = useState(false);
  const [membersKey, setMembersKey] = useState(0);
  const [rolesKey, setRolesKey] = useState(0);
  const canEditRbac = ["owner", "admin"].includes(membership?.role);
  const isOwner = membership?.role === "owner";

  const [orgProfile, setOrgProfile] = useState({
    name: "",
    swift_bic: "",
    bank_code: "",
    branch_name: "",
    contact_email: "",
  });
  const [profileMsg, setProfileMsg] = useState("");
  const [profileErr, setProfileErr] = useState("");
  const [profileBusy, setProfileBusy] = useState(false);

  useEffect(() => {
    void (async () => {
      try {
        const settings = await getOrgSettings();
        setRbac(settings.rbac);
        setOrgProfile({
          name: settings.name || "",
          swift_bic: settings.swift_bic || "",
          bank_code: settings.bank_code || "",
          branch_name: settings.branch_name || "",
          contact_email: settings.contact_email || "",
        });
      } catch {
        /* ignore if older API */
      }
    })();
  }, []);

  async function onSaveProfile(e) {
    e.preventDefault();
    if (!canEditRbac) return;
    setProfileBusy(true);
    setProfileMsg("");
    setProfileErr("");
    try {
      const updated = await updateOrgSettings({
        name: orgProfile.name,
        swift_bic: orgProfile.swift_bic,
        bank_code: orgProfile.bank_code,
        branch_name: orgProfile.branch_name,
        contact_email: orgProfile.contact_email,
      });
      setOrgProfile({
        name: updated.name || "",
        swift_bic: updated.swift_bic || "",
        bank_code: updated.bank_code || "",
        branch_name: updated.branch_name || "",
        contact_email: updated.contact_email || "",
      });
      setProfileMsg("Bank identification details saved");
    } catch (ex) {
      setProfileErr(ex.message || "Failed to save bank details");
    } finally {
      setProfileBusy(false);
    }
  }

  async function onChangePassword(e) {
    e.preventDefault();
    setMsg("");
    setErr("");
    if (next !== confirm) {
      setErr("New passwords do not match");
      return;
    }
    setBusy(true);
    try {
      const res = await changePassword(current, next);
      setMsg(res.message || "Password changed");
      setCurrent("");
      setNext("");
      setConfirm("");
    } catch (ex) {
      setErr(ex.message || "Failed to change password");
    } finally {
      setBusy(false);
    }
  }

  async function onSaveRbac(e) {
    e.preventDefault();
    if (!rbac || !canEditRbac) return;
    setRbacBusy(true);
    setRbacMsg("");
    setRbacErr("");
    try {
      const updated = await updateOrgSettings(rbac);
      setRbac(updated.rbac);
      setRbacMsg("Access policy saved");
    } catch (ex) {
      setRbacErr(ex.message || "Failed to save access policy");
    } finally {
      setRbacBusy(false);
    }
  }

  return (
    <AppShell active="/settings" user={user}>
      <PageHeading
        eyebrow="Admin"
        title="Settings"
        description="Password and organization access policy."
      />
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="animate-in-fade">
          <CardHeader>
            <CardTitle>Account</CardTitle>
            <CardDescription>Signed-in identity</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-muted-foreground">
            <p>
              <span className="font-medium text-foreground">Name:</span> {user.full_name}
            </p>
            <p>
              <span className="font-medium text-foreground">Email:</span> {user.email}
            </p>
            {membership ? (
              <>
                <Separator className="my-3" />
                <p>
                  <span className="font-medium text-foreground">Organization:</span>{" "}
                  {membership.organization_name}
                </p>
                <p>
                  <span className="font-medium text-foreground">Role:</span>{" "}
                  {membership.role_label || membership.role}
                </p>
              </>
            ) : null}
          </CardContent>
        </Card>

        <Card className="animate-in-up">
          <CardHeader>
            <CardTitle>Change password</CardTitle>
            <CardDescription>Min 8 chars with upper, lower, and a digit</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-3" onSubmit={onChangePassword}>
              <div className="space-y-2">
                <Label htmlFor="current">Current password</Label>
                <Input
                  id="current"
                  type="password"
                  required
                  value={current}
                  onChange={(e) => setCurrent(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="next">New password</Label>
                <Input
                  id="next"
                  type="password"
                  required
                  minLength={8}
                  value={next}
                  onChange={(e) => setNext(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="confirm">Confirm new password</Label>
                <Input
                  id="confirm"
                  type="password"
                  required
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                />
              </div>
              {msg ? <Alert variant="success">{msg}</Alert> : null}
              {err ? <Alert variant="destructive">{err}</Alert> : null}
              <Button type="submit" disabled={busy}>
                {busy ? "Saving…" : "Update password"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="animate-in-fade md:col-span-2">
          <CardHeader>
            <CardTitle>Bank Network Identifiers</CardTitle>
            <CardDescription>
              Unique Bank SWIFT BIC and Bank Code used by counterparty banks to securely dispatch bilateral trades to your workbench.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form className="grid gap-4 md:grid-cols-2" onSubmit={onSaveProfile}>
              <div className="space-y-2">
                <Label htmlFor="bank_name">Official Bank Name</Label>
                <Input
                  id="bank_name"
                  disabled={!canEditRbac}
                  value={orgProfile.name}
                  onChange={(e) => setOrgProfile((p) => ({ ...p, name: e.target.value }))}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="swift_bic">SWIFT BIC (ISO 9362)</Label>
                <Input
                  id="swift_bic"
                  placeholder="e.g. SCBLSGSGXXX"
                  disabled={!canEditRbac}
                  value={orgProfile.swift_bic}
                  onChange={(e) => setOrgProfile((p) => ({ ...p, swift_bic: e.target.value.toUpperCase() }))}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="bank_code">Bank / Branch Code</Label>
                <Input
                  id="bank_code"
                  placeholder="e.g. BNK-SG-001"
                  disabled={!canEditRbac}
                  value={orgProfile.bank_code}
                  onChange={(e) => setOrgProfile((p) => ({ ...p, bank_code: e.target.value.toUpperCase() }))}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="branch_name">Branch Office / Location</Label>
                <Input
                  id="branch_name"
                  placeholder="e.g. Marina Bay Financial Centre Branch"
                  disabled={!canEditRbac}
                  value={orgProfile.branch_name}
                  onChange={(e) => setOrgProfile((p) => ({ ...p, branch_name: e.target.value }))}
                />
              </div>
              <div className="space-y-2 md:col-span-2">
                <Label htmlFor="contact_email">Trade Desk Contact Email</Label>
                <Input
                  id="contact_email"
                  type="email"
                  placeholder="e.g. trade.operations@bank.com"
                  disabled={!canEditRbac}
                  value={orgProfile.contact_email}
                  onChange={(e) => setOrgProfile((p) => ({ ...p, contact_email: e.target.value }))}
                />
              </div>
              {profileMsg ? <Alert variant="success" className="md:col-span-2">{profileMsg}</Alert> : null}
              {profileErr ? <Alert variant="destructive" className="md:col-span-2">{profileErr}</Alert> : null}
              {canEditRbac ? (
                <div className="md:col-span-2">
                  <Button type="submit" disabled={profileBusy}>
                    {profileBusy ? "Saving…" : "Save Bank Identifiers"}
                  </Button>
                </div>
              ) : null}
            </form>
          </CardContent>
        </Card>

        <Card className="animate-in-fade md:col-span-2">
          <CardHeader>
            <CardTitle>Organization access policy</CardTitle>
            <CardDescription>
              Controls trade visibility and maker–checker expectations for this bank/org.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {!rbac ? (
              <p className="text-sm text-muted-foreground">Loading policy…</p>
            ) : (
              <form className="grid gap-4 md:grid-cols-2" onSubmit={onSaveRbac}>
                <div className="space-y-2 md:col-span-2">
                  <Label htmlFor="vis">Employee trade visibility</Label>
                  <select
                    id="vis"
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    disabled={!canEditRbac}
                    value={rbac.employee_trade_visibility}
                    onChange={(e) =>
                      setRbac((r) => ({ ...r, employee_trade_visibility: e.target.value }))
                    }
                  >
                    <option value="assigned">Assigned / created trades only</option>
                    <option value="all">All organization trades</option>
                  </select>
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    disabled={!canEditRbac}
                    checked={rbac.admin_sees_all_trades}
                    onChange={(e) =>
                      setRbac((r) => ({ ...r, admin_sees_all_trades: e.target.checked }))
                    }
                  />
                  Admins see all trades
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    disabled={!canEditRbac}
                    checked={rbac.require_maker_checker}
                    onChange={(e) =>
                      setRbac((r) => ({ ...r, require_maker_checker: e.target.checked }))
                    }
                  />
                  Require maker–checker
                </label>
                <label className="flex items-center gap-2 text-sm md:col-span-2">
                  <input
                    type="checkbox"
                    disabled={!canEditRbac}
                    checked={rbac.employees_can_invite}
                    onChange={(e) =>
                      setRbac((r) => ({ ...r, employees_can_invite: e.target.checked }))
                    }
                  />
                  Employees can invite teammates
                </label>
                {rbacMsg ? <Alert variant="success">{rbacMsg}</Alert> : null}
                {rbacErr ? <Alert variant="destructive">{rbacErr}</Alert> : null}
                {canEditRbac ? (
                  <div className="md:col-span-2">
                    <Button type="submit" disabled={rbacBusy}>
                      {rbacBusy ? "Saving…" : "Save access policy"}
                    </Button>
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground md:col-span-2">
                    Only owners/admins can edit this policy.
                  </p>
                )}
              </form>
            )}
          </CardContent>
        </Card>

        {isOwner ? (
          <Card className="animate-in-up md:col-span-2">
            <CardHeader>
              <CardTitle>Custom roles</CardTitle>
              <CardDescription>
                Add role names for your organization. They show up in the invite Role dropdown and
                inherit a system permission level.
              </CardDescription>
            </CardHeader>
            <CardContent className="max-w-xl">
              <CustomRolesManager onRolesChanged={() => setRolesKey((k) => k + 1)} />
            </CardContent>
          </Card>
        ) : null}

        {canEditRbac || rbac?.employees_can_invite ? (
          <Card className="animate-in-up md:col-span-2">
            <CardHeader>
              <CardTitle>Add employee</CardTitle>
              <CardDescription>
                Invite a teammate into this organization. Set a password, or leave it blank for a
                temporary one.
              </CardDescription>
            </CardHeader>
            <CardContent className="max-w-lg">
              <InviteEmployeeForm
                canInviteOwner={isOwner}
                rolesRefreshKey={rolesKey}
                onInvited={() => setMembersKey((k) => k + 1)}
              />
            </CardContent>
          </Card>
        ) : null}

        {canEditRbac ? (
          <Card className="animate-in-up md:col-span-2">
            <CardHeader>
              <CardTitle>Employees</CardTitle>
              <CardDescription>
                Everyone in this organization. Unverified users can be marked verified or sent a
                confirmation link.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <EmployeesList refreshKey={membersKey} />
            </CardContent>
          </Card>
        ) : null}
      </div>
    </AppShell>
  );
}

export default function SettingsPage() {
  return <AuthGuard>{(user) => <SettingsInner user={user} />}</AuthGuard>;
}
