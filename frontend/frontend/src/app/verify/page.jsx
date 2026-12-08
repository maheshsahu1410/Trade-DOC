"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { verifyAttestedFile } from "@/lib/api";

function VerifyInner() {
  const search = useSearchParams();
  const [file, setFile] = useState(null);
  const [recordId, setRecordId] = useState(search.get("record_id") || "");
  const [resultHash, setResultHash] = useState(search.get("result_hash") || "");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function onSubmit(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await verifyAttestedFile(file, {
        recordId: recordId.trim() || null,
        resultHash: resultHash.trim() || null,
      });
      setResult(res);
    } catch (ex) {
      setError(ex instanceof Error ? ex.message : "Verification failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-backdrop min-h-screen px-4 py-12">
      <div className="mx-auto max-w-xl space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-primary">TradeDoc</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Verify attested PDF</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Bank B flow: upload a PDF received offline and check its SHA-256 against Sepolia.
          </p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Integrity check</CardTitle>
            <CardDescription>No login required. Hashes only — we do not store this upload.</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-3" onSubmit={onSubmit}>
              <div className="space-y-2">
                <Label>PDF file</Label>
                <Input
                  type="file"
                  accept=".pdf,application/pdf"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="rid">On-chain record id (optional but recommended)</Label>
                <Input
                  id="rid"
                  value={recordId}
                  onChange={(e) => setRecordId(e.target.value)}
                  placeholder="sha256 hex from share / producer"
                  className="font-mono text-xs"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="rh">Result hash (optional)</Label>
                <Input
                  id="rh"
                  value={resultHash}
                  onChange={(e) => setResultHash(e.target.value)}
                  placeholder="approved extraction hash"
                  className="font-mono text-xs"
                />
              </div>
              {error ? <Alert variant="destructive">{error}</Alert> : null}
              <Button type="submit" disabled={!file || busy}>
                {busy ? "Checking…" : "Verify against chain"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {result ? (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Result</CardTitle>
              <CardDescription>{result.message}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex flex-wrap gap-2">
                {result.integrity_ok === true ? (
                  <Badge variant="success">Doc hash MATCH</Badge>
                ) : null}
                {result.integrity_ok === false ? (
                  <Badge variant="destructive">Doc hash MISMATCH</Badge>
                ) : null}
                {result.doc_hash_matches_chain == null ? (
                  <Badge variant="muted">Chain compare skipped</Badge>
                ) : null}
              </div>
              <p className="break-all font-mono text-xs text-muted-foreground">
                Computed: {result.computed_doc_sha256}
              </p>
              {result.on_chain?.explorer_address ? (
                <a
                  className="text-primary underline"
                  href={result.on_chain.explorer_address}
                  target="_blank"
                  rel="noreferrer"
                >
                  Contract on Etherscan
                </a>
              ) : null}
              <Button variant="outline" size="sm" asChild>
                <Link href="/login">Sign in to TradeDoc</Link>
              </Button>
            </CardContent>
          </Card>
        ) : null}
      </div>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-muted-foreground">Loading…</div>}>
      <VerifyInner />
    </Suspense>
  );
}
