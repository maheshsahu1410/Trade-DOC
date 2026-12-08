"use client";

import { useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { ArrowRight, Building2, CheckCircle2, LogOut, ShieldCheck, UserCheck } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchMe, joinTradeByInvite } from "@/lib/api";
import { clearSession, isAuthenticated } from "@/lib/auth";

function JoinTradeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";

  const [authed, setAuthed] = useState(false);
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [joinedTrade, setJoinedTrade] = useState(null);

  const returnUrl = token ? `/trades/join?token=${encodeURIComponent(token)}` : "/trades";

  useEffect(() => {
    async function checkAuth() {
      if (!isAuthenticated()) {
        setAuthed(false);
        setChecking(false);
        return;
      }
      try {
        const me = await fetchMe();
        if (me?.id) {
          setUser(me);
          setAuthed(true);
        } else {
          setAuthed(false);
        }
      } catch {
        setAuthed(false);
      } finally {
        setChecking(false);
      }
    }
    void checkAuth();
  }, []);

  async function handleJoin() {
    if (!token) {
      setError("No invitation token provided in URL");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const trade = await joinTradeByInvite(token);
      setJoinedTrade(trade);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to join trade");
    } finally {
      setBusy(false);
    }
  }

  function handleSignOut() {
    clearSession();
    router.replace(`/login?redirect=${encodeURIComponent(returnUrl)}`);
  }

  const currentOrg = user?.memberships?.[0]?.organization_name || user?.memberships?.[0]?.organization?.name || "Your Bank Organization";
  const userBic = user?.memberships?.[0]?.swift_bic || user?.memberships?.[0]?.bank_code;
  const isOwnOrgError = error && error.includes("Cannot join as counterparty bank of your own organization");
  const isSecurityError = error && (error.includes("Security Violation") || error.includes("restricted to Bank") || error.includes("Access Denied"));

  return (
    <AppShell active="/trades" user={user}>
      <div className="mx-auto max-w-lg py-12">
        <Card className="shadow-lg border-primary/20">
          <CardHeader className="text-center">
            <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-full bg-primary/10 text-primary">
              <ShieldCheck className="h-7 w-7" />
            </div>
            <CardTitle className="text-xl">Trade Finance Counterparty Portal</CardTitle>
            <CardDescription className="text-sm">
              Bilateral trade workspace invitation: Join as the Seller's Bank (Advising/Confirming Bank).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {checking ? (
              <div className="space-y-3 py-4 text-center">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : !authed ? (
              /* State 1: Not signed in */
              <div className="space-y-4">
                <div className="rounded-lg border bg-muted/40 p-4 text-sm space-y-2">
                  <div className="font-semibold flex items-center gap-1.5 text-foreground">
                    <Building2 className="h-4 w-4 text-primary" />
                    Seller's Bank Access Required
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    You have received an invitation from the Buyer's Bank (Issuing Bank) to collaborate on this Letter of Credit.
                    To accept, sign in with your Seller Bank account, or register a new bank organization.
                  </p>
                </div>

                <div className="flex flex-col gap-2 pt-1">
                  <Button className="w-full" asChild>
                    <Link href={`/login?redirect=${encodeURIComponent(returnUrl)}`}>
                      Sign In with Seller's Bank Account
                    </Link>
                  </Button>
                  <Button variant="outline" className="w-full" asChild>
                    <Link href={`/register?redirect=${encodeURIComponent(returnUrl)}`}>
                      Register New Bank Organization
                    </Link>
                  </Button>
                </div>
              </div>
            ) : joinedTrade ? (
              /* State 2: Successfully joined */
              <div className="space-y-4 text-center">
                <div className="flex items-center justify-center gap-2 text-success font-medium text-base">
                  <CheckCircle2 className="h-6 w-6" />
                  Successfully joined trade workspace!
                </div>
                <div className="p-4 bg-muted/60 rounded-lg text-sm text-left space-y-1">
                  <div className="font-semibold text-foreground text-base">{joinedTrade.name}</div>
                  <div className="text-xs text-muted-foreground">
                    Role: <span className="font-medium text-foreground">Seller's Bank (Advising Bank)</span>
                  </div>
                  <div className="text-xs text-muted-foreground">
                    Domain: <span className="capitalize">{joinedTrade.domain}</span> · Status: <span className="capitalize">{joinedTrade.status}</span>
                  </div>
                </div>
                <Button className="w-full" asChild>
                  <Link href={`/trades/${joinedTrade.id}`}>
                    Open Trade Workbench <ArrowRight className="ml-2 h-4 w-4" />
                  </Link>
                </Button>
              </div>
            ) : (
              /* State 3: Signed in, ready to join */
              <div className="space-y-4">
                <div className="rounded-lg border bg-muted/30 p-3 text-xs flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <UserCheck className="h-4 w-4 text-success" />
                    <div>
                      <div className="font-medium text-foreground">{user?.email}</div>
                      <div className="text-muted-foreground text-[11px]">
                        {currentOrg} {userBic ? `(BIC: ${userBic})` : ""}
                      </div>
                    </div>
                  </div>
                  <Button variant="ghost" size="sm" className="h-7 text-xs text-muted-foreground" onClick={handleSignOut}>
                    <LogOut className="h-3 w-3 mr-1" />
                    Switch Bank
                  </Button>
                </div>

                {isOwnOrgError ? (
                  <Alert variant="destructive" className="text-xs leading-relaxed">
                    <strong>Cannot join as your own counterparty:</strong> You are currently signed in as the Buyer's Bank ({currentOrg}) which created this trade. 
                    In bilateral trade finance, the counterparty must be a separate Seller's Bank organization. 
                    Please click <strong>"Switch Bank"</strong> above to register or sign in as the Seller's Bank.
                  </Alert>
                ) : isSecurityError ? (
                  <Alert variant="destructive" className="text-xs leading-relaxed">
                    <strong>Bank Identity Security Alert:</strong> {error}
                    <div className="mt-1 text-[11px] text-muted-foreground">
                      This invitation is bound strictly to the target Bank's SWIFT BIC. Intercepted links cannot be redeemed by unauthorized organizations. Please switch to the authorized bank account.
                    </div>
                  </Alert>
                ) : error ? (
                  <Alert variant="destructive" className="text-xs">
                    {error}
                  </Alert>
                ) : null}

                <div className="text-center pt-2">
                  <Button onClick={() => void handleJoin()} className="w-full" disabled={busy || !token}>
                    {busy ? "Connecting to trade workspace…" : "Accept & Join Trade as Seller's Bank"}
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

export default function JoinTradePage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">Loading counterparty portal…</div>}>
      <JoinTradeContent />
    </Suspense>
  );
}
