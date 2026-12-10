"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

/** router.push that reports which target is loading, for buttons that navigate. */
export function useNav() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [target, setTarget] = useState<string | null>(null);
  const go = (href: string) => {
    setTarget(href);
    startTransition(() => router.push(href));
  };
  return { go, isGoing: (href: string) => pending && target === href };
}
