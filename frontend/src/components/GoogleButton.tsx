import { useEffect, useRef, useState } from 'react';

/** The parts of Google Identity Services (accounts.google.com/gsi/client) this button uses. */
interface Gsi {
  accounts: {
    id: {
      initialize: (config: {
        client_id: string;
        callback: (response: { credential: string }) => void;
        ux_mode?: 'popup';
        context?: 'signin' | 'signup';
      }) => void;
      renderButton: (parent: HTMLElement, options: Record<string, string | number>) => void;
    };
  };
}

declare global {
  interface Window {
    google?: Gsi;
  }
}

const SCRIPT_SRC = 'https://accounts.google.com/gsi/client';
let loading: Promise<Gsi> | null = null;

function loadGsi(): Promise<Gsi> {
  if (window.google?.accounts?.id) return Promise.resolve(window.google);
  loading ??= new Promise<Gsi>((resolve, reject) => {
    const script = document.createElement('script');
    script.src = SCRIPT_SRC;
    script.async = true;
    script.onload = () => (window.google ? resolve(window.google) : reject(new Error('Google sign-in did not load')));
    script.onerror = () => {
      loading = null; // let a later visit try again
      reject(new Error('Google sign-in could not load'));
    };
    document.head.appendChild(script);
  });
  return loading;
}

/**
 * Google's own "Sign in with Google" button. Google hands back a signed ID token, which the server checks;
 * the browser never sees a Google password. Renders nothing when the script can't load (blocked, offline).
 */
export function GoogleButton({
  clientId,
  context,
  onCredential,
}: {
  clientId: string;
  context: 'signin' | 'signup';
  onCredential: (credential: string) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const callback = useRef(onCredential);
  callback.current = onCredential;
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    loadGsi().then(
      (gsi) => {
        if (!live || !box.current) return;
        gsi.accounts.id.initialize({
          client_id: clientId,
          callback: (r) => callback.current(r.credential),
          ux_mode: 'popup',
          context,
        });
        gsi.accounts.id.renderButton(box.current, {
          type: 'standard',
          theme: 'filled_black',
          size: 'large',
          shape: 'pill',
          text: context === 'signup' ? 'signup_with' : 'signin_with',
          width: Math.min(box.current.clientWidth || 320, 400),
        });
      },
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [clientId, context]);

  if (failed) return null;
  return (
    <div>
      <div ref={box} className="flex min-h-11 w-full justify-center" />
      <p className="my-4 flex items-center gap-3 text-xs font-bold tracking-[0.2em] text-muted uppercase">
        <span className="h-px flex-1 bg-line" aria-hidden />
        or with email
        <span className="h-px flex-1 bg-line" aria-hidden />
      </p>
    </div>
  );
}
