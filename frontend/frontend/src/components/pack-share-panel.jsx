"use client";

import { useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { createPackShare, listPackShares, revokePackShare } from "@/lib/api";

export function PackSharePanel({ packId, attested }) {
  const [shares, setShares] = useState([]);
  const [email, setEmail] = useState("");
  const [orgName, setOrgName] = useState("");
  const [allowDownload, setAllowDownload] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [createdUrl, setCreatedUrl] = useState("");

  async function refresh() {
    try {
      setShares(await listPackShares(packId));
    } catch {
      /* ignore if older API */
    }
  }

  useEffect(() => {
    if (packId) void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [packId]);

  async function onCreate(e) {
    e.preventDefault();
    if (!attested) {
      setErr("Attest on-chain before sharing with a counterparty bank");
      return;
    }
    setBusy(true);
    setErr("");
    setCreatedUrl("");
    try {
      const share = await createPackShare(packId, {
        recipient_email: email.trim() || null,
        recipient_org_name: orgName.trim() || null,
        allow_download: allowDownload,
      });
      if (share.share_url) setCreatedUrl(share.share_url);
      setEmail("");
      await refresh();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Share failed");
    } finally {
      setBusy(false);
    }
  }

  async function onRevoke(shareId) {
    setBusy(true);
    setErr("");
    try {
      await revokePackShare(packId, shareId);
      await refresh();
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Revoke failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 text-sm">
      <p className="text-xs text-muted-foreground">
        Share a time-limited link with Bank B. They get hashes + Sepolia record id, and optional PDF
        download — not a public chain dump of the file.
      </p>
      <form className="space-y-2" onSubmit={onCreate}>
        <div className="space-y-1">
          <Label htmlFor="shareEmail">Counterparty email</Label>
          <Input
            id="shareEmail"
            type="email"
            placeholder="docs@counterparty-bank.example"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor="shareOrg">Counterparty bank name</Label>
          <Input
            id="shareOrg"
            placeholder="Deutsche Bank Trade Ops"
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
          />
        </div>
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={allowDownload}
            onChange={(e) => setAllowDownload(e.target.checked)}
          />
          Allow PDF download via share link
        </label>
        <Button type="submit" size="sm" disabled={busy || !attested}>
          {busy ? "Creating…" : "Create share link"}
        </Button>
      </form>
      {createdUrl ? (
        <Alert variant="success">
          Share URL (copy now — token shown once):{" "}
          <span className="break-all font-mono text-xs">{createdUrl}</span>
        </Alert>
      ) : null}
      {err ? <Alert variant="destructive">{err}</Alert> : null}
      {shares.length > 0 ? (
        <div className="space-y-2 border-t pt-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Active / past shares
          </p>
          {shares.map((s) => (
            <div key={s.id} className="rounded-lg border px-3 py-2 text-xs">
              <p>
                {s.recipient_email || "link-only"}
                {s.recipient_org_name ? ` · ${s.recipient_org_name}` : ""}
              </p>
              <p className="mt-1 text-muted-foreground">
                {s.revoked_at
                  ? "Revoked"
                  : `Expires ${new Date(s.expires_at).toLocaleString()} · ${s.access_count} access`}
              </p>
              {!s.revoked_at ? (
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-2 h-7"
                  disabled={busy}
                  onClick={() => void onRevoke(s.id)}
                >
                  Revoke
                </Button>
              ) : null}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
