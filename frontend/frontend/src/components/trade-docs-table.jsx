"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Circle, FileStack, Plus, Trash2 } from "lucide-react";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  addTradeDocType,
  deletePack,
  processPack,
  removeTradeDocType,
  uploadPack,
} from "@/lib/api";

const ADDABLE_DOCS = [
  { value: "letter_of_credit", label: "Letter of credit", defaultMode: "shared" },
  { value: "commercial_invoice", label: "Commercial invoice", defaultMode: "dual" },
  { value: "packing_list", label: "Packing list", defaultMode: "dual" },
  { value: "bill_of_lading", label: "Bill of lading", defaultMode: "dual" },
  { value: "certificate_of_origin", label: "Certificate of origin", defaultMode: "dual" },
  { value: "insurance", label: "Insurance", defaultMode: "dual" },
  { value: "bis_certificate", label: "BIS certificate", defaultMode: "dual" },
  { value: "wpc_eta", label: "WPC / ETA", defaultMode: "dual" },
  { value: "test_certificate", label: "Test / conformity certificate", defaultMode: "dual" },
  { value: "qq_certificate", label: "Q&Q / dip test certificate", defaultMode: "dual" },
  { value: "arai_type_approval", label: "ARAI type approval", defaultMode: "dual" },
  { value: "other", label: "Other / custom", defaultMode: "dual" },
];

function StatusCell({ present, packId, onRemovePack, busy }) {
  if (present && packId) {
    return (
      <div className="flex items-center gap-1.5">
        <Link href={`/cases/${packId}`} className="inline-flex items-center gap-1.5">
          <CheckCircle2 className="h-4 w-4 text-success" />
          <Badge variant="success">Uploaded</Badge>
        </Link>
        {onRemovePack ? (
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7 text-muted-foreground hover:text-destructive"
            disabled={busy}
            title="Remove this upload"
            onClick={() => onRemovePack(packId)}
          >
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        ) : null}
      </div>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-muted-foreground">
      <Circle className="h-4 w-4" />
      <Badge variant="muted">Missing</Badge>
    </span>
  );
}

function slugifyDocName(name) {
  return name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 64);
}

