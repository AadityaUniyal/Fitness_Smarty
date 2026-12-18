import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ProfileForm } from '@/components/ProfileForm';
import { ReauthNotice } from '@/components/ReauthNotice';
import { RemindersCard } from '@/components/RemindersCard';
import { SessionsCard } from '@/components/SessionsCard';
import { useSignOut } from '@/components/SignOut';
import { Button, ButtonLink, Card, ErrorState, InlineError, Input, PageHeader, Spinner } from '@/components/ui';
import { canOpenSakhi } from '@/her/eligibility';
import { discardActivity } from '@/lib/activityOutbox';
import { api, messageOf, needsRecentSignIn } from '@/lib/api';
import { useAuth, useUser } from '@/lib/auth';
import { formatShort, localToday } from '@/lib/dates';
import { kg } from '@/lib/format';
import { outbox } from '@/lib/outbox';
import { setsQueue } from '@/lib/setsQueue';
import { usePendingMeals } from '@/lib/sync';
import { useAsync } from '@/lib/useAsync';

export function MePage() {
  const user = useUser();
  const { setUser } = useAuth();
  const { requestSignOut, signOutDialog } = useSignOut();
  const today = useAsync(api.today);
  const plan = useAsync(api.goal);
  const pending = usePendingMeals();
  const roadmap = plan.data?.goal && plan.data.roadmap ? plan.data.roadmap : null;
  const last = today.data?.latest_weight ?? null;
  // Only today's weigh-in may be prefilled: the form saves this number as today's weight.
  const weighedToday = last !== null && last.measured_on === today.data?.date;

  return (
    <div>
      <PageHeader title="Me" subtitle="Your details, your data, and where the numbers come from." />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <Card title="Your details" tone="cream">
            {today.data && plan.data ? (
              <>
                <p className="mb-5 text-[15px] text-muted">
                  Changing these resets this week’s target. Your weight is saved as today’s weigh-in.
                </p>
                <ProfileForm
                  user={user}
                  currentWeight={weighedToday ? last.weight_kg : null}
                  weightHint={
                    last && !weighedToday
                      ? `Last weigh-in: ${kg(last.weight_kg)} on ${formatShort(last.measured_on)}. Enter today’s weight.`
                      : undefined
                  }
                  submitLabel="Save changes"
                  onSave={async (profile) => setUser(await api.saveProfile(profile))}
                  roadmap={
                    roadmap && {
                      look: roadmap.look_label,
                      phase: roadmap.this_week.label,
                      rateKgPerWeek: roadmap.this_week.rate_kg_per_week,
                    }
                  }
                />
              </>
            ) : today.error || plan.error ? (
              <ErrorState
                message={(today.error ?? plan.error)!}
                onRetry={() => {
                  if (today.error) today.reload();
                  if (plan.error) plan.reload();
                }}
              />
            ) : (
              <Spinner />
            )}
          </Card>
        </div>
        <div className="space-y-5 lg:col-span-2">
          <Card title="Your goal" tone="sun">
            <p className="text-sm leading-relaxed">
              The look you are aiming for sets your calories, protein, training focus and roadmap.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <ButtonLink to="/goal" variant="secondary" size="sm">
                Change your goal
              </ButtonLink>
              <ButtonLink to="/progress" variant="ghost" size="sm">
                See your roadmap
              </ButtonLink>
            </div>
          </Card>
          {canOpenSakhi(user) && (
            <Card title="Sakhi, for women" tone="pink">
              <p className="text-sm leading-relaxed">
                A separate section for adult women: iron, calcium and folate from your meals, against ICMR-NIN targets.
              </p>
              <ButtonLink to="/her" variant="secondary" size="sm" className="mt-3">
                Open Sakhi
              </ButtonLink>
            </Card>
          )}
          <Card title="Account" tone="lime">
            <p className="text-[15px] text-fg">{user.is_demo ? 'Demo account (deleted after 24 hours)' : user.email}</p>
            {pending.length > 0 && (
              <p className="mt-3 rounded-xl border border-line bg-sun-soft px-3 py-2 text-sm font-semibold">
                {pending.length === 1 ? '1 meal hasn’t' : `${pending.length} meals haven’t`} reached the server yet.
                When you sign out, you can send {pending.length === 1 ? 'it' : 'them'} first or discard{' '}
                {pending.length === 1 ? 'it' : 'them'}.
              </p>
            )}
            <Button variant="secondary" className="mt-4" onClick={requestSignOut}>
              Sign out
            </Button>
            {signOutDialog}
            {!user.is_demo && (
              <p className="mt-2 text-sm text-muted">
                Signing out ends this session on the server too. If you are offline, this device is signed out at once
                and the server stops accepting the session when it expires, within 3 days.
              </p>
            )}
          </Card>
          <SessionsCard isDemo={user.is_demo} hasPassword={user.has_password ?? true} />
          <RemindersCard isDemo={user.is_demo} />
          <DataCard />
          <Card title="Help measure Smarty" tone="sun">
            <p className="text-sm leading-relaxed">
              When you change a food or an amount Smarty suggested, it saves what it suggested next to what you chose.
              That is how its matching is measured on real meals. It is part of your data export and goes when you
              delete your account.
            </p>
            {!user.is_demo && (
              <ButtonLink to="/label" variant="secondary" size="sm" className="mt-3">
                Label contributed meals
              </ButtonLink>
            )}
          </Card>
          <Card title="Where the numbers come from" tone="blue">
            <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed">
              <li>
                Indian dishes: the Indian Nutrient Databank (INDB), 1,014 recipes built on the Indian Food Composition
                Tables 2017. Recipes with suspicious values are marked with a warning.
              </li>
              <li>Staples like milk, eggs and fruit: USDA FoodData Central (SR Legacy).</li>
              <li>
                Portions: standard servings from INDB, and household measures such as a katori (about 150 g) or a glass
                (about 250 g). Check these against your own utensils.
              </li>
              <li>This is not medical advice. Talk to a doctor before big changes, especially if you are unwell.</li>
            </ul>
            <ButtonLink to="/privacy" variant="secondary" size="sm" className="mt-3">
              Privacy: what is stored and where
            </ButtonLink>
          </Card>
        </div>
      </div>
    </div>
  );
}

