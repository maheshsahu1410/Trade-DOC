"use client";

import { useCallback, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { listOrgMembers, resendOrgMemberVerification, verifyOrgMember } from "@/lib/api";

function roleVariant(role) {
  if (role === "owner") return "default";
  if (role === "admin") return "secondary";
  if (role === "reviewer") return "outline";
  return "muted";
}

export function EmployeesList({ refreshKey = 0 }) {
  const [members, setMembers] = useState(null);
  const [error, setError] = useState(null);
  const [actionMsg, setActionMsg] = useState("");
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    try {
      setMembers(await listOrgMembers());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load employees");
      setMembers([]);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  async function onVerify(userId) {
    setBusyId(userId);
    setActionMsg("");
    try {
      const res = await verifyOrgMember(userId);
      setActionMsg(res.message || "Marked verified");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Verify failed");
    } finally {
      setBusyId(null);
    }
  }

  async function onResend(userId) {
    setBusyId(userId);
    setActionMsg("");
    try {
      const res = await resendOrgMemberVerification(userId);
      setActionMsg(res.message || "Verification email sent");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Resend failed");
    } finally {
      setBusyId(null);
    }
  }

  if (error) return <Alert variant="destructive">{error}</Alert>;
  if (!members) {
    return (
      <div className="space-y-2">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    );
  }
  if (members.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No employees yet — invite someone from Settings.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">
        Unverified means they have not confirmed their email yet. You can mark them verified
        (org-trusted) or send a verification link.
      </p>
      {actionMsg ? <Alert variant="success">{actionMsg}</Alert> : null}
      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Email</TableHead>
              <TableHead>Role</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {members.map((m) => (
              <TableRow key={m.membership_id || m.user_id}>
                <TableCell className="font-medium">{m.full_name || "—"}</TableCell>
                <TableCell className="text-muted-foreground">{m.email || "—"}</TableCell>
                <TableCell>
                  <Badge variant={roleVariant(m.role)} className="capitalize">
                    {m.role_label || m.role}
                  </Badge>
                </TableCell>
                <TableCell>
                  {!m.is_active ? (
                    <Badge variant="destructive">Inactive</Badge>
                  ) : m.email_verified ? (
                    <Badge variant="success">Active</Badge>
                  ) : (
                    <Badge variant="warning">Unverified</Badge>
                  )}
                </TableCell>
                <TableCell className="text-right">
                  {m.is_active && !m.email_verified ? (
                    <div className="flex justify-end gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={busyId === m.user_id}
                        onClick={() => onResend(m.user_id)}
                      >
                        Send link
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        disabled={busyId === m.user_id}
                        onClick={() => onVerify(m.user_id)}
                      >
                        Mark verified
                      </Button>
                    </div>
                  ) : (
                    <span className="text-xs text-muted-foreground">—</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
