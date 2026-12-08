"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { EmployeesList } from "@/components/employees-list";
import { PageHeading } from "@/components/info-tip";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getOrgDashboard } from "@/lib/api";

function DashboardInner({ user }) {
  const role = user?.memberships?.[0]?.role;
  const canView = ["owner", "admin"].includes(role);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!canView) return;
    void (async () => {
      try {
        setData(await getOrgDashboard());
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load dashboard");
      }
    })();
  }, [canView]);

  return (
    <AppShell active="/dashboard" user={user}>
      <PageHeading
        eyebrow="Admin"
        title="Dashboard"
        description="Organization KPIs, employees, packs, and discrepancy findings."
      />

      {!canView ? (
        <Alert>Only owners and admins can view the organization dashboard.</Alert>
      ) : error ? (
        <Alert variant="destructive">{error}</Alert>
      ) : !data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="animate-in-fade">
              <CardHeader className="pb-2">
                <CardDescription>Trades</CardDescription>
                <CardTitle className="text-3xl tabular-nums">{data.trades_total}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="animate-in-fade">
              <CardHeader className="pb-2">
                <CardDescription>Documents</CardDescription>
                <CardTitle className="text-3xl tabular-nums">{data.packs_total}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="animate-in-fade">
              <CardHeader className="pb-2">
                <CardDescription>Needs review</CardDescription>
                <CardTitle className="text-3xl tabular-nums">{data.needs_review_packs}</CardTitle>
              </CardHeader>
            </Card>
            <Card className="animate-in-fade">
              <CardHeader className="pb-2">
                <CardDescription>Attested on-chain</CardDescription>
                <CardTitle className="text-3xl tabular-nums">{data.attested_packs}</CardTitle>
              </CardHeader>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="animate-in-up">
              <CardHeader>
                <CardTitle className="text-base">Packs by status</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {Object.entries(data.packs_by_status || {}).length === 0 ? (
                  <p className="text-sm text-muted-foreground">No packs yet.</p>
                ) : (
                  Object.entries(data.packs_by_status).map(([k, v]) => (
                    <Badge key={k} variant="secondary" className="capitalize">
                      {k.replaceAll("_", " ")} · {v}
                    </Badge>
                  ))
                )}
              </CardContent>
            </Card>

            <Card className="animate-in-up">
              <CardHeader>
                <CardTitle className="text-base">Open discrepancy findings</CardTitle>
                <CardDescription>Across all trades in this organization</CardDescription>
              </CardHeader>
              <CardContent>
                <p className="text-3xl font-semibold tabular-nums">{data.open_discrepancy_findings}</p>
                <Button variant="outline" size="sm" className="mt-4" asChild>
                  <Link href="/trades">Open trades</Link>
                </Button>
              </CardContent>
            </Card>
          </div>

          <Card className="animate-in-up">
            <CardHeader>
              <CardTitle className="text-base">Employees</CardTitle>
              <CardDescription>
                Everyone in this organization. Invite new teammates from Settings.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <EmployeesList />
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}

export default function DashboardPage() {
  return <AuthGuard>{(user) => <DashboardInner user={user} />}</AuthGuard>;
}
