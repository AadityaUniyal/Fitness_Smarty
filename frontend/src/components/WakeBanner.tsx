import { Loader2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { serverWake } from '@/lib/api';

/** Shown while a request has waited a few seconds: Smarty's free server sleeps when nobody is using it. */
export function WakeBanner() {
  const [waking, setWaking] = useState(serverWake.waking);
  useEffect(() => serverWake.subscribe(setWaking), []);
  if (!waking) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-0 bottom-4 z-50 mx-auto flex w-fit max-w-[92vw] items-center gap-3 rounded-2xl border border-line bg-raised px-4 py-3 text-sm shadow-lift"
    >
      <Loader2 className="size-4 shrink-0 animate-spin text-lime" aria-hidden />
      <span>
        <strong>Waking up the server.</strong> Smarty runs on a free server that sleeps when nobody&apos;s using it,
        so the first request can take up to a minute.
      </span>
    </div>
  );
}
