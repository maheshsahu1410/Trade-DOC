"use client";

import { useEffect, useState, useMemo } from "react";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Columns,
  Copy,
  Download,
  ExternalLink,
  Eye,
  FileCheck2,
  FileText,
  Filter,
  Layers,
  Maximize2,
  Minimize2,
  Percent,
  RefreshCw,
  Scale,
  Search,
  Shield,
  SlidersHorizontal,
  X,
  XCircle,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ScrollArea } from "@/components/ui/scroll-area";
import { getPageImageUrl, getTradeLiveCompare } from "@/lib/api";

function DocumentViewerSection({ doc, partyLabel, badgeColor }) {
  const [activePageIndex, setActivePageIndex] = useState(0);
  const [zoomLevel, setZoomLevel] = useState(100);
  const [viewMode, setViewMode] = useState("preview"); // "preview" | "ocr"
  const [fieldSearch, setFieldSearch] = useState("");
  const [imageError, setImageError] = useState(false);

  useEffect(() => {
    setActivePageIndex(0);
    setImageError(false);
  }, [doc?.id]);

  if (!doc) {
    return (
      <div className="flex h-96 flex-col items-center justify-center rounded-xl border border-dashed p-6 text-center text-muted-foreground">
        <FileText className="mb-2 h-10 w-10 text-muted-foreground/40" />
        <p className="text-sm font-medium">No {partyLabel} documentation uploaded yet</p>
        <p className="mt-1 text-xs">
          Upload documents in the main workbench table under the {partyLabel} column.
        </p>
      </div>
    );
  }

  const pages = doc.pages || [];
  const currentPage = pages[activePageIndex] || pages[0];
  const pageNum = currentPage?.page_number || 1;
  const imageUrl = getPageImageUrl(doc.id, pageNum);

  const fields = doc.fields || [];
  const filteredFields = useMemo(() => {
    if (!fieldSearch.trim()) return fields;
    const q = fieldSearch.toLowerCase();
    return fields.filter(
      (f) => f.key.toLowerCase().includes(q) || String(f.value || "").toLowerCase().includes(q)
    );
  }, [fields, fieldSearch]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 h-full">
      {/* Left sub-panel: Live Document Page Viewer */}
      <div className="lg:col-span-7 flex flex-col rounded-xl border bg-card/60 backdrop-blur-xs overflow-hidden shadow-xs">
        {/* Document Viewer Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-muted/40 px-3.5 py-2 text-xs">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-foreground truncate max-w-[200px]" title={doc.filename}>
              {doc.filename}
            </span>
            <Badge variant="outline" className={`text-[10px] ${badgeColor}`}>
              {doc.declared_doc_type?.replaceAll("_", " ")}
            </Badge>
          </div>

          <div className="flex items-center gap-1.5">
            {/* View Mode: Rendered Page vs OCR text */}
            <div className="inline-flex rounded-lg border bg-background p-0.5 text-[11px]">
              <button
                type="button"
                className={`px-2 py-0.5 rounded-md transition-colors ${
                  viewMode === "preview" ? "bg-primary text-primary-foreground font-medium" : "text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setViewMode("preview")}
              >
                Page Image
              </button>
              <button
                type="button"
                className={`px-2 py-0.5 rounded-md transition-colors ${
                  viewMode === "ocr" ? "bg-primary text-primary-foreground font-medium" : "text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setViewMode("ocr")}
              >
                OCR Text
              </button>
            </div>

            {/* Page Navigation */}
            {pages.length > 1 ? (
              <div className="flex items-center gap-1 ml-1 text-muted-foreground">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6"
                  disabled={activePageIndex <= 0}
                  onClick={() => {
                    setActivePageIndex((i) => Math.max(0, i - 1));
                    setImageError(false);
                  }}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </Button>
                <span className="tabular-nums font-mono text-[11px]">
                  {activePageIndex + 1}/{pages.length}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6"
                  disabled={activePageIndex >= pages.length - 1}
                  onClick={() => {
                    setActivePageIndex((i) => Math.min(pages.length - 1, i + 1));
                    setImageError(false);
                  }}
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            ) : null}

            {/* Zoom Controls */}
            {viewMode === "preview" ? (
              <div className="flex items-center gap-0.5 ml-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6"
                  title="Zoom Out"
                  disabled={zoomLevel <= 75}
                  onClick={() => setZoomLevel((z) => Math.max(75, z - 25))}
                >
                  <ZoomOut className="h-3.5 w-3.5" />
                </Button>
                <span className="text-[10px] tabular-nums text-muted-foreground w-8 text-center">
                  {zoomLevel}%
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6"
                  title="Zoom In"
                  disabled={zoomLevel >= 200}
                  onClick={() => setZoomLevel((z) => Math.min(200, z + 25))}
                >
                  <ZoomIn className="h-3.5 w-3.5" />
                </Button>
              </div>
            ) : null}
          </div>
        </div>

        {/* Viewer Canvas */}
        <div className="flex-1 bg-muted/20 overflow-auto p-4 flex items-center justify-center min-h-[380px] max-h-[560px]">
          {viewMode === "preview" ? (
            !imageError ? (
              <div
                className="transition-transform duration-150 origin-top shadow-md rounded border bg-background"
                style={{ transform: `scale(${zoomLevel / 100})`, transformOrigin: "top center" }}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={imageUrl}
                  alt={`Page ${pageNum} of ${doc.filename}`}
                  className="max-h-[500px] w-auto object-contain rounded"
                  onError={() => setImageError(true)}
                />
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center p-6 text-center text-muted-foreground">
                <FileText className="h-10 w-10 text-muted-foreground/30 mb-2" />
                <p className="text-xs font-medium">Page Image Preview Not Cached</p>
                <p className="text-[11px] mt-0.5 max-w-xs">
                  Switch to OCR Text view to inspect extracted page segments.
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="mt-3 text-xs h-7"
                  onClick={() => setViewMode("ocr")}
                >
                  View Extracted OCR Text
                </Button>
              </div>
            )
          ) : (
            <div className="w-full h-full p-2">
              <div className="text-xs font-semibold text-muted-foreground mb-1.5 flex items-center justify-between">
                <span>Page {pageNum} Raw OCR Stream</span>
                <span>{currentPage?.ocr_engine || "OCR Pipeline"} · {((currentPage?.ocr_confidence || 0.95) * 100).toFixed(0)}% conf</span>
              </div>
              <pre className="h-[460px] w-full overflow-auto rounded-lg border bg-background p-3 text-[11px] font-mono text-muted-foreground whitespace-pre-wrap">
                {currentPage?.ocr_text_preview || "No text segment available for this page."}
              </pre>
            </div>
          )}
        </div>
      </div>

      {/* Right sub-panel: Extracted OCR Fields Dossier */}
      <div className="lg:col-span-5 flex flex-col rounded-xl border bg-card/60 backdrop-blur-xs overflow-hidden shadow-xs">
        <div className="border-b bg-muted/40 p-3 space-y-2">
          <div className="flex items-center justify-between">
            <div className="text-xs font-semibold flex items-center gap-1.5">
              <FileCheck2 className="h-4 w-4 text-primary" />
              Extracted OCR Fields ({fields.length})
            </div>
            <Badge variant="secondary" className="text-[10px]">
              {partyLabel}
            </Badge>
          </div>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <Input
              type="text"
              placeholder="Filter fields by name or value…"
              className="h-8 pl-8 text-xs bg-background"
              value={fieldSearch}
              onChange={(e) => setFieldSearch(e.target.value)}
            />
          </div>
        </div>

        <ScrollArea className="flex-1 max-h-[500px]">
          {filteredFields.length === 0 ? (
            <div className="p-6 text-center text-xs text-muted-foreground">
              No matching fields extracted in this document.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="text-[11px]">
                  <TableHead className="w-[45%]">Field</TableHead>
                  <TableHead>Extracted Value</TableHead>
                  <TableHead className="w-[15%] text-right">Conf</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="text-xs">
                {filteredFields.map((f) => (
                  <TableRow key={f.id} className={f.needs_review ? "bg-amber-500/10" : undefined}>
                    <TableCell className="font-medium text-foreground py-2 text-[11px] font-mono truncate max-w-[140px]" title={f.key}>
                      {f.key}
                    </TableCell>
                    <TableCell className="text-muted-foreground py-2 text-[11px] break-all">
                      {f.value || "—"}
                    </TableCell>
                    <TableCell className="text-right py-2 text-[10px] tabular-nums text-muted-foreground">
                      {((f.confidence || 0.98) * 100).toFixed(0)}%
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </ScrollArea>
      </div>
    </div>
  );
}

export function LiveCompareModal({ tradeId, isOpen, onClose, onAcknowledgeFinding }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState("analysis"); // "seller" | "buyer" | "analysis"
  const [splitMode, setSplitMode] = useState(false);
  const [selectedSellerDocIndex, setSelectedSellerDocIndex] = useState(0);
  const [selectedBuyerDocIndex, setSelectedBuyerDocIndex] = useState(0);
  const [statusFilter, setStatusFilter] = useState("all"); // "all" | "match" | "tolerance" | "mismatch"
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [isMaximized, setIsMaximized] = useState(false);

  useEffect(() => {
    if (!isOpen || !tradeId) return;
    let cancelled = false;

    async function fetchCompareData() {
      setLoading(true);
      setError(null);
      try {
        const res = await getTradeLiveCompare(tradeId);
        if (!cancelled) {
          setData(res);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load live comparison");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void fetchCompareData();
    return () => {
      cancelled = true;
    };
  }, [isOpen, tradeId]);

  // Handle escape key
  useEffect(() => {
    function onKeyDown(e) {
      if (e.key === "Escape" && isOpen) {
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  const objects = data?.objects || [];
  const summary = data?.summary || {
    total_objects: 0,
    matched_count: 0,
    tolerance_count: 0,
    mismatch_count: 0,
    single_side_count: 0,
    health_score: 100,
    all_clear: true,
  };

  const categories = useMemo(() => {
    const set = new Set(objects.map((o) => o.category));
    return ["all", ...Array.from(set)];
  }, [objects]);

  const filteredObjects = useMemo(() => {
    return objects.filter((o) => {
      if (statusFilter !== "all") {
        if (statusFilter === "match" && o.status !== "match") return false;
        if (statusFilter === "tolerance" && o.status !== "tolerance") return false;
        if (statusFilter === "mismatch" && o.status !== "mismatch") return false;
      }
      if (categoryFilter !== "all" && o.category !== categoryFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchLabel = o.label.toLowerCase().includes(q);
        const matchKey = o.field_key.toLowerCase().includes(q);
        const matchSeller = String(o.seller_value || "").toLowerCase().includes(q);
        const matchBuyer = String(o.buyer_value || "").toLowerCase().includes(q);
        if (!matchLabel && !matchKey && !matchSeller && !matchBuyer) return false;
      }
      return true;
    });
  }, [objects, statusFilter, categoryFilter, searchQuery]);

  if (!isOpen) return null;

  const sellerDocs = data?.seller_docs || [];
  const buyerDocs = data?.buyer_docs || [];
  const activeSellerDoc = sellerDocs[selectedSellerDocIndex] || sellerDocs[0];
  const activeBuyerDoc = buyerDocs[selectedBuyerDocIndex] || buyerDocs[0];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-4 bg-background/80 backdrop-blur-md animate-in-fade">
      <div
        className={`flex flex-col bg-card border shadow-2xl rounded-2xl overflow-hidden transition-all duration-200 ${
          isMaximized ? "w-full h-full rounded-none" : "w-full max-w-7xl max-h-[94vh] h-[92vh]"
        }`}
      >
        {/* Header Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b bg-muted/30 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary/10 text-primary border border-primary/20">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-semibold tracking-tight text-foreground">
                  Compare Live · Bilateral Examination
                </h3>
                <Badge variant="outline" className="text-xs capitalize font-normal">
                  {data?.domain || "Trade"}
                </Badge>
              </div>
              <p className="text-xs text-muted-foreground mt-0.5">
                {data?.trade_name} · Multi-Party Commercial Matching Engine
              </p>
            </div>
          </div>

          {/* Participant Badges & Bilateral Health Gauge */}
          <div className="flex items-center gap-2.5">
            <div className="hidden sm:flex items-center gap-2 text-xs border rounded-lg px-2.5 py-1 bg-background">
              <div className="flex items-center gap-1.5 text-muted-foreground">
                <span className="font-semibold text-foreground">Buyer Bank:</span>
                <span className="truncate max-w-[120px]">{data?.issuing_bank_name || "Issuing"}</span>
                {data?.issuing_bank_bic ? (
                  <span className="font-mono text-[10px] text-muted-foreground">({data.issuing_bank_bic})</span>
                ) : null}
              </div>
              <span className="text-muted-foreground/40">|</span>
              <div className="flex items-center gap-1.5 text-muted-foreground">
                <span className="font-semibold text-foreground">Seller Bank:</span>
                <span className="truncate max-w-[120px]">{data?.advising_bank_name || "Advising"}</span>
                {data?.target_advising_bank_bic ? (
                  <span className="font-mono text-[10px] text-muted-foreground">({data.target_advising_bank_bic})</span>
                ) : null}
              </div>
            </div>

            {/* Overall Score */}
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-semibold ${
                summary.health_score >= 90
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : summary.health_score >= 75
                    ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                    : "border-destructive/30 bg-destructive/10 text-destructive"
              }`}
            >
              <Percent className="h-3.5 w-3.5" />
              <span>{summary.health_score}% Match Score</span>
            </div>

            {/* Split Screen Toggle */}
            <Button
              type="button"
              variant="outline"
              size="sm"
              className={`h-8 px-2.5 text-xs hidden md:flex items-center gap-1.5 ${splitMode ? "bg-primary/10 border-primary text-primary" : ""}`}
              onClick={() => setSplitMode(!splitMode)}
            >
              <Columns className="h-3.5 w-3.5" />
              <span>{splitMode ? "Tabs View" : "Side-by-Side"}</span>
            </Button>

            {/* Maximize / Close */}
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8 text-muted-foreground"
              onClick={() => setIsMaximized(!isMaximized)}
            >
              {isMaximized ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8 text-muted-foreground hover:text-foreground"
              onClick={onClose}
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {/* Tab Navigation Header (Only in Tabbed Mode) */}
        {!splitMode ? (
          <div className="flex items-center justify-between border-b px-5 bg-background text-xs overflow-x-auto gap-4">
            <div className="flex items-center gap-1 -mb-px shrink-0">
              {/* Tab 1: Seller Documentation */}
              <button
                type="button"
                className={`flex items-center gap-2 px-4 py-3 border-b-2 font-medium transition-colors ${
                  activeTab === "seller"
                    ? "border-primary text-primary font-semibold"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setActiveTab("seller")}
              >
                <FileText className="h-4 w-4" />
                <span>Seller Documentation</span>
                <Badge variant={activeTab === "seller" ? "default" : "secondary"} className="text-[10px] py-0 px-1.5">
                  {sellerDocs.length}
                </Badge>
              </button>

              {/* Tab 2: Buyer Documentation */}
              <button
                type="button"
                className={`flex items-center gap-2 px-4 py-3 border-b-2 font-medium transition-colors ${
                  activeTab === "buyer"
                    ? "border-primary text-primary font-semibold"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setActiveTab("buyer")}
              >
                <FileCheck2 className="h-4 w-4" />
                <span>Buyer Documentation</span>
                <Badge variant={activeTab === "buyer" ? "default" : "secondary"} className="text-[10px] py-0 px-1.5">
                  {buyerDocs.length}
                </Badge>
              </button>

              {/* Tab 3: Bilateral Analysis */}
              <button
                type="button"
                className={`flex items-center gap-2 px-4 py-3 border-b-2 font-medium transition-colors ${
                  activeTab === "analysis"
                    ? "border-primary text-primary font-semibold"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setActiveTab("analysis")}
              >
                <Scale className="h-4 w-4" />
                <span>Bilateral Analysis</span>
                <div className="flex items-center gap-1 ml-0.5">
                  <Badge variant="success" className="text-[10px] py-0 px-1">
                    {summary.matched_count} Match
                  </Badge>
                  {summary.mismatch_count > 0 ? (
                    <Badge variant="destructive" className="text-[10px] py-0 px-1">
                      {summary.mismatch_count} Diff
                    </Badge>
                  ) : null}
                </div>
              </button>
            </div>

            {/* Document Selector Pills if viewing doc tabs */}
            {activeTab === "seller" && sellerDocs.length > 1 ? (
              <div className="flex items-center gap-1.5 py-2">
                <span className="text-[11px] text-muted-foreground">Select Doc:</span>
                {sellerDocs.map((d, idx) => (
                  <button
                    key={d.id}
                    type="button"
                    className={`px-2 py-1 rounded text-[11px] transition-colors truncate max-w-[120px] ${
                      selectedSellerDocIndex === idx
                        ? "bg-primary text-primary-foreground font-medium"
                        : "bg-muted text-muted-foreground hover:bg-muted/80"
                    }`}
                    onClick={() => setSelectedSellerDocIndex(idx)}
                  >
                    {d.declared_doc_type || d.filename}
                  </button>
                ))}
              </div>
            ) : null}

            {activeTab === "buyer" && buyerDocs.length > 1 ? (
              <div className="flex items-center gap-1.5 py-2">
                <span className="text-[11px] text-muted-foreground">Select Doc:</span>
                {buyerDocs.map((d, idx) => (
                  <button
                    key={d.id}
                    type="button"
                    className={`px-2 py-1 rounded text-[11px] transition-colors truncate max-w-[120px] ${
                      selectedBuyerDocIndex === idx
                        ? "bg-primary text-primary-foreground font-medium"
                        : "bg-muted text-muted-foreground hover:bg-muted/80"
                    }`}
                    onClick={() => setSelectedBuyerDocIndex(idx)}
                  >
                    {d.declared_doc_type || d.filename}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* Content Area */}
        <div className="flex-1 overflow-auto p-4 sm:p-5 bg-background/50">
          {loading ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 text-muted-foreground">
              <RefreshCw className="h-8 w-8 animate-spin text-primary" />
              <p className="text-sm font-medium">Loading bilateral documentation & performing live analysis…</p>
            </div>
          ) : error ? (
            <div className="p-6">
              <div className="rounded-xl border border-destructive/30 bg-destructive/10 p-4 text-destructive text-sm">
                <div className="font-semibold flex items-center gap-2">
                  <AlertCircle className="h-4 w-4" />
                  Failed to load live comparison
                </div>
                <p className="mt-1 text-xs opacity-90">{error}</p>
              </div>
            </div>
          ) : splitMode ? (
            /* SIDE-BY-SIDE SPLIT VIEW MODE */
            <div className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs font-semibold px-1">
                    <span className="text-foreground flex items-center gap-1.5">
                      <FileText className="h-4 w-4 text-primary" />
                      Seller Presentation
                    </span>
                    <Badge variant="outline" className="text-[10px]">
                      {activeSellerDoc?.filename || "No doc"}
                    </Badge>
                  </div>
                  <DocumentViewerSection
                    doc={activeSellerDoc}
                    partyLabel="Seller"
                    badgeColor="border-primary/40 text-primary"
                  />
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs font-semibold px-1">
                    <span className="text-foreground flex items-center gap-1.5">
                      <FileCheck2 className="h-4 w-4 text-emerald-600" />
                      Buyer Baseline / LC Copy
                    </span>
                    <Badge variant="outline" className="text-[10px]">
                      {activeBuyerDoc?.filename || "No doc"}
                    </Badge>
                  </div>
                  <DocumentViewerSection
                    doc={activeBuyerDoc}
                    partyLabel="Buyer"
                    badgeColor="border-emerald-500/40 text-emerald-600"
                  />
                </div>
              </div>

              {/* Bottom Quick-Compare Matrix */}
              <div className="rounded-xl border bg-card p-4">
                <div className="flex items-center justify-between mb-3">
                  <h4 className="text-sm font-semibold flex items-center gap-2">
                    <Scale className="h-4 w-4 text-primary" />
                    Live Object Comparison Matrix
                  </h4>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="text-xs h-7"
                    onClick={() => {
                      setSplitMode(false);
                      setActiveTab("analysis");
                    }}
                  >
                    Open Full Analysis View
                  </Button>
                </div>
                <div className="max-h-64 overflow-auto rounded-lg border">
                  <Table className="text-xs">
                    <TableHeader className="bg-muted/40">
                      <TableRow>
                        <TableHead>Field Object</TableHead>
                        <TableHead>Seller Presentation</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead>Buyer Baseline</TableHead>
                        <TableHead>Delta / Variance</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {objects.slice(0, 10).map((obj) => (
                        <TableRow key={obj.field_key}>
                          <TableCell className="font-medium text-foreground">{obj.label}</TableCell>
                          <TableCell className="font-mono text-muted-foreground">{obj.seller_value || "—"}</TableCell>
                          <TableCell>
                            <Badge
                              variant={
                                obj.status === "match"
                                  ? "success"
                                  : obj.status === "tolerance"
                                    ? "warning"
                                    : obj.status === "mismatch"
                                      ? "destructive"
                                      : "outline"
                              }
                              className="text-[10px] capitalize py-0 px-1.5"
                            >
                              {obj.status === "match" ? "Exact Match" : obj.status}
                            </Badge>
                          </TableCell>
                          <TableCell className="font-mono text-muted-foreground">{obj.buyer_value || "—"}</TableCell>
                          <TableCell className="text-xs text-muted-foreground">{obj.delta_display}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </div>
            </div>
          ) : activeTab === "seller" ? (
            /* TAB 1: SELLER DOCUMENTATION */
            <DocumentViewerSection
              doc={activeSellerDoc}
              partyLabel="Seller"
              badgeColor="border-primary/40 text-primary"
            />
          ) : activeTab === "buyer" ? (
            /* TAB 2: BUYER DOCUMENTATION */
            <DocumentViewerSection
              doc={activeBuyerDoc}
              partyLabel="Buyer"
              badgeColor="border-emerald-500/40 text-emerald-600"
            />
          ) : (
            /* TAB 3: LIVE BILATERAL ANALYSIS */
            <div className="space-y-4">
              {/* Metric Stat Cards */}
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3">
                <div className="rounded-xl border bg-card p-3 shadow-xs">
                  <div className="text-[11px] font-medium text-muted-foreground">Total Examined Objects</div>
                  <div className="mt-1 text-2xl font-bold tracking-tight text-foreground">{summary.total_objects}</div>
                  <div className="text-[10px] text-muted-foreground mt-0.5">Commercial & technical fields</div>
                </div>

                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 shadow-xs">
                  <div className="text-[11px] font-medium text-emerald-800 dark:text-emerald-300 flex items-center justify-between">
                    <span>Exact Matches</span>
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  </div>
                  <div className="mt-1 text-2xl font-bold tracking-tight text-emerald-600 dark:text-emerald-400">
                    {summary.matched_count}
                  </div>
                  <div className="text-[10px] text-emerald-700/80 dark:text-emerald-300/80 mt-0.5">100% verified identical</div>
                </div>

                <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 shadow-xs">
                  <div className="text-[11px] font-medium text-amber-800 dark:text-amber-300 flex items-center justify-between">
                    <span>Within Tolerance</span>
                    <AlertCircle className="h-3.5 w-3.5 text-amber-600" />
                  </div>
                  <div className="mt-1 text-2xl font-bold tracking-tight text-amber-600 dark:text-amber-400">
                    {summary.tolerance_count}
                  </div>
                  <div className="text-[10px] text-amber-700/80 dark:text-amber-300/80 mt-0.5">Permissible UCP/UCR band</div>
                </div>

                <div className="rounded-xl border border-destructive/30 bg-destructive/5 p-3 shadow-xs">
                  <div className="text-[11px] font-medium text-destructive flex items-center justify-between">
                    <span>Hard Mismatches</span>
                    <XCircle className="h-3.5 w-3.5 text-destructive" />
                  </div>
                  <div className="mt-1 text-2xl font-bold tracking-tight text-destructive">
                    {summary.mismatch_count}
                  </div>
                  <div className="text-[10px] text-destructive/80 mt-0.5">Blocks auto-settlement</div>
                </div>

                <div className="rounded-xl border bg-card p-3 shadow-xs col-span-2 sm:col-span-4 lg:col-span-1">
                  <div className="text-[11px] font-medium text-muted-foreground flex items-center justify-between">
                    <span>Bilateral Health</span>
                    <Shield className="h-3.5 w-3.5 text-primary" />
                  </div>
                  <div className="mt-1 text-2xl font-bold tracking-tight text-foreground">
                    {summary.health_score}%
                  </div>
                  <div className="text-[10px] text-muted-foreground mt-0.5">
                    {summary.all_clear ? "Clean Presentation" : "Action Required"}
                  </div>
                </div>
              </div>

              {/* Filters & Search Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card/70 p-3 shadow-xs">
                {/* Status Chips */}
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="text-[11px] font-semibold text-muted-foreground mr-1">Status:</span>
                  <button
                    type="button"
                    className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                      statusFilter === "all"
                        ? "bg-foreground text-background font-medium"
                        : "bg-muted text-muted-foreground hover:text-foreground"
                    }`}
                    onClick={() => setStatusFilter("all")}
                  >
                    All ({objects.length})
                  </button>
                  <button
                    type="button"
                    className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                      statusFilter === "match"
                        ? "bg-emerald-600 text-white font-medium"
                        : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/20"
                    }`}
                    onClick={() => setStatusFilter("match")}
                  >
                    Matches ({summary.matched_count})
                  </button>
                  <button
                    type="button"
                    className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                      statusFilter === "tolerance"
                        ? "bg-amber-600 text-white font-medium"
                        : "bg-amber-500/10 text-amber-700 dark:text-amber-300 hover:bg-amber-500/20"
                    }`}
                    onClick={() => setStatusFilter("tolerance")}
                  >
                    Tolerances ({summary.tolerance_count})
                  </button>
                  <button
                    type="button"
                    className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                      statusFilter === "mismatch"
                        ? "bg-destructive text-destructive-foreground font-medium"
                        : "bg-destructive/10 text-destructive hover:bg-destructive/20"
                    }`}
                    onClick={() => setStatusFilter("mismatch")}
                  >
                    Mismatches ({summary.mismatch_count})
                  </button>
                </div>

                {/* Search & Category selector */}
                <div className="flex items-center gap-2 w-full sm:w-auto">
                  {categories.length > 2 ? (
                    <select
                      className="h-8 rounded-lg border bg-background px-2.5 text-xs text-foreground focus:outline-hidden"
                      value={categoryFilter}
                      onChange={(e) => setCategoryFilter(e.target.value)}
                    >
                      <option value="all">All Categories</option>
                      {categories
                        .filter((c) => c !== "all")
                        .map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                    </select>
                  ) : null}

                  <div className="relative flex-1 sm:w-56">
                    <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                    <Input
                      type="text"
                      placeholder="Search fields or values…"
                      className="h-8 pl-8 text-xs bg-background"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                    />
                  </div>
                </div>
              </div>

              {/* Comprehensive Object Comparison Matrix */}
              <div className="rounded-xl border bg-card overflow-hidden shadow-xs">
                <ScrollArea className="max-h-[520px]">
                  <Table>
                    <TableHeader className="bg-muted/40 sticky top-0 z-10">
                      <TableRow className="text-xs">
                        <TableHead className="w-[22%]">Commercial Object</TableHead>
                        <TableHead className="w-[24%]">Seller Presentation</TableHead>
                        <TableHead className="w-[14%] text-center">Status</TableHead>
                        <TableHead className="w-[24%]">Buyer Baseline / LC</TableHead>
                        <TableHead className="w-[16%]">Variance & Notes</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody className="text-xs">
                      {filteredObjects.length === 0 ? (
                        <TableRow>
                          <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                            No commercial objects match your current filter.
                          </TableCell>
                        </TableRow>
                      ) : (
                        filteredObjects.map((obj) => {
                          const isMatch = obj.status === "match";
                          const isTol = obj.status === "tolerance";
                          const isMis = obj.status === "mismatch";

                          return (
                            <TableRow
                              key={obj.field_key}
                              className={
                                isMis
                                  ? "bg-destructive/5 hover:bg-destructive/10"
                                  : isTol
                                    ? "bg-amber-500/5 hover:bg-amber-500/10"
                                    : undefined
                              }
                            >
                              {/* Field Object & Category */}
                              <TableCell className="align-top py-3">
                                <div className="font-semibold text-foreground text-xs">{obj.label}</div>
                                <div className="flex items-center gap-1.5 mt-1">
                                  <Badge variant="outline" className="text-[10px] py-0 px-1 text-muted-foreground font-normal">
                                    {obj.category}
                                  </Badge>
                                </div>
                              </TableCell>

                              {/* Seller Presentation */}
                              <TableCell className="align-top py-3">
                                <div className="font-mono text-xs font-medium text-foreground bg-muted/30 px-2 py-1.5 rounded-md border border-border/50">
                                  {obj.seller_value ?? (
                                    <span className="text-muted-foreground font-sans italic text-[11px]">
                                      (Not in seller docs)
                                    </span>
                                  )}
                                </div>
                                {obj.seller_doc ? (
                                  <div className="text-[10px] text-muted-foreground mt-1 truncate max-w-[200px]" title={obj.seller_doc}>
                                    Doc: {obj.seller_doc}
                                  </div>
                                ) : null}
                              </TableCell>

                              {/* Status Indicator */}
                              <TableCell className="align-top py-3 text-center">
                                {isMatch ? (
                                  <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                                    <CheckCircle2 className="h-3 w-3" />
                                    Match
                                  </span>
                                ) : isTol ? (
                                  <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                                    <AlertCircle className="h-3 w-3" />
                                    Tolerance
                                  </span>
                                ) : isMis ? (
                                  <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold bg-destructive/15 text-destructive border border-destructive/30">
                                    <XCircle className="h-3 w-3" />
                                    Mismatch
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium bg-muted text-muted-foreground border">
                                    Single Side
                                  </span>
                                )}
                              </TableCell>

                              {/* Buyer Baseline / LC */}
                              <TableCell className="align-top py-3">
                                <div className="font-mono text-xs font-medium text-foreground bg-muted/30 px-2 py-1.5 rounded-md border border-border/50">
                                  {obj.buyer_value ?? (
                                    <span className="text-muted-foreground font-sans italic text-[11px]">
                                      (Not in buyer baseline)
                                    </span>
                                  )}
                                </div>
                                {obj.buyer_doc ? (
                                  <div className="text-[10px] text-muted-foreground mt-1 truncate max-w-[200px]" title={obj.buyer_doc}>
                                    Doc: {obj.buyer_doc}
                                  </div>
                                ) : null}
                              </TableCell>

                              {/* Variance & Notes & Quick Ack */}
                              <TableCell className="align-top py-3">
                                <div className="text-xs text-muted-foreground font-medium">
                                  {obj.delta_display}
                                </div>
                                {obj.notes ? (
                                  <div className="text-[10px] text-muted-foreground/80 mt-1 leading-snug">
                                    {obj.notes}
                                  </div>
                                ) : null}

                                {/* If linked to an open discrepancy finding */}
                                {obj.finding_id && !isMatch ? (
                                  <div className="mt-2 pt-1.5 border-t flex flex-wrap items-center gap-1.5 text-[10px]">
                                    <span className="text-muted-foreground font-medium">Sign-offs:</span>
                                    <Badge
                                      variant={obj.rejected_by_buyer ? "destructive" : obj.acknowledged_by_buyer ? "success" : "muted"}
                                      className="text-[9px] py-0 px-1 font-medium"
                                    >
                                      Buyer {obj.rejected_by_buyer ? "✕ Rejected" : obj.acknowledged_by_buyer ? "✓ Ack" : "Pending"}
                                    </Badge>
                                    <Badge
                                      variant={obj.rejected_by_seller ? "destructive" : obj.acknowledged_by_seller ? "success" : "muted"}
                                      className="text-[9px] py-0 px-1 font-medium"
                                    >
                                      Seller {obj.rejected_by_seller ? "✕ Rejected" : obj.acknowledged_by_seller ? "✓ Ack" : "Pending"}
                                    </Badge>
                                  </div>
                                ) : null}
                              </TableCell>
                            </TableRow>
                          );
                        })
                      )}
                    </TableBody>
                  </Table>
                </ScrollArea>
              </div>
            </div>
          )}
        </div>

        {/* Footer Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t bg-muted/30 px-5 py-3 text-xs">
          <div className="flex items-center gap-2 text-muted-foreground">
            <Shield className="h-4 w-4 text-emerald-600" />
            <span>
              Real-time cross-institutional document comparison powered by TradeDoc Bilateral Engine.
            </span>
          </div>
          <Button type="button" size="sm" onClick={onClose}>
            Close Live Compare
          </Button>
        </div>
      </div>
    </div>
  );
}
