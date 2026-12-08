"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { clearSession, isAuthenticated } from "@/lib/auth";
import { fetchMe } from "@/lib/api";

export function AuthGuard({ children }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState(null);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      if (!isAuthenticated()) {
        clearSession();
        router.replace("/login");
        return;
      }
      try {
        const me = await fetchMe();
        if (cancelled) return;
        if (!me?.id) {
          clearSession();
          router.replace("/login");
          return;
        }
        if (me.must_choose_password && pathname !== "/choose-password") {
          router.replace("/choose-password");
          return;
        }
        setUser(me);
        setReady(true);
      } catch {
        if (cancelled) return;
        clearSession();
        router.replace("/login");
      }
    }

    run();
    return () => {
      cancelled = true;
    };
  }, [router, pathname]);

  if (!ready || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted-foreground">
        Checking session…
      </div>
    );
  }

  return typeof children === "function" ? children(user) : children;
}
