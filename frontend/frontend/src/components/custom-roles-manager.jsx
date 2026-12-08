"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { createOrgRole, deleteOrgRole, listOrgRoles } from "@/lib/api";

const BASE_OPTIONS = [
  { value: "operator", label: "Operator permissions (upload / process)" },
  { value: "reviewer", label: "Reviewer permissions (approve)" },
  { value: "admin", label: "Admin permissions (manage org)" },
];

export function CustomRolesManager({ onRolesChanged }) {
  const [roles, setRoles] = useState([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [baseRole, setBaseRole] = useState("operator");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try {
      const rows = await listOrgRoles();
      setRoles((rows || []).filter((r) => !r.system));
      setErr("");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load roles");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onAdd(e) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await createOrgRole({
        name: name.trim(),
        description: description.trim(),
        base_role: baseRole,
      });
      setName("");
      setDescription("");
      setBaseRole("operator");
      setMsg("Role added — it appears in the invite dropdown.");
      await load();
      onRolesChanged?.();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Failed to add role");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(roleId) {
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      await deleteOrgRole(roleId);
      setMsg("Role removed. Members keep their permission level.");
      await load();
      onRolesChanged?.();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Failed to delete role");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Define labels for your bank (e.g. “Trade Ops”, “Compliance”). Each custom role inherits a
        system permission level so access control stays consistent.
      </p>

      <form className="grid gap-3 md:grid-cols-2" onSubmit={onAdd}>
        <div className="space-y-2">
          <Label htmlFor="roleName">Role name</Label>
          <Input
            id="roleName"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Trade Ops"
            maxLength={80}
            required
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="roleDesc">Short description</Label>
          <Input
            id="roleDesc"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="upload seller packs"
            maxLength={160}
          />
        </div>
        <div className="space-y-2 md:col-span-2">
          <Label>Permission level</Label>
          <Select value={baseRole} onValueChange={setBaseRole}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {BASE_OPTIONS.map((o) => (
                <SelectItem key={o.value} value={o.value}>
                  {o.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="md:col-span-2">
          <Button type="submit" disabled={busy || !name.trim()}>
            <Plus className="h-4 w-4" />
            {busy ? "Saving…" : "Add role"}
          </Button>
        </div>
      </form>

      {msg ? <Alert variant="success">{msg}</Alert> : null}
      {err ? <Alert variant="destructive">{err}</Alert> : null}

      {roles.length === 0 ? (
        <p className="text-xs text-muted-foreground">No custom roles yet.</p>
      ) : (
        <ul className="divide-y rounded-lg border">
          {roles.map((r) => (
            <li key={r.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{r.name}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {r.description || "No description"} · inherits{" "}
                  <Badge variant="outline" className="ml-1 capitalize">
                    {r.base_role}
                  </Badge>
                </p>
              </div>
              <Button
                type="button"
                size="icon"
                variant="ghost"
                disabled={busy}
                onClick={() => onDelete(r.id)}
                aria-label={`Delete ${r.name}`}
              >
                <Trash2 className="h-4 w-4 text-muted-foreground" />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