function DataCard() {
  const { signOut } = useAuth();
  const user = useUser();
  const navigate = useNavigate();
  const [confirmText, setConfirmText] = useState('');
  const [busy, setBusy] = useState<'export' | 'delete' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reauth, setReauth] = useState<string | null>(null);

  async function exportData() {
    setBusy('export');
    setError(null);
    try {
      const data = await api.exportData();
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = `smarty-export-${localToday()}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(null);
    }
  }

  async function deleteAccount() {
    setBusy('delete');
    setError(null);
    setReauth(null);
    try {
      await api.deleteAccount();
      await outbox.discardAll();
      await setsQueue.discardAll();
      discardActivity(user.id);
      signOut(); // no question about unsent saves: they were just discarded
      navigate('/');
    } catch (err) {
      if (needsRecentSignIn(err)) setReauth(messageOf(err));
      else setError(messageOf(err));
      setBusy(null);
    }
  }

  return (
    <Card title="Your data">
      <p className="text-[15px] text-fg">Download everything you’ve logged as a JSON file.</p>
      <Button variant="secondary" className="mt-3" loading={busy === 'export'} onClick={exportData}>
        Download my data
      </Button>

      <div className="mt-6 rounded-xl border border-line bg-tomato-soft p-4">
        <p className="text-[15px] font-extrabold">Delete account</p>
        <p className="mt-1 text-sm text-muted">
          Permanently deletes your account, food log and weigh-ins. This can’t be undone. Type DELETE to confirm.
        </p>
        <div className="mt-3 flex gap-2">
          <label htmlFor="confirm-delete" className="sr-only">
            Type DELETE to confirm
          </label>
          <Input
            id="confirm-delete"
            autoComplete="off"
            value={confirmText}
            onChange={(e) => setConfirmText(e.target.value)}
            className="w-40"
          />
          <Button
            variant="danger"
            disabled={confirmText !== 'DELETE'}
            loading={busy === 'delete'}
            onClick={deleteAccount}
          >
            Delete
          </Button>
        </div>
      </div>
      <div className="mt-3">
        {reauth && <ReauthNotice message={reauth} />}
        <InlineError message={error} />
      </div>
    </Card>
  );
}
