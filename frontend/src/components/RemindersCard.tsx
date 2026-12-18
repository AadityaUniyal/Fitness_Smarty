import { useEffect, useState } from 'react';
import { Button, Card, InlineError } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { currentSubscription, disablePush, enablePush, needsHomeScreen, pushSupported } from '@/lib/push';
import type { PushConfig, ReminderPrefs } from '@/lib/types';

const KINDS: { key: keyof ReminderPrefs; label: string; when: string }[] = [
  { key: 'weigh_in', label: 'Morning weigh-in', when: 'about 8:00, if you usually weigh in and haven’t yet' },
  { key: 'meals', label: 'Log your food', when: 'about 13:00 or 19:30, if you usually log and nothing is logged yet' },
  { key: 'workout', label: 'Today’s workout', when: 'about 19:30 on training days, if you haven’t trained yet' },
];

/** Reminders on Me. Hidden when the server has no push keys or this is a demo account. */
export function RemindersCard({ isDemo }: { isDemo: boolean }) {
  const [config, setConfig] = useState<PushConfig | null>(null);
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    if (isDemo) return;
    let live = true;
    api.pushConfig().then(
      async (c) => {
        if (!live) return;
        setConfig(c);
        setOn(Boolean(await currentSubscription()));
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [isDemo]);

  if (isDemo || !config?.public_key) return null;
  const key = config.public_key;

  async function toggle() {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      if (on) {
        await disablePush();
        setOn(false);
      } else {
        await enablePush(key);
        setOn(true);
      }
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  async function setPref(k: keyof ReminderPrefs, value: boolean) {
    if (!config) return;
    const prefs = { ...config.prefs, [k]: value };
    setConfig({ ...config, prefs });
    try {
      setConfig({ ...config, prefs: await api.pushPrefs(prefs) });
    } catch (e) {
      setError(messageOf(e));
    }
  }

  async function test() {
    setError(null);
    try {
      await api.pushTest();
      setNote('Sent. It should appear in a few seconds.');
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <Card title="Reminders">
      {!pushSupported() ? (
        <p className="text-sm text-muted">This browser can’t show notifications.</p>
      ) : needsHomeScreen() && !on ? (
        <p className="text-sm">
          On iPhone, add Smarty to your home screen first (Share, then Add to Home Screen), open it from there, and turn
          reminders on.
        </p>
      ) : (
        <>
          <p className="text-sm text-muted">
            At most two a day, only for habits you already have, and only when it’s still undone.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant={on ? 'secondary' : 'primary'} loading={busy} onClick={toggle}>
              {on ? 'Turn off on this device' : 'Turn on reminders'}
            </Button>
            {on && (
              <Button size="sm" variant="ghost" onClick={test}>
                Send a test
              </Button>
            )}
          </div>
          {on && (
            <ul className="mt-4 space-y-3">
              {KINDS.map((k) => (
                <li key={k.key}>
                  <label className="flex items-start gap-3 text-[15px]">
                    <input
                      type="checkbox"
                      className="mt-1 size-5 accent-ink"
                      checked={config.prefs[k.key]}
                      onChange={(e) => void setPref(k.key, e.target.checked)}
                    />
                    <span>
                      <strong>{k.label}</strong> <span className="text-sm text-muted">{k.when}</span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      {note && <p className="mt-3 text-sm font-semibold">{note}</p>}
      <InlineError message={error} />
    </Card>
  );
}
