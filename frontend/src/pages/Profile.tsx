import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ProfileForm } from '@/components/ProfileForm';
import { Button, Card, ErrorState, InlineError, Input, PageHeader, Spinner } from '@/components/ui';
import { api, messageOf } from '@/lib/api';
import { useAuth, useUser } from '@/lib/auth';
import { localToday } from '@/lib/dates';
import { useAsync } from '@/lib/useAsync';

export function ProfilePage() {
  const user = useUser();
  const { setUser, signOut } = useAuth();
  const today = useAsync(api.today);

  return (
    <div>
      <PageHeader title="Profile" />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="lg:col-span-3">
          <Card title="Your details">
            {today.data ? (
              <>
                <p className="mb-5 text-[15px] text-stone-600">
                  Changing these resets this week’s target. Your weight is saved as today’s weigh-in.
                </p>
                <ProfileForm
                  user={user}
                  currentWeight={today.data.latest_weight?.weight_kg ?? null}
                  submitLabel="Save changes"
                  onSave={async (profile) => setUser(await api.saveProfile(profile))}
                />
              </>
            ) : today.error ? (
              <ErrorState message={today.error} onRetry={today.reload} />
            ) : (
              <Spinner />
            )}
          </Card>
        </div>
        <div className="space-y-4 lg:col-span-2">
          <Card title="Account">
            <p className="text-[15px] text-stone-700">
              {user.is_demo ? 'Demo account (deleted after 24 hours)' : user.email}
            </p>
            <Button variant="secondary" className="mt-4" onClick={signOut}>
              Sign out
            </Button>
          </Card>
          <DataCard />
          <Card title="Where the numbers come from">
            <ul className="space-y-2 text-sm leading-relaxed text-stone-700">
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
          </Card>
        </div>
      </div>
    </div>
  );
}

function DataCard() {
  const { signOut } = useAuth();
  const navigate = useNavigate();
  const [confirmText, setConfirmText] = useState('');
  const [busy, setBusy] = useState<'export' | 'delete' | null>(null);
  const [error, setError] = useState<string | null>(null);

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
    try {
      await api.deleteAccount();
      signOut();
      navigate('/');
    } catch (err) {
      setError(messageOf(err));
      setBusy(null);
    }
  }

  return (
    <Card title="Your data">
      <p className="text-[15px] text-stone-700">Download everything you’ve logged as a JSON file.</p>
      <Button variant="secondary" className="mt-3" loading={busy === 'export'} onClick={exportData}>
        Download my data
      </Button>

      <div className="mt-6 border-t border-stone-200 pt-5">
        <p className="text-[15px] font-medium text-stone-900">Delete account</p>
        <p className="mt-1 text-sm text-stone-600">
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
        <InlineError message={error} />
      </div>
    </Card>
  );
}
