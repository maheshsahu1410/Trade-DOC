"use client";

import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";

export function ProgressBar({ current = 0, total = 0, message, compact = false, className }) {
  const pct = total > 0 ? Math.min(100, Math.round((current / total) * 100)) : null;
  const value = pct != null ? Math.max(pct, 4) : 18;

  return (
    <div className={cn(compact ? "space-y-1.5" : "space-y-2", className)}>
      <div className="flex items-center justify-between gap-2">
        <p className={cn("text-muted-foreground", compact ? "text-[11px]" : "text-xs")}>
          {message || "Working…"}
        </p>
        {pct != null ? (
          <p className={cn("tabular-nums text-muted-foreground", compact ? "text-[11px]" : "text-xs")}>
            {current}/{total} · {pct}%
          </p>
        ) : null}
      </div>
      <Progress value={value} className={compact ? "h-1.5" : "h-2"} />
    </div>
  );
}