export function TradeDocsTable({ trade, onChanged, onError }) {
  const [busyKey, setBusyKey] = useState(null);
  const [adding, setAdding] = useState(false);
  const [newDoc, setNewDoc] = useState("test_certificate");
  const [customName, setCustomName] = useState("");
  const [uploadMode, setUploadMode] = useState("dual");
  const fileRef = useRef(null);
  const pendingRef = useRef(null);
  const hasAdvisingBank = Boolean(trade?.advising_bank_org_id);
  const isSellerParty = trade?.user_bank_party === "seller";

  const matrix = trade?.doc_matrix?.length
    ? trade.doc_matrix
    : Object.keys(trade?.doc_checklist || {}).map((doc_type) => ({
        doc_type,
        label: doc_type.replaceAll("_", " "),
        required: true,
        upload_mode: doc_type === "letter_of_credit" ? "shared" : "dual",
        seller: Boolean(trade.doc_checklist[doc_type]),
        buyer: false,
        seller_pack_id: null,
        buyer_pack_id: null,
      }));

  function pickFile({ party, docType, clubbed = false }) {
    pendingRef.current = { party, docType, clubbed };
    if (fileRef.current) {
      fileRef.current.value = "";
      fileRef.current.click();
    }
  }

  async function onFileChosen(e) {
    const file = e.target.files?.[0];
    const pending = pendingRef.current;
    pendingRef.current = null;
    if (!file || !pending) return;

    const key = pending.clubbed
      ? `clubbed-${pending.party}`
      : `${pending.docType}-${pending.party}`;
    setBusyKey(key);
    onError?.(null);
    try {
      const pack = await uploadPack(file, {
        declaredDocType: pending.clubbed ? "auto" : pending.docType,
        party: pending.party,
        tradeId: trade.id,
        dealId: trade.deal_id || null,
        domain: trade.domain,
        isClubbed: pending.clubbed,
      });
      await processPack(pack.id);
      await onChanged?.();
    } catch (err) {
      onError?.(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusyKey(null);
    }
  }

  function onDocTypeChange(value) {
    setNewDoc(value);
    const preset = ADDABLE_DOCS.find((d) => d.value === value);
    setUploadMode(preset?.defaultMode || "dual");
    if (value !== "other") setCustomName("");
  }

  async function onAddDocType() {
    const isCustom = newDoc === "other";
    const label = isCustom ? customName.trim() : ADDABLE_DOCS.find((d) => d.value === newDoc)?.label;
    const docType = isCustom ? slugifyDocName(customName) : newDoc;
    if (!docType || (isCustom && customName.trim().length < 2)) {
      onError?.("Enter a document name to add a custom row");
      return;
    }
    setAdding(true);
    onError?.(null);
    try {
      await addTradeDocType(trade.id, docType, {
        label: label || docType.replaceAll("_", " "),
        uploadMode,
      });
      setCustomName("");
      await onChanged?.();
    } catch (err) {
      onError?.(err instanceof Error ? err.message : "Could not add document type");
    } finally {
      setAdding(false);
    }
  }

  async function onRemovePack(packId) {
    if (!packId) return;
    const ok = window.confirm("Remove this uploaded document from the trade?");
    if (!ok) return;
    setBusyKey(`del-${packId}`);
    onError?.(null);
    try {
      await deletePack(packId);
      await onChanged?.();
    } catch (err) {
      onError?.(err instanceof Error ? err.message : "Could not remove upload");
    } finally {
      setBusyKey(null);
    }
  }

  async function onRemoveRow(docType, label) {
    const ok = window.confirm(
      `Remove “${label || docType}” from this checklist? Uploaded files are kept until you delete them separately.`
    );
    if (!ok) return;
    setBusyKey(`row-${docType}`);
    onError?.(null);
    try {
      await removeTradeDocType(trade.id, docType);
      await onChanged?.();
    } catch (err) {
      onError?.(err instanceof Error ? err.message : "Could not remove row");
    } finally {
      setBusyKey(null);
    }
  }

  const existing = new Set(matrix.map((r) => r.doc_type));
  const addable = ADDABLE_DOCS.filter((d) => d.value === "other" || !existing.has(d.value));
  const busy = Boolean(busyKey);

  return (
    <div className="space-y-4">
      <input
        ref={fileRef}
        type="file"
        accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp,.html,.htm"
        className="hidden"
        onChange={(e) => void onFileChosen(e)}
      />

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Document</TableHead>
              <TableHead>Seller</TableHead>
              <TableHead>Buyer</TableHead>
              <TableHead>Bilateral Integrity</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {matrix.map((row) => {
              const shared = (row.upload_mode || "dual") === "shared";
              const sharedPackId =
                row.seller_pack_id && row.seller_pack_id === row.buyer_pack_id
                  ? row.seller_pack_id
                  : null;
              return (
                <TableRow key={row.doc_type}>
                  <TableCell>
                    <div className="font-medium capitalize">{row.label}</div>
                    <div className="mt-0.5 flex flex-wrap gap-1">
                      {!row.required ? (
                        <Badge variant="outline" className="text-[10px]">
                          Extra
                        </Badge>
                      ) : null}
                      <Badge variant="muted" className="text-[10px]">
                        {shared ? "1 shared file" : "Seller + buyer"}
                      </Badge>
                    </div>
                  </TableCell>
                  <TableCell>
                    <StatusCell
                      present={row.seller}
                      packId={row.seller_pack_id}
                      busy={busy}
                      onRemovePack={
                        shared && sharedPackId
                          ? undefined
                          : row.seller_pack_id
                            ? (id) => void onRemovePack(id)
                            : undefined
                      }
                    />
                  </TableCell>
                  <TableCell>
                    <StatusCell
                      present={row.buyer}
                      packId={row.buyer_pack_id}
                      busy={busy}
                      onRemovePack={
                        shared && sharedPackId
                          ? (id) => void onRemovePack(id)
                          : row.buyer_pack_id && row.buyer_pack_id !== row.seller_pack_id
                            ? (id) => void onRemovePack(id)
                            : undefined
                      }
                    />
                  </TableCell>
                  <TableCell>
                    {row.comparison_status === "match" ? (
                      <Badge variant="success" className="gap-1 text-[11px]">
                        <CheckCircle2 className="h-3 w-3" /> Identical
                      </Badge>
                    ) : row.comparison_status === "tolerance_flag" ? (
                      <Badge variant="warning" className="text-[11px]" title={row.comparison_summary || "Variance within regulatory tolerance"}>
                        Within Tolerance
                      </Badge>
                    ) : row.comparison_status === "hard_mismatch" ? (
                      <Badge variant="destructive" className="text-[11px]" title={row.comparison_summary || "Discrepancy exceeds allowed tolerance"}>
                        Exceeds Tolerance
                      </Badge>
                    ) : row.comparison_status === "dual_uploaded" ? (
                      <Badge variant="secondary" className="text-[11px]">
                        Both Presented
                      </Badge>
                    ) : row.comparison_status === "shared" ? (
                      <span className="text-xs text-muted-foreground">Shared Doc</span>
                    ) : (
                      <span className="text-xs text-muted-foreground">Awaiting presentation</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-1">
                      {shared ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={busy || isSellerParty}
                          title={
                            isSellerParty
                              ? "Shared LC is issued and uploaded by Buyer's Bank (Issuing Bank)"
                              : "Upload one file for both seller and buyer"
                          }
                          onClick={() =>
                            pickFile({ party: "shared", docType: row.doc_type, clubbed: false })
                          }
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Upload
                        </Button>
                      ) : (
                        <>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={busy || (hasAdvisingBank && !isSellerParty)}
                            title={
                              hasAdvisingBank && !isSellerParty
                                ? "Seller's Bank is connected. Only the Seller's Bank can upload seller presentation documents."
                                : "Upload seller presentation document"
                            }
                            onClick={() =>
                              pickFile({ party: "seller", docType: row.doc_type, clubbed: false })
                            }
                          >
                            <Plus className="h-3.5 w-3.5" />
                            Seller
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={busy || isSellerParty}
                            title={
                              isSellerParty
                                ? "Seller's Bank cannot upload into buyer presentation columns"
                                : "Upload buyer document"
                            }
                            onClick={() =>
                              pickFile({ party: "buyer", docType: row.doc_type, clubbed: false })
                            }
                          >
                            <Plus className="h-3.5 w-3.5" />
                            Buyer
                          </Button>
                        </>
                      )}
                      {trade?.user_bank_party !== "seller" ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          className="text-muted-foreground hover:text-destructive"
                          disabled={busy}
                          title="Remove this document row"
                          onClick={() => void onRemoveRow(row.doc_type, row.label)}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      ) : null}
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex flex-wrap items-end gap-2">
          <div className="space-y-1">
            <Label className="text-xs text-muted-foreground">Document type</Label>
            <Select value={newDoc} onValueChange={onDocTypeChange}>
              <SelectTrigger className="w-[220px]">
                <SelectValue placeholder="Document type" />
              </SelectTrigger>
              <SelectContent>
                {addable.map((d) => (
                  <SelectItem key={d.value} value={d.value}>
                    {d.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {newDoc === "other" ? (
            <div className="space-y-1">
              <Label className="text-xs text-muted-foreground">Document name</Label>
              <Input
                className="w-[200px]"
                placeholder="e.g. Phytosanitary certificate"
                value={customName}
                onChange={(e) => setCustomName(e.target.value)}
              />
            </div>
          ) : null}
          <div className="space-y-1">
            <Label className="text-xs text-muted-foreground">Files for this row</Label>
            <Select value={uploadMode} onValueChange={setUploadMode}>
              <SelectTrigger className="w-[200px]">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="shared">1 shared file (both sides)</SelectItem>
                <SelectItem value="dual">2 files (seller + buyer)</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button type="button" variant="secondary" disabled={adding} onClick={() => void onAddDocType()}>
            <Plus className="h-4 w-4" />
            {adding ? "Adding…" : "Add row"}
          </Button>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={busy || (hasAdvisingBank && !isSellerParty)}
            title={
              hasAdvisingBank && !isSellerParty
                ? "Seller's Bank is connected. Only the Seller's Bank can upload seller-side dossier."
                : "Upload seller-side clubbed dossier"
            }
            onClick={() => pickFile({ party: "seller", docType: "auto", clubbed: true })}
          >
            <FileStack className="h-4 w-4" />
            {busyKey === "clubbed-seller" ? "Processing…" : "Clubbed PDF · Seller"}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={busy || isSellerParty}
            title={
              isSellerParty
                ? "Seller's Bank cannot upload buyer-side clubbed dossier"
                : "Upload buyer-side clubbed dossier"
            }
            onClick={() => pickFile({ party: "buyer", docType: "auto", clubbed: true })}
          >
            <FileStack className="h-4 w-4" />
            {busyKey === "clubbed-buyer" ? "Processing…" : "Clubbed PDF · Buyer"}
          </Button>
        </div>
      </div>

      <p className="text-xs text-muted-foreground">
        Clubbed PDFs add any newly detected doc types as Extra rows (green when present). Default
        required docs stay Missing until found. Use the trash on a cell to delete an upload, or on
        the row to hide that document type from the checklist.
      </p>
    </div>
  );
}
