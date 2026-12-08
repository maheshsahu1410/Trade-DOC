"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Bell, BriefcaseBusiness, Building2, CheckCircle2, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { PageHeading } from "@/components/info-tip";
import { ProgressBar } from "@/components/progress-bar";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { acceptTradeInvite, createTrade, deleteTrade, listIncomingTradeInvites, listTrades } from "@/lib/api";

const DOMAINS = [
  { value: "electronics", label: "Electronics" },
  { value: "engineering", label: "Engineering" },
  { value: "oil", label: "Oil / commodity" },
  { value: "general", label: "General" },
];

function statusVariant(status) {
  if (status === "attested" || status === "approved") return "success";
  if (status === "needs_review") return "warning";
  if (status === "processing") return "default";
  return "secondary";
}

function TradesInner({ user }) {
  const router = useRouter();
  const role = user?.memberships?.[0]?.role;
  const userId = user?.id;
  const canDeleteAsAdmin = ["owner", "admin"].includes(role);
  const [trades, setTrades] = useState([]);
  const [incomingInvites, setIncomingInvites] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("electronics");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [acceptingId, setAcceptingId] = useState(null);

  async function load() {
    try {
      const [tradeList, invites] = await Promise.all([
        listTrades(),
        listIncomingTradeInvites().catch(() => []),
      ]);
      setTrades(tradeList);
      setIncomingInvites(invites || []);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load trades");
    } finally {
      setLoaded(true);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function onAcceptInvite(tradeId) {
    setAcceptingId(tradeId);
    setError(null);
    try {
      await acceptTradeInvite(tradeId);
      router.push(`/trades/${tradeId}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to accept trade invitation");
      setAcceptingId(null);
    }
  }

  async function onCreate(e) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      const trade = await createTrade({ name: name.trim(), domain });
      setName("");
      router.push(`/trades/${trade.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(e, trade) {
    e.preventDefault();
    e.stopPropagation();
    const ok = window.confirm(
      `Delete trade “${trade.name}”? This also removes its uploaded documents.`
    );
    if (!ok) return;
    setDeletingId(trade.id);
    setError(null);
    try {
      await deleteTrade(trade.id);
      setTrades((prev) => prev.filter((t) => t.id !== trade.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <AppShell active="/trades" user={user}>
      <PageHeading
        eyebrow="Workbench"
        title="Trades"
        description="One trade = one LC presentation. Open a trade to upload seller/buyer docs or a clubbed PDF."
      />

      {incomingInvites.length > 0 ? (
        <Card className="mb-6 border-primary/30 bg-primary/5 animate-in-fade shadow-sm">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2">
                <div className="h-8 w-8 rounded-full bg-primary/10 flex items-center justify-center text-primary">
                  <Bell className="h-4 w-4" />
                </div>
                <div>
                  <CardTitle className="text-base flex items-center gap-2">
                    Incoming Bilateral Trade Invitations
                    <Badge variant="default" className="text-xs px-2 py-0.5">
                      {incomingInvites.length} Pending
                    </Badge>
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Dispatched directly to your bank ({user?.memberships?.[0]?.organization_name || "Your Bank"}
                    {user?.memberships?.[0]?.swift_bic ? ` · BIC: ${user?.memberships?.[0]?.swift_bic}` : ""}) by counterparty issuing banks for bilateral attestation.
                  </CardDescription>
                </div>
              </div>
              <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground bg-background/80 px-2.5 py-1 rounded-full border border-border/60">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                <span>Bilateral Bank ID Security Active</span>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-2.5 pt-0">
            {incomingInvites.map((inv) => (
              <div
                key={inv.trade_id}
                className="p-3.5 rounded-lg border bg-background/95 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-xs"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-sm text-foreground">{inv.trade_name}</span>
                    {inv.deal_id ? (
                      <Badge variant="secondary" className="font-mono text-[10px]">
                        Ref: {inv.deal_id}
                      </Badge>
                    ) : null}
                    <Badge variant="outline" className="capitalize text-[10px]">
                      {inv.domain}
                    </Badge>
                  </div>
                  <div className="text-xs text-muted-foreground flex items-center gap-2 flex-wrap">
                    <span className="flex items-center gap-1 font-medium text-foreground">
                      <Building2 className="h-3.5 w-3.5 text-muted-foreground" />
                      Issuing Bank: {inv.issuing_bank_name || "Issuing Bank"}
                    </span>
                    {inv.issuing_bank_bic ? (
                      <span className="font-mono bg-muted/60 px-1.5 py-0.5 rounded text-[10px]">
                        BIC: {inv.issuing_bank_bic}
                      </span>
                    ) : null}
                    {inv.dispatched_at ? (
                      <span>· Dispatched: {new Date(inv.dispatched_at).toLocaleDateString()}</span>
                    ) : null}
                  </div>
                  {inv.notes ? (
                    <div className="text-xs text-muted-foreground italic mt-0.5">
                      "{inv.notes}"
                    </div>
                  ) : null}
                </div>
                <div className="flex items-center gap-2 self-end sm:self-center shrink-0">
                  <Button
                    size="sm"
                    disabled={acceptingId === inv.trade_id}
                    onClick={() => onAcceptInvite(inv.trade_id)}
                    className="shadow-sm"
                  >
                    <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                    {acceptingId === inv.trade_id ? "Accepting…" : "Accept & Join as Advising Bank"}
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      <div className="mb-6 grid gap-4 lg:grid-cols-[1fr_340px]">
        <Card className="animate-in-fade">
          <CardHeader>
            <CardTitle>Your trades</CardTitle>
            <CardDescription>
              Open a trade for the seller/buyer document table, per-row uploads, and clubbed PDF.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {error ? <Alert variant="destructive">{error}</Alert> : null}
            {!loaded ? (
              <div className="space-y-3">
                <Skeleton className="h-20 w-full" />
                <Skeleton className="h-20 w-full" />
              </div>
            ) : trades.length === 0 ? (
              <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-10 text-center">
                <BriefcaseBusiness className="h-8 w-8 text-muted-foreground" />
                <p className="text-sm text-muted-foreground">No trades yet — create one to begin.</p>
              </div>
            ) : (
              trades.map((t, i) => {
                const canDelete =
                  canDeleteAsAdmin || t.created_by_user_id === userId;
                return (
                  <div
                    key={t.id}
                    className="group relative rounded-xl border bg-card/60 transition-all duration-200 hover:border-primary/40 hover:bg-muted/40 hover:shadow-sm"
                    style={{ animationDelay: `${i * 40}ms` }}
                  >
                    <Link href={`/trades/${t.id}`} className="block p-4 pr-14">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-foreground group-hover:text-primary">
                            {t.name}
                          </p>
                          <div className="mt-2 flex flex-wrap items-center gap-2">
                            <Badge variant="outline" className="capitalize">
                              {t.domain || "electronics"}
                            </Badge>
                            <Badge variant={statusVariant(t.status)} className="capitalize">
                              {t.status.replaceAll("_", " ")}
                            </Badge>
                            {t.advising_bank_org_id ? (
                              <Badge variant="secondary" className="text-[10px]">
                                Bilateral ({t.user_bank_party === "seller" ? "Seller's Bank" : "Buyer's Bank"})
                              </Badge>
                            ) : null}
                            <span className="text-xs text-muted-foreground">
                              {t.pack_count} doc{t.pack_count === 1 ? "" : "s"}
                              {t.discrepancy_count ? ` · ${t.discrepancy_count} findings` : ""}
                            </span>
                          </div>
                          {(t.created_by_name || t.created_by_email) && (
                            <p className="mt-2 text-xs text-muted-foreground">
                              Created by{" "}
                              <span className="font-medium text-foreground">
                                {t.created_by_name || t.created_by_email}
                              </span>
                              {t.created_by_name && t.created_by_email
                                ? ` · ${t.created_by_email}`
                                : ""}
                            </p>
                          )}
                        </div>
                        <ArrowRight className="mt-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primary" />
                      </div>
                      {t.progress_message ? (
                        <div className="mt-3">
                          <ProgressBar
                            current={t.progress_current}
                            total={t.progress_total}
                            message={t.progress_message}
                            compact
                          />
                        </div>
                      ) : null}
                    </Link>
                    {canDelete ? (
                      <Button
                        type="button"
                        size="icon"
                        variant="ghost"
                        className="absolute right-2 top-2 h-8 w-8 text-muted-foreground hover:text-destructive"
                        disabled={deletingId === t.id}
                        title="Delete trade"
                        onClick={(e) => void onDelete(e, t)}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    ) : null}
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        <Card className="animate-in-up h-fit">
          <CardHeader>
            <CardTitle>New trade</CardTitle>
            <CardDescription>Domain selects which LC rule pack applies.</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-4" onSubmit={onCreate}>
              <div className="space-y-2">
                <Label htmlFor="tradeName">Trade name</Label>
                <Input
                  id="tradeName"
                  placeholder="e.g. Trade 1 — VW components"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label>Goods domain</Label>
                <Select value={domain} onValueChange={setDomain}>
                  <SelectTrigger>
                    <SelectValue placeholder="Select domain" />
                  </SelectTrigger>
                  <SelectContent>
                    {DOMAINS.map((d) => (
                      <SelectItem key={d.value} value={d.value}>
                        {d.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <Separator />
              <Button type="submit" disabled={busy || !name.trim()} className="w-full">
                <Plus className="h-4 w-4" />
                {busy ? "Creating…" : "Create trade"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}

export default function TradesPage() {
  return <AuthGuard>{(user) => <TradesInner user={user} />}</AuthGuard>;
}
