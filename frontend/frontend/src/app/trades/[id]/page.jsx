"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  Check,
  CheckCheck,
  CheckCircle,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  Layers,
  Play,
  RotateCcw,
  Scale,
  Shield,
  Trash2,
  UserPlus,
  X,
} from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { ProgressBar } from "@/components/progress-bar";
import { TradeDocsTable } from "@/components/trade-docs-table";
import { LiveCompareModal } from "@/components/live-compare-modal";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  acknowledgeAllDiscrepancies,
  acknowledgeDiscrepancy,
  attestTrade,
  bankApproveTrade,
  deleteTrade,
  downloadTradeDiscrepancyMemo,
  getTrade,
  inviteSellerBank,
  listBankDirectory,
  runBilateralCompare,
  runTradeDiscrepancy,
} from "@/lib/api";



function severityVariant(sev) {
  if (sev === "high") return "destructive";
  if (sev === "medium") return "warning";
  return "secondary";
}

function TradeDetailInner({ user }) {
  const params = useParams();
  const router = useRouter();
  const role = user?.memberships?.[0]?.role;
  const [trade, setTrade] = useState(null);
  const [error, setError] = useState(null);
  const [checkBusy, setCheckBusy] = useState(false);
  const [memoBusy, setMemoBusy] = useState(false);
  const [attestBusy, setAttestBusy] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [showLiveCompare, setShowLiveCompare] = useState(false);

  async function load({ quiet = false } = {}) {
    try {
      const next = await getTrade(params.id);
      setTrade(next);
      if (!quiet) setError(null);
    } catch (e) {
      if (!quiet) setError(e instanceof Error ? e.message : "Failed to load trade");
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.id]);

  useEffect(() => {
    if (!trade?.id) return undefined;
    // Live Bilateral Synchronization: Poll trade state every 2s so both bank windows stay in sync!
    const timer = setInterval(() => {
      void load({ quiet: true });
    }, 2000);

    const handleFocus = () => void load({ quiet: true });
    window.addEventListener("focus", handleFocus);
    window.addEventListener("visibilitychange", handleFocus);

    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", handleFocus);
      window.removeEventListener("visibilitychange", handleFocus);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trade?.id]);

  async function onRunChecks() {
    setCheckBusy(true);
    setError(null);
    try {
      const next = await runTradeDiscrepancy(params.id);
      setTrade(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discrepancy run failed");
    } finally {
      setCheckBusy(false);
    }
  }


  async function onRunBilateral() {
    setCheckBusy(true);
    setError(null);
    try {
      const next = await runBilateralCompare(params.id);
      setTrade(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bilateral comparison failed");
    } finally {
      setCheckBusy(false);
    }
  }

  async function onDownloadMemo() {
    setMemoBusy(true);
    setError(null);
    try {
      await downloadTradeDiscrepancyMemo(params.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Memo download failed");
    } finally {
      setMemoBusy(false);
    }
  }

  async function onAttestTrade() {
    setAttestBusy(true);
    setError(null);
    try {
      const next = await attestTrade(params.id);
      setTrade(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Trade attest failed");
    } finally {
      setAttestBusy(false);
    }
  }

  const [ackBusyId, setAckBusyId] = useState(null);
  const [ackAllBusy, setAckAllBusy] = useState(false);
  const [findingFilter, setFindingFilter] = useState("all");

  async function onAcknowledgeFinding(findingId, party, action = "acknowledge") {
    setAckBusyId(`${findingId}-${party}-${action}`);
    setError(null);

    // Optimistic UI update: instantly update local state so button responds in 0ms!
    setTrade((prev) => {
      if (!prev || !prev.discrepancies) return prev;
      const nextDiscs = prev.discrepancies.map((d) => {
        if (d.id !== findingId) return d;
        const updated = { ...d };
        if (action === "acknowledge") {
          if (party === "buyer" || party === "both") {
            updated.acknowledged_by_buyer = true;
            updated.rejected_by_buyer = false;
          }
          if (party === "seller" || party === "both") {
            updated.acknowledged_by_seller = true;
            updated.rejected_by_seller = false;
          }
        } else if (action === "reject") {
          if (party === "buyer" || party === "both") {
            updated.acknowledged_by_buyer = false;
            updated.rejected_by_buyer = true;
          }
          if (party === "seller" || party === "both") {
            updated.acknowledged_by_seller = false;
            updated.rejected_by_seller = true;
          }
        } else {
          if (party === "buyer" || party === "both") {
            updated.acknowledged_by_buyer = false;
            updated.rejected_by_buyer = false;
          }
          if (party === "seller" || party === "both") {
            updated.acknowledged_by_seller = false;
            updated.rejected_by_seller = false;
          }
        }
        if (updated.rejected_by_buyer || updated.rejected_by_seller) {
          updated.status = "rejected";
        } else if (updated.acknowledged_by_buyer && updated.acknowledged_by_seller) {
          updated.status = "acknowledged";
        } else if (updated.acknowledged_by_buyer || updated.acknowledged_by_seller) {
          updated.status = "partially_acknowledged";
        } else {
          updated.status = "pending";
        }
        return updated;
      });
      return { ...prev, discrepancies: nextDiscs };
    });

    try {
      const next = await acknowledgeDiscrepancy(params.id, findingId, { party, action });
      setTrade(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${action} discrepancy`);
      void load({ quiet: true });
    } finally {
      setAckBusyId(null);
    }
  }

  async function onAcknowledgeAll(party, onlyHard = true) {
    setAckAllBusy(true);
    setError(null);

    // Optimistic UI update for bulk ack:
    setTrade((prev) => {
      if (!prev || !prev.discrepancies) return prev;
      const nextDiscs = prev.discrepancies.map((d) => {
        if (onlyHard && d.code !== "HARD_MISMATCH") return d;
        const updated = { ...d };
        if (party === "buyer" || party === "both") {
          updated.acknowledged_by_buyer = true;
          updated.rejected_by_buyer = false;
        }
        if (party === "seller" || party === "both") {
          updated.acknowledged_by_seller = true;
          updated.rejected_by_seller = false;
        }
        if (updated.acknowledged_by_buyer && updated.acknowledged_by_seller) {
          updated.status = "acknowledged";
        } else {
          updated.status = "partially_acknowledged";
        }
        return updated;
      });
      return { ...prev, discrepancies: nextDiscs };
    });

    try {
      const next = await acknowledgeAllDiscrepancies(params.id, {
        party,
        action: "acknowledge",
        only_hard: onlyHard,
      });
      setTrade(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge findings in bulk");
      void load({ quiet: true });
    } finally {
      setAckAllBusy(false);
    }
  }

  const [approveBusy, setApproveBusy] = useState(false);
  const [bankDirectory, setBankDirectory] = useState([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteBic, setInviteBic] = useState("");
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [inviteOrgName, setInviteOrgName] = useState("");
  const [inviteNote, setInviteNote] = useState("");
  const [inviteBusy, setInviteBusy] = useState(false);
  const [inviteResult, setInviteResult] = useState(null);
  const [showInviteForm, setShowInviteForm] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);

  useEffect(() => {
    if (showInviteForm && bankDirectory.length === 0) {
      void (async () => {
        try {
          const list = await listBankDirectory();
          setBankDirectory(list || []);
        } catch {
          // ignore
        }
      })();
    }
  }, [showInviteForm, bankDirectory.length]);

  function onSelectDirectoryBank(orgId) {
    setSelectedOrgId(orgId);
    if (!orgId) return;
    const found = bankDirectory.find((b) => b.id === orgId);
    if (found) {
      setInviteOrgName(found.name);
      setInviteBic(found.swift_bic || found.bank_code || "");
      if (found.contact_email) setInviteEmail(found.contact_email);
    }
  }

  async function onBankApprove(party) {
    setApproveBusy(true);
    setError(null);
    // Optimistic UI: mark the current bank as approved
    const approvedParty = party || trade?.user_bank_party || "buyer";
    setTrade((prev) => {
      if (!prev) return prev;
      const now = new Date().toISOString();
      if (approvedParty === "both") {
        return { ...prev, buyer_approved_at: now, seller_approved_at: now };
      }
      return approvedParty === "seller"
        ? { ...prev, seller_approved_at: now }
        : { ...prev, buyer_approved_at: now };
    });
    try {
      const next = await bankApproveTrade(params.id, { party: approvedParty });
      setTrade(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bank approval failed");
      void load({ quiet: true }); // revert optimistic on failure
    } finally {
      setApproveBusy(false);
    }
  }

  async function onSendInvite(e) {
    if (e) e.preventDefault();
    if (!inviteEmail) return;
    setInviteBusy(true);
    setError(null);
    try {
      const res = await inviteSellerBank(params.id, {
        recipient_email: inviteEmail.trim(),
        recipient_bic: inviteBic.trim() || null,
        target_org_id: selectedOrgId || null,
        recipient_org_name: inviteOrgName.trim() || null,
        note: inviteNote.trim() || null,
      });
      setInviteResult(res);
      await load({ quiet: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to invite seller bank");
    } finally {
      setInviteBusy(false);
    }
  }

  function copyInviteUrl(url) {
    const full = `${window.location.origin}${url}`;
    navigator.clipboard.writeText(full);
    setCopiedLink(true);
    setTimeout(() => setCopiedLink(false), 2000);
  }

  async function onDeleteTrade() {
    if (!trade) return;
    const ok = window.confirm(
      `Delete trade “${trade.name}”? This also removes its uploaded documents.`
    );
    if (!ok) return;
    setDeleteBusy(true);
    setError(null);
    try {
      await deleteTrade(trade.id);
      router.replace("/trades");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
      setDeleteBusy(false);
    }
  }

  if (!trade && !error) {
    return (
      <AppShell active="/trades" user={user}>
        <div className="space-y-4 py-6">
          <Skeleton className="h-8 w-48" />
          <Skeleton className="h-4 w-72" />
          <Skeleton className="h-64 w-full" />
        </div>
      </AppShell>
    );
  }

  const rulePack = trade?.rule_pack || {};
  const findings = trade?.discrepancies || [];
  const unackHardFindings = findings.filter(
    (f) => f.code === "HARD_MISMATCH" && !(f.acknowledged_by_buyer && f.acknowledged_by_seller)
  );
  const hardFindings = findings.filter((f) => f.code === "HARD_MISMATCH");
  const resolvedFindings = findings.filter(
    (f) => (f.acknowledged_by_buyer && f.acknowledged_by_seller) || f.code === "BILATERAL_MATCH"
  );

  // In default "all" view, maintain the stable original order so clicking buttons never jumps the cards!
  const displayedFindings = findings.filter((f) => {
    if (findingFilter === "action_required") {
      return (
        (f.code === "HARD_MISMATCH" && !(f.acknowledged_by_buyer && f.acknowledged_by_seller)) ||
        (trade?.user_bank_party === "seller"
          ? !f.acknowledged_by_seller && !f.rejected_by_seller
          : !f.acknowledged_by_buyer && !f.rejected_by_buyer)
      );
    }
    if (findingFilter === "hard") {
      return f.code === "HARD_MISMATCH";
    }
    if (findingFilter === "resolved") {
      return (f.acknowledged_by_buyer && f.acknowledged_by_seller) || f.code === "BILATERAL_MATCH";
    }
    return true;
  });

  const processingPack = trade?.packs?.find((p) =>
    ["queued", "preprocessing", "ocr", "extracting"].includes(p.status)
  );
  const isAdmin = ["owner", "admin"].includes(role) || trade?.created_by_user_id === user?.id;
  const canDelete = isAdmin;
  const isBilateral = Boolean(trade?.advising_bank_org_id);
  const banksApproved = isBilateral
    ? Boolean(trade?.buyer_approved_at && trade?.seller_approved_at)
    : Boolean(trade?.buyer_approved_at);
  const canAttest = banksApproved && unackHardFindings.length === 0 && (trade?.packs || []).length > 0;

  return (
    <AppShell active="/trades" user={user}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" className="-ml-2 h-8 px-2 text-muted-foreground" asChild>
          <Link href="/trades">
            <ArrowLeft className="h-4 w-4" />
            Back to trades
          </Link>
        </Button>
        {canDelete ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="text-destructive hover:bg-destructive/10 hover:text-destructive"
            disabled={deleteBusy}
            onClick={() => void onDeleteTrade()}
          >
            <Trash2 className="h-4 w-4" />
            {deleteBusy ? "Deleting…" : "Delete trade"}
          </Button>
        ) : null}
      </div>

      <div className="mb-6 animate-in-fade">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-primary">Trade</p>
          <Badge variant="outline" className="capitalize">
            {trade?.domain || "electronics"}
          </Badge>
          <Badge variant="secondary" className="capitalize">
            {trade?.status?.replaceAll("_", " ")}
          </Badge>
          <Badge variant={trade?.user_bank_party === "seller" ? "warning" : "default"} className="text-xs">
            {trade?.user_bank_party === "seller" ? "Seller's Bank (Advising)" : "Buyer's Bank (Issuing)"}
          </Badge>
        </div>
        <h2 className="mt-2 text-2xl font-semibold tracking-tight">{trade?.name}</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          {trade?.pack_count || 0} documents
          {findings.length ? ` · ${findings.length} finding(s)` : ""}
        </p>
        {trade?.user_bank_party === "seller" ? (
          <div className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-900 dark:text-amber-200">
            <span className="font-semibold">Counterparty Advising Bank Portal:</span> You have access to upload into the Seller columns, inspect bilateral document integrity, acknowledge discrepancy findings, and execute mutual bank approval for settlement.
          </div>
        ) : null}
        {rulePack.label ? (
          <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
            <span className="font-medium text-foreground">{rulePack.label}.</span>{" "}
            {rulePack.summary}
          </p>
        ) : null}
      </div>

      {error ? (
        <div className="mb-4">
          <Alert variant="destructive">{error}</Alert>
        </div>
      ) : null}

      {processingPack ? (
        <div className="mb-4">
          <ProgressBar
            current={processingPack.progress_current}
            total={processingPack.progress_total}
            message={processingPack.progress_message || `Processing ${processingPack.filename}…`}
          />
        </div>
      ) : null}

      <div className="space-y-4">
        {/* Two-Bank Access & Mutual Sign-Off Panel */}
        <Card className="border-primary/20 bg-muted/30 animate-in-up">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle className="text-base flex items-center gap-2">
                  <Building2 className="h-4 w-4 text-primary" />
                  Two-Bank Collaboration & Mutual Sign-Off
                </CardTitle>
                <CardDescription>
                  Bilateral trade execution: Issuing Bank (Buyer) controls credit terms; Advising Bank (Seller) presents counterparty proofs.
                </CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {trade?.user_bank_party === "buyer" && !trade?.advising_bank_org_id ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => setShowInviteForm(!showInviteForm)}
                  >
                    <UserPlus className="mr-1.5 h-3.5 w-3.5" />
                    {showInviteForm ? "Cancel Invite" : "Invite Seller's Bank"}
                  </Button>
                ) : null}

                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="border-emerald-600/40 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/10 font-medium"
                  onClick={() => setShowLiveCompare(true)}
                >
                  <Layers className="mr-1.5 h-3.5 w-3.5 text-emerald-600" />
                  Compare Live
                </Button>

                {isAdmin ? (
                  <>
                    <Button
                      type="button"
                      size="sm"
                      variant={trade?.buyer_approved_at ? "outline" : "default"}
                      className={
                        unackHardFindings.length === 0 && !trade?.buyer_approved_at
                          ? "bg-emerald-600 hover:bg-emerald-700 text-white font-medium ring-2 ring-emerald-500/50 shadow-xs"
                          : ""
                      }
                      disabled={approveBusy || Boolean(trade?.buyer_approved_at)}
                      onClick={() => void onBankApprove("buyer")}
                    >
                      <Shield className="mr-1.5 h-3.5 w-3.5" />
                      {trade?.buyer_approved_at ? "Buyer Bank Approved ✓" : "Sign Off as Buyer Bank"}
                    </Button>
                    {isBilateral ? (
                      <Button
                        type="button"
                        size="sm"
                        variant={trade?.seller_approved_at ? "outline" : "default"}
                        className={
                          unackHardFindings.length === 0 && !trade?.seller_approved_at
                            ? "bg-emerald-600 hover:bg-emerald-700 text-white font-medium ring-2 ring-emerald-500/50 shadow-xs"
                            : ""
                        }
                        disabled={approveBusy || Boolean(trade?.seller_approved_at)}
                        onClick={() => void onBankApprove("seller")}
                      >
                        <Shield className="mr-1.5 h-3.5 w-3.5" />
                        {trade?.seller_approved_at ? "Seller Bank Approved ✓" : "Sign Off as Seller Bank"}
                      </Button>
                    ) : null}
                    {isBilateral && (!trade?.buyer_approved_at || !trade?.seller_approved_at) ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        className="font-medium"
                        disabled={approveBusy}
                        onClick={() => void onBankApprove("both")}
                      >
                        Sign Off Both Banks (Admin)
                      </Button>
                    ) : null}
                  </>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    variant={trade?.user_bank_party === "seller" ? (trade?.seller_approved_at ? "outline" : "default") : (trade?.buyer_approved_at ? "outline" : "default")}
                    className={
                      unackHardFindings.length === 0 && !(trade?.user_bank_party === "seller" ? trade?.seller_approved_at : trade?.buyer_approved_at)
                        ? "bg-emerald-600 hover:bg-emerald-700 text-white font-medium ring-2 ring-emerald-500/50 shadow-xs animate-pulse"
                        : ""
                    }
                    disabled={approveBusy || (trade?.user_bank_party === "seller" ? Boolean(trade?.seller_approved_at) : Boolean(trade?.buyer_approved_at))}
                    onClick={() => void onBankApprove(trade?.user_bank_party || "buyer")}
                  >
                    <Shield className="mr-1.5 h-3.5 w-3.5" />
                    {approveBusy
                      ? "Signing off…"
                      : trade?.user_bank_party === "seller"
                        ? trade?.seller_approved_at
                          ? "Seller Bank Approved ✓"
                          : "Sign Off as Seller's Bank"
                        : trade?.buyer_approved_at
                          ? "Buyer Bank Approved ✓"
                          : "Sign Off as Buyer's Bank"}
                  </Button>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 pt-0">
            {unackHardFindings.length === 0 ? (
              <div className="p-2.5 rounded-lg border bg-background/80 text-xs flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                  <span>
                    <strong>Discrepancy findings settled.</strong>{" "}
                    {banksApproved
                      ? "Bank approval complete — trade is ready for on-chain attestation!"
                      : "Next step: Complete bank sign-off above to authorize attestation."}
                  </span>
                </div>
                <div className="flex items-center gap-2 text-[11px] font-mono">
                  <Badge variant={trade?.buyer_approved_at ? "success" : "outline"} className="text-[10px]">
                    Buyer: {trade?.buyer_approved_at ? "Approved" : "Pending Sign-Off"}
                  </Badge>
                  {isBilateral ? (
                    <Badge variant={trade?.seller_approved_at ? "success" : "outline"} className="text-[10px]">
                      Seller: {trade?.seller_approved_at ? "Approved" : "Pending Sign-Off"}
                    </Badge>
                  ) : null}
                </div>
              </div>
            ) : null}
            {showInviteForm ? (
              <form onSubmit={onSendInvite} className="p-3.5 rounded-lg border bg-background space-y-3 mb-2 shadow-xs">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold flex items-center gap-1.5">
                    <Building2 className="h-3.5 w-3.5 text-primary" />
                    Bilateral Bank Dispatch · Invite Counterparty (Advising Bank)
                  </div>
                  <Badge variant="outline" className="text-[10px]">
                    Bilateral ID Gated
                  </Badge>
                </div>

                {bankDirectory.length > 0 ? (
                  <div className="space-y-1">
                    <Label className="text-[11px] text-muted-foreground">Select from Registered Bank Directory (Optional)</Label>
                    <select
                      className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-xs"
                      value={selectedOrgId}
                      onChange={(e) => onSelectDirectoryBank(e.target.value)}
                    >
                      <option value="">-- Choose Registered Bank or Enter Details Below --</option>
                      {bankDirectory.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} {b.swift_bic ? `(BIC: ${b.swift_bic})` : b.bank_code ? `(${b.bank_code})` : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="space-y-1">
                    <Label className="text-[11px]">Bank SWIFT BIC / Bank Identifier</Label>
                    <Input
                      type="text"
                      placeholder="e.g. SCBLSGSGXXX or BNK-SG-001"
                      value={inviteBic}
                      onChange={(e) => setInviteBic(e.target.value.toUpperCase())}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label className="text-[11px]">Counterparty Trade Desk Email</Label>
                    <Input
                      type="email"
                      placeholder="counterparty.bank@example.com"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      required
                    />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <Label className="text-[11px]">Bank Organization Name (Optional)</Label>
                    <Input
                      type="text"
                      placeholder="e.g. Standard Chartered Bank (Singapore)"
                      value={inviteOrgName}
                      onChange={(e) => setInviteOrgName(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1 sm:col-span-2">
                    <Label className="text-[11px]">Message / LC Transmission Note (Optional)</Label>
                    <Input
                      type="text"
                      placeholder="e.g. Documentary presentation for Import LC 2026-001"
                      value={inviteNote}
                      onChange={(e) => setInviteNote(e.target.value)}
                    />
                  </div>
                </div>

                <div className="p-2.5 rounded-md bg-muted/40 border text-[11px] text-muted-foreground flex items-start gap-2">
                  <Shield className="h-4 w-4 text-emerald-600 shrink-0 mt-0.5" />
                  <span>
                    <strong>Enterprise Security Guarantee:</strong> This invitation is dispatched directly inside TradeDoc to the counterparty bank's workspace and cryptographically bound to Bank SWIFT BIC: <strong>{inviteBic || "(Unrestricted)"}</strong>. Only verified personnel from that bank can accept.
                  </span>
                </div>

                <div className="flex justify-end gap-2 pt-1">
                  <Button type="button" size="sm" variant="ghost" onClick={() => setShowInviteForm(false)}>
                    Close
                  </Button>
                  <Button type="submit" size="sm" disabled={inviteBusy || !inviteEmail}>
                    <UserPlus className="mr-1.5 h-3.5 w-3.5" />
                    {inviteBusy ? "Dispatching…" : "Dispatch Bilateral Invitation"}
                  </Button>
                </div>
              </form>
            ) : null}

            {inviteResult ? (
              <div className="p-3 bg-emerald-500/10 rounded-lg border border-emerald-500/30 space-y-2 text-xs">
                <div className="flex items-center gap-2 text-emerald-800 dark:text-emerald-300 font-medium">
                  <CheckCircle className="h-4 w-4 text-emerald-600" />
                  <span>{inviteResult.message}</span>
                </div>
                {inviteResult.invite_url ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-emerald-500/20 text-muted-foreground">
                    <div>
                      <span className="font-semibold text-foreground">Fallback Secure Link: </span>
                      <span className="font-mono text-[11px]">{inviteResult.invite_url}</span>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-7 text-xs"
                      onClick={() => copyInviteUrl(inviteResult.invite_url)}
                    >
                      {copiedLink ? <Check className="mr-1 h-3 w-3" /> : <Copy className="mr-1 h-3 w-3" />}
                      {copiedLink ? "Copied" : "Copy Link"}
                    </Button>
                  </div>
                ) : null}
              </div>
            ) : null}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
              <div className="p-3 rounded-lg border bg-background">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                    Buyer's Bank (Issuing Bank)
                  </span>
                  <Badge variant={trade?.buyer_approved_at ? "success" : "muted"} className="text-[10px]">
                    {trade?.buyer_approved_at ? "Approved" : "Pending Sign-Off"}
                  </Badge>
                </div>
                <div className="mt-1 text-sm font-medium">Master Controller (LC Issuer)</div>
                <div className="mt-0.5 text-xs text-muted-foreground">
                  {trade?.buyer_approved_at
                    ? `Approved on ${new Date(trade.buyer_approved_at).toLocaleDateString()}`
                    : "Awaiting documentary examination completion"}
                </div>
              </div>

              <div className="p-3 rounded-lg border bg-background">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                    Seller's Bank (Advising Bank)
                  </span>
                  <Badge
                    variant={trade?.seller_approved_at ? "success" : trade?.advising_bank_org_id ? "warning" : "outline"}
                    className="text-[10px]"
                  >
                    {trade?.seller_approved_at
                      ? "Approved"
                      : trade?.advising_bank_org_id
                        ? "Pending Sign-Off"
                        : "Not Connected"}
                  </Badge>
                </div>
                <div className="mt-1 text-sm font-medium">
                  {trade?.advising_bank_name || (trade?.advising_bank_org_id ? "Seller Bank Org" : "Awaiting Counterparty Connection")}
                </div>
                <div className="mt-0.5 text-xs text-muted-foreground">
                  {trade?.seller_approved_at
                    ? `Approved on ${new Date(trade.seller_approved_at).toLocaleDateString()}`
                    : trade?.advising_bank_org_id
                      ? "Connected · Restricted to seller uploads & sign-off"
                      : "Invite counterparty bank to collaborate on presentation"}
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card className="animate-in-up">
          <CardHeader>
            <CardTitle className="text-base">Documents · Seller vs Buyer</CardTitle>
            <CardDescription>
              Upload each side separately when copies can differ, or one shared file when the
              document is the same for both (e.g. the LC). Clubbed PDFs still fill multiple rows.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {trade ? (
              <TradeDocsTable
                trade={trade}
                onChanged={() => load()}
                onError={(msg) => setError(msg)}
              />
            ) : null}
          </CardContent>
        </Card>

        {(rulePack.guidelines || []).length ? (
          <Card className="animate-in-fade">
            <CardHeader>
              <CardTitle className="text-base">Rule notes</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {(rulePack.guidelines || []).slice(0, 4).map((g) => (
                <p key={g} className="border-l-2 border-primary/40 pl-3 text-sm text-muted-foreground">
                  {g}
                </p>
              ))}
            </CardContent>
          </Card>
        ) : null}

        <Card className="animate-in-fade">
          <CardHeader className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <CardTitle className="text-base">Discrepancy findings</CardTitle>
                <CardDescription>
                  Core UCP field matches plus domain extras for {trade?.domain || "electronics"}.
                </CardDescription>
              </div>
            </div>
            {/* Action toolbar — full-width row so buttons never overflow */}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="default"
                size="sm"
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-medium shadow-xs"
                onClick={() => setShowLiveCompare(true)}
              >
                <Layers className="h-4 w-4 mr-1.5" />
                Compare Live
              </Button>
              <Button size="sm" variant="outline" onClick={onDownloadMemo} disabled={memoBusy}>
                <Download className="h-4 w-4" />
                {memoBusy ? "Preparing…" : "Download memo"}
              </Button>
              <Button size="sm" variant="outline" onClick={onRunBilateral} disabled={checkBusy || !(trade?.packs || []).length}>
                <Scale className="h-4 w-4" />
                {checkBusy ? "Comparing…" : "Bilateral Compare"}
              </Button>
              <Button size="sm" onClick={onRunChecks} disabled={checkBusy || !(trade?.packs || []).length}>
                <Play className="h-4 w-4" />
                {checkBusy ? "Running…" : "Run checks"}
              </Button>
              <Button
                size="sm"
                variant={canAttest ? "default" : "secondary"}
                className={canAttest ? "bg-emerald-600 hover:bg-emerald-700 text-white font-medium ring-2 ring-emerald-500/40" : ""}
                onClick={onAttestTrade}
                disabled={attestBusy || !(trade?.packs || []).length}
                title={
                  unackHardFindings.length > 0
                    ? `${unackHardFindings.length} hard mismatch(es) require mutual acknowledgment before attestation`
                    : isBilateral && (!trade?.buyer_approved_at || !trade?.seller_approved_at)
                      ? "Both banks must sign off before attestation"
                      : !isBilateral && !trade?.buyer_approved_at
                        ? "Buyer's Bank must sign off before attestation"
                        : "Attest trade on-chain"
                }
              >
                <Shield className="h-4 w-4 mr-1.5" />
                {attestBusy ? "Attesting…" : "Attest trade"}
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {error ? (
              <div className="mb-3">
                <Alert variant="destructive" className="py-2 text-xs flex items-center justify-between">
                  <span>{error}</span>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="h-6 w-6 p-0 hover:bg-destructive/20 text-destructive"
                    onClick={() => setError(null)}
                  >
                    <X className="h-3.5 w-3.5" />
                  </Button>
                </Alert>
              </div>
            ) : null}

            {unackHardFindings.length > 0 ? (
              <div className="mb-3.5 rounded-lg border border-destructive/40 bg-destructive/10 p-3.5 flex flex-wrap items-center justify-between gap-3 shadow-xs">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="h-5 w-5 text-destructive shrink-0 mt-0.5" />
                  <div>
                    <div className="text-sm font-semibold text-destructive flex items-center gap-2">
                      <span>{unackHardFindings.length} Finding(s) Exceed Tolerance & Require Mutual Acknowledgment</span>
                      <Badge variant="destructive" className="text-[10px] uppercase">
                        Blocks Attestation
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground mt-1">
                      Both Buyer's Bank and Seller's Bank must acknowledge these findings before attesting the trade:{" "}
                      <span className="font-mono font-semibold text-foreground">
                        {unackHardFindings.map((f) => f.field || f.name).join(", ")}
                      </span>
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="default"
                    className="bg-destructive hover:bg-destructive/90 text-white text-xs h-8 shadow-xs font-medium"
                    disabled={ackAllBusy}
                    onClick={() => onAcknowledgeAll(trade?.user_bank_party || "buyer", true)}
                  >
                    <CheckCheck className="h-3.5 w-3.5 mr-1.5" />
                    {ackAllBusy
                      ? "Acknowledging…"
                      : `Acknowledge All Blocking (${trade?.user_bank_party === "seller" ? "Seller Bank" : "Buyer Bank"})`}
                  </Button>
                </div>
              </div>
            ) : null}

            {findings.length > 0 ? (
              <div className="flex items-center gap-1.5 border-b pb-2 mb-3">
                <Button
                  type="button"
                  size="sm"
                  variant={findingFilter === "all" ? "secondary" : "ghost"}
                  className="h-7 text-xs px-2.5"
                  onClick={() => setFindingFilter("all")}
                >
                  All ({findings.length})
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={findingFilter === "action_required" ? "secondary" : "ghost"}
                  className={`h-7 text-xs px-2.5 ${unackHardFindings.length > 0 ? "text-destructive font-semibold" : ""}`}
                  onClick={() => setFindingFilter("action_required")}
                >
                  {unackHardFindings.length > 0 && (
                    <span className="inline-block w-2 h-2 rounded-full bg-destructive mr-1.5 animate-pulse" />
                  )}
                  Action Required ({unackHardFindings.length})
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={findingFilter === "hard" ? "secondary" : "ghost"}
                  className="h-7 text-xs px-2.5"
                  onClick={() => setFindingFilter("hard")}
                >
                  Hard Mismatches ({hardFindings.length})
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={findingFilter === "resolved" ? "secondary" : "ghost"}
                  className="h-7 text-xs px-2.5"
                  onClick={() => setFindingFilter("resolved")}
                >
                  Resolved ({resolvedFindings.length})
                </Button>
              </div>
            ) : null}

            {displayedFindings.length === 0 ? (
              <p className="text-sm text-muted-foreground py-4 text-center">
                {findings.length === 0
                  ? "No findings yet. Upload seller/buyer documents, then run checks or bilateral compare."
                  : "No findings match the selected filter."}
              </p>
            ) : (
              <ScrollArea className="max-h-[520px]">
                <div className="space-y-3 pr-1">
                  {displayedFindings.map((f, i) => {
                    const isHard = f.code === "HARD_MISMATCH";
                    const isTol = f.code === "TOLERANCE_FLAG";
                    const isSusp = f.code === "SUSPICIOUS_CHANGE";
                    const isMatch = f.code === "BILATERAL_MATCH";
                    const isUnackHard = isHard && !(f.acknowledged_by_buyer && f.acknowledged_by_seller);
                    return (
                      <div
                        key={f.id || `${f.code}-${f.field}-${i}`}
                        className={`rounded-lg border px-3.5 py-3 text-sm transition-colors ${
                          isUnackHard
                            ? "border-destructive/60 bg-destructive/10 ring-1 ring-destructive/30"
                            : isHard
                              ? "border-destructive/40 bg-destructive/5"
                              : isTol
                                ? "border-amber-500/40 bg-amber-500/5"
                                : isMatch
                                  ? "border-success/40 bg-success/5"
                                  : "hover:bg-muted/40"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant={isMatch ? "success" : isHard ? "destructive" : isTol ? "warning" : "outline"}>
                              {f.code}
                            </Badge>
                            {isUnackHard ? (
                              <Badge variant="destructive" className="text-[10px] uppercase font-bold tracking-wide animate-pulse">
                                ⚠️ Blocks Attestation
                              </Badge>
                            ) : null}
                            <Badge variant={severityVariant(f.severity)} className="capitalize">
                              {f.severity}
                            </Badge>
                            {f.doc_type ? (
                              <Badge variant="outline" className="text-xs uppercase">
                                {f.doc_type.replace(/_/g, " ")}
                              </Badge>
                            ) : null}
                            {f.field ? (
                              <span className="text-xs font-mono text-muted-foreground">{f.field}</span>
                            ) : null}
                          </div>
                          {f.diff_value ? (
                            <span className="text-xs font-semibold px-2 py-0.5 rounded bg-background border">
                              Diff: {f.diff_value}
                            </span>
                          ) : null}
                        </div>

                        <p className="mt-2 text-foreground font-medium">{f.message}</p>

                        {f.tolerance_source ? (
                          <div className="mt-1 text-xs text-muted-foreground">
                            <span className="font-semibold">Tolerance standard:</span> {f.tolerance_source}
                          </div>
                        ) : null}

                        {f.left_value && f.right_value ? (
                          <div className="mt-2 grid grid-cols-2 gap-2 text-xs bg-background/80 p-2 rounded border">
                            <div>
                              <span className="text-muted-foreground font-semibold">{f.left_doc || "Seller presentation"}:</span>
                              <div className="font-mono text-foreground mt-0.5">{f.left_value}</div>
                            </div>
                            <div>
                              <span className="text-muted-foreground font-semibold">{f.right_doc || "Buyer copy"}:</span>
                              <div className="font-mono text-foreground mt-0.5">{f.right_value}</div>
                            </div>
                          </div>
                        ) : null}

                        {f.code !== "BILATERAL_MATCH" && f.id ? (
                          <div className="mt-2.5 pt-2 border-t flex flex-col gap-2 text-xs">
                            {/* Status badges row */}
                            <div className="flex flex-wrap items-center gap-3">
                              <span className="inline-flex items-center gap-1.5">
                                <span className="font-semibold text-muted-foreground text-[11px]">Buyer Bank:</span>
                                {f.rejected_by_buyer ? (
                                  <Badge variant="destructive" className="text-[10px] py-0 px-1.5 bg-destructive/15 text-destructive border-destructive/30 font-medium">
                                    ✕ Rejected
                                  </Badge>
                                ) : f.acknowledged_by_buyer ? (
                                  <Badge variant="success" className="text-[10px] py-0 px-1.5 bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30 font-medium">
                                    ✓ Acknowledged
                                  </Badge>
                                ) : (
                                  <Badge variant="outline" className="text-[10px] py-0 px-1.5 text-muted-foreground">
                                    Pending
                                  </Badge>
                                )}
                              </span>
                              <span className="inline-flex items-center gap-1.5">
                                <span className="font-semibold text-muted-foreground text-[11px]">Seller Bank:</span>
                                {f.rejected_by_seller ? (
                                  <Badge variant="destructive" className="text-[10px] py-0 px-1.5 bg-destructive/15 text-destructive border-destructive/30 font-medium">
                                    ✕ Rejected
                                  </Badge>
                                ) : f.acknowledged_by_seller ? (
                                  <Badge variant="success" className="text-[10px] py-0 px-1.5 bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30 font-medium">
                                    ✓ Acknowledged
                                  </Badge>
                                ) : (
                                  <Badge variant="outline" className="text-[10px] py-0 px-1.5 text-muted-foreground">
                                    Pending
                                  </Badge>
                                )}
                              </span>
                            </div>

                            {/* Action buttons row */}
                            <div className="flex flex-wrap items-center gap-1.5">
                              {trade?.user_bank_party === "seller" ? (
                                <div className="flex flex-wrap items-center gap-1.5">
                                  {f.acknowledged_by_seller ? (
                                    <>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-muted-foreground hover:text-foreground"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "seller", "unacknowledge")}
                                      >
                                        <RotateCcw className="h-3 w-3 mr-1" />
                                        Not Acknowledge
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs border-destructive/40 text-destructive hover:bg-destructive/10"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "seller", "reject")}
                                      >
                                        <X className="h-3 w-3 mr-1" />
                                        Reject
                                      </Button>
                                    </>
                                  ) : f.rejected_by_seller ? (
                                    <>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-emerald-600 hover:text-emerald-700 hover:bg-emerald-500/10 border-emerald-500/30"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "seller", "acknowledge")}
                                      >
                                        <Check className="h-3 w-3 mr-1" />
                                        Ack as Seller's Bank
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-muted-foreground hover:text-foreground"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "seller", "unacknowledge")}
                                      >
                                        <RotateCcw className="h-3 w-3 mr-1" />
                                        Undo Rejection
                                      </Button>
                                    </>
                                  ) : (
                                    <>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-emerald-600 hover:text-emerald-700 hover:bg-emerald-500/10 border-emerald-500/30"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "seller", "acknowledge")}
                                      >
                                        <Check className="h-3 w-3 mr-1" />
                                        Ack as Seller's Bank
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs border-destructive/40 text-destructive hover:bg-destructive/10"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "seller", "reject")}
                                      >
                                        <X className="h-3 w-3 mr-1" />
                                        Reject
                                      </Button>
                                    </>
                                  )}
                                </div>
                              ) : trade?.advising_bank_org_id ? (
                                <div className="flex flex-wrap items-center gap-1.5">
                                  {f.acknowledged_by_buyer ? (
                                    <>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-muted-foreground hover:text-foreground"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "buyer", "unacknowledge")}
                                      >
                                        <RotateCcw className="h-3 w-3 mr-1" />
                                        Not Acknowledge
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs border-destructive/40 text-destructive hover:bg-destructive/10"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "buyer", "reject")}
                                      >
                                        <X className="h-3 w-3 mr-1" />
                                        Reject
                                      </Button>
                                    </>
                                  ) : f.rejected_by_buyer ? (
                                    <>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-emerald-600 hover:text-emerald-700 hover:bg-emerald-500/10 border-emerald-500/30"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "buyer", "acknowledge")}
                                      >
                                        <Check className="h-3 w-3 mr-1" />
                                        Ack as Buyer's Bank
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-muted-foreground hover:text-foreground"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "buyer", "unacknowledge")}
                                      >
                                        <RotateCcw className="h-3 w-3 mr-1" />
                                        Undo Rejection
                                      </Button>
                                    </>
                                  ) : (
                                    <>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs text-emerald-600 hover:text-emerald-700 hover:bg-emerald-500/10 border-emerald-500/30"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "buyer", "acknowledge")}
                                      >
                                        <Check className="h-3 w-3 mr-1" />
                                        Ack as Buyer's Bank
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="outline"
                                        className="h-7 text-xs border-destructive/40 text-destructive hover:bg-destructive/10"
                                        disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                        onClick={() => onAcknowledgeFinding(f.id, "buyer", "reject")}
                                      >
                                        <X className="h-3 w-3 mr-1" />
                                        Reject
                                      </Button>
                                    </>
                                  )}
                                </div>
                              ) : (
                                <div className="flex flex-wrap items-center gap-2">
                                  {/* Buyer Bank Controls */}
                                  <div className="flex flex-wrap items-center gap-1 rounded border px-2 py-1 bg-background/60">
                                    <span className="text-[11px] font-semibold text-muted-foreground mr-0.5">Buyer:</span>
                                    {f.acknowledged_by_buyer ? (
                                      <>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "buyer", "unacknowledge")}
                                        >
                                          <RotateCcw className="h-2.5 w-2.5 mr-1" />
                                          Not Ack
                                        </Button>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-destructive border-destructive/30 hover:bg-destructive/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "buyer", "reject")}
                                        >
                                          <X className="h-2.5 w-2.5 mr-1" />
                                          Reject
                                        </Button>
                                      </>
                                    ) : f.rejected_by_buyer ? (
                                      <>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-emerald-600 border-emerald-500/30 hover:bg-emerald-500/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "buyer", "acknowledge")}
                                        >
                                          <Check className="h-2.5 w-2.5 mr-1" />
                                          Ack
                                        </Button>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "buyer", "unacknowledge")}
                                        >
                                          <RotateCcw className="h-2.5 w-2.5 mr-1" />
                                          Undo Rej
                                        </Button>
                                      </>
                                    ) : (
                                      <>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-emerald-600 border-emerald-500/30 hover:bg-emerald-500/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "buyer", "acknowledge")}
                                        >
                                          <Check className="h-2.5 w-2.5 mr-1" />
                                          Ack
                                        </Button>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-destructive border-destructive/30 hover:bg-destructive/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "buyer", "reject")}
                                        >
                                          <X className="h-2.5 w-2.5 mr-1" />
                                          Reject
                                        </Button>
                                      </>
                                    )}
                                  </div>

                                  {/* Seller Bank Controls */}
                                  <div className="flex flex-wrap items-center gap-1 rounded border px-2 py-1 bg-background/60">
                                    <span className="text-[11px] font-semibold text-muted-foreground mr-0.5">Seller:</span>
                                    {f.acknowledged_by_seller ? (
                                      <>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "seller", "unacknowledge")}
                                        >
                                          <RotateCcw className="h-2.5 w-2.5 mr-1" />
                                          Not Ack
                                        </Button>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-destructive border-destructive/30 hover:bg-destructive/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "seller", "reject")}
                                        >
                                          <X className="h-2.5 w-2.5 mr-1" />
                                          Reject
                                        </Button>
                                      </>
                                    ) : f.rejected_by_seller ? (
                                      <>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-emerald-600 border-emerald-500/30 hover:bg-emerald-500/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "seller", "acknowledge")}
                                        >
                                          <Check className="h-2.5 w-2.5 mr-1" />
                                          Ack
                                        </Button>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "seller", "unacknowledge")}
                                        >
                                          <RotateCcw className="h-2.5 w-2.5 mr-1" />
                                          Undo Rej
                                        </Button>
                                      </>
                                    ) : (
                                      <>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-emerald-600 border-emerald-500/30 hover:bg-emerald-500/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "seller", "acknowledge")}
                                        >
                                          <Check className="h-2.5 w-2.5 mr-1" />
                                          Ack
                                        </Button>
                                        <Button
                                          type="button"
                                          size="sm"
                                          variant="outline"
                                          className="h-6 px-2 text-[11px] text-destructive border-destructive/30 hover:bg-destructive/10"
                                          disabled={Boolean(ackBusyId && ackBusyId.startsWith(f.id))}
                                          onClick={() => onAcknowledgeFinding(f.id, "seller", "reject")}
                                        >
                                          <X className="h-2.5 w-2.5 mr-1" />
                                          Reject
                                        </Button>
                                      </>
                                    )}
                                  </div>
                                </div>
                              )}
                            </div>
                          </div>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              </ScrollArea>
            )}
            {(trade?.packs || []).length ? (
              <>
                <Separator className="my-4" />
                <div className="flex flex-wrap gap-2">
                  {trade.packs.map((p) => (
                    <Badge key={p.id} variant="secondary" className="gap-1">
                      <Link href={`/cases/${p.id}`} className="hover:underline">
                        {p.filename}
                      </Link>
                      <span className="text-muted-foreground">· {p.party || "single"}</span>
                    </Badge>
                  ))}
                </div>
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <LiveCompareModal
        tradeId={params.id}
        isOpen={showLiveCompare}
        onClose={() => setShowLiveCompare(false)}
        onAcknowledgeFinding={onAcknowledgeFinding}
      />
    </AppShell>
  );
}

export default function TradeDetailPage() {
  return <AuthGuard>{(user) => <TradeDetailInner user={user} />}</AuthGuard>;
}
