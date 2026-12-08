"use client";

import { useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { AuthGuard } from "@/components/auth-guard";
import { PageHeading } from "@/components/info-tip";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

function UploadRedirectInner({ user }) {
  const router = useRouter();

  useEffect(() => {
    const t = setTimeout(() => router.replace("/trades"), 2500);
    return () => clearTimeout(t);
  }, [router]);

  return (
    <AppShell active="/trades" user={user}>
      <PageHeading
        eyebrow="Workbench"
        title="Upload moved into Trades"
        description="Seller/buyer documents and clubbed PDFs are uploaded on each trade."
      />
      <Card className="max-w-lg animate-in-up">
        <CardHeader>
          <CardTitle className="text-base">Use the trade workbench</CardTitle>
          <CardDescription>
            Open a trade to upload individual docs or a clubbed PDF. AI marks the seller/buyer
            checklist green after OCR.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Alert>
            Redirecting to Trades… Legacy case-only upload still works from{" "}
            <Link href="/" className="font-medium text-primary hover:underline">
              Cases
            </Link>{" "}
            if needed.
          </Alert>
          <Button asChild>
            <Link href="/trades">Go to Trades</Link>
          </Button>
        </CardContent>
      </Card>
    </AppShell>
  );
}

export default function UploadPage() {
  return <AuthGuard>{(user) => <UploadRedirectInner user={user} />}</AuthGuard>;
}
