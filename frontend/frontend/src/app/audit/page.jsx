"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { listPacks } from "@/lib/api";
import { PageHeading } from "@/components/info-tip";

function AuditInner({ user }) {
  const [packs, setPacks] = useState([]);

  useEffect(() => {
    void listPacks()
      .then(setPacks)
      .catch(() => setPacks([]));
  }, []);

  const attested = packs.filter((p) => p.attestation_tx);

  return (
    <AppShell active="/audit" user={user}>
      <PageHeading
        eyebrow="Integrity"
        title="Audit trail"
        description="On-chain / mock attestation receipts (hashes only)."
        infoTitle="What is an attestation receipt?"
        info={
          <>
            <p>
              After approval, Attest records fingerprints of the original file and the extraction
              result. That proves integrity later without exposing private document contents.
            </p>
            <p>
              If blockchain is not configured, the API returns a deterministic mock transaction id
              so demos still complete end-to-end.
            </p>
          </>
        }
      />
      <Card>
        <CardHeader>
          <CardTitle>Attested packs</CardTitle>
          <CardDescription>{attested.length} receipt(s)</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {attested.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No attestations yet. Approve a pack and click Attest.
            </p>
          )}
          {attested.map((p) => (
            <div key={p.id} className="rounded-lg border bg-card p-3.5 text-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-xs">
              <div className="min-w-0">
                <Link href={`/cases/${p.id}`} className="font-medium text-foreground hover:text-primary transition-colors">
                  {p.filename}
                </Link>
                <p className="mt-1 font-mono text-[11px] text-muted-foreground truncate" title={p.attestation_tx}>
                  Tx: {p.attestation_tx}
                </p>
                {p.sha256 ? (
                  <p className="font-mono text-[10px] text-muted-foreground/70 truncate" title={p.sha256}>
                    SHA-256: {p.sha256}
                  </p>
                ) : null}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {p.attestation_explorer_url ? (
                  <Button variant="outline" size="sm" asChild className="h-8 text-xs">
                    <a href={p.attestation_explorer_url} target="_blank" rel="noopener noreferrer">
                      Explorer ↗
                    </a>
                  </Button>
                ) : null}
                <Button variant="secondary" size="sm" asChild className="h-8 text-xs">
                  <Link href={`/cases/${p.id}`}>Open Case</Link>
                </Button>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </AppShell>
  );
}

export default function AuditPage() {
  return <AuthGuard>{(user) => <AuditInner user={user} />}</AuthGuard>;
}
