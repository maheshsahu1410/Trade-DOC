"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getShareMeta, shareDownloadUrl } from "@/lib/api";

export default function ShareRedeemPage() {
  const params = useParams();
  const token = params.token;
  const [meta, setMeta] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!token) return;
    void (async () => {
      try {
        setMeta(await getShareMeta(token));
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Share unavailable");
      }
    })();
  }, [token]);

  return (
    <div className="auth-backdrop min-h-screen px-4 py-12">
      <div className="mx-auto max-w-2xl space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-primary">TradeDoc</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Shared attested document</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Counterparty view — hashes + optional download. Verify independently on Sepolia.
          </p>
        </div>

        {error ? <Alert variant="destructive">{error}</Alert> : null}
        {!error && !meta ? <p className="text-sm text-muted-foreground">Loading share…</p> : null}

        {meta ? (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">{meta.filename}</CardTitle>
              <CardDescription>
                Shared by {meta.producer_org || "organization"}
                {meta.recipient_org_name ? ` → ${meta.recipient_org_name}` : ""}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="flex flex-wrap gap-2">
                <Badge variant="secondary" className="capitalize">
                  {meta.status}
                </Badge>
                <Badge variant={meta.allow_download ? "success" : "muted"}>
                  {meta.allow_download ? "Download enabled" : "Metadata only"}
                </Badge>
              </div>
              {meta.note ? <p className="text-muted-foreground">{meta.note}</p> : null}
              <div>
                <p className="text-xs font-medium text-foreground">Doc SHA-256</p>
                <p className="mt-1 break-all font-mono text-xs text-muted-foreground">{meta.doc_sha256}</p>
              </div>
              <div>
                <p className="text-xs font-medium text-foreground">Result hash</p>
                <p className="mt-1 break-all font-mono text-xs text-muted-foreground">
                  {meta.result_hash || "—"}
                </p>
              </div>
              <div>
                <p className="text-xs font-medium text-foreground">On-chain record id</p>
                <p className="mt-1 break-all font-mono text-xs text-muted-foreground">
                  {meta.attestation_record_id || "—"}
                </p>
              </div>
              {meta.attestation_explorer_url ? (
                <a
                  className="inline-block text-primary underline"
                  href={meta.attestation_explorer_url}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open attestation on Etherscan
                </a>
              ) : null}
              <div className="flex flex-wrap gap-2 pt-2">
                {meta.allow_download ? (
                  <Button asChild>
                    <a href={shareDownloadUrl(token)}>Download PDF</a>
                  </Button>
                ) : null}
                <Button variant="outline" asChild>
                  <Link
                    href={`/verify?record_id=${encodeURIComponent(meta.attestation_record_id || "")}&result_hash=${encodeURIComponent(meta.result_hash || "")}`}
                  >
                    Verify on /verify
                  </Link>
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">{meta.verify_hint}</p>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </div>
  );
}
