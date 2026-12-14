import { useNavigate } from 'react-router-dom';
import { Logo } from '@/components/Layout';
import { ProfileForm } from '@/components/ProfileForm';
import { api } from '@/lib/api';
import { useAuth, useUser } from '@/lib/auth';

export function Onboarding() {
  const user = useUser();
  const { setUser, signOut } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="mx-auto max-w-xl px-4 py-10">
      <div className="mb-8 flex items-center justify-between">
        <Logo />
        <button type="button" onClick={signOut} className="text-sm font-medium text-stone-600 hover:text-stone-900">
          Sign out
        </button>
      </div>
      <h1 className="text-2xl font-semibold tracking-tight">A few details to set your first target</h1>
      <p className="mt-2 text-[15px] leading-relaxed text-stone-600">
        Your first calorie target comes from a standard formula (Mifflin-St Jeor), which can be off by several hundred
        calories for any one person. After two to four weeks of logging and weighing in, Smarty replaces it with an
        estimate from your own data.
      </p>
      <div className="mt-8 rounded-xl border border-stone-200 bg-white p-5 sm:p-6">
        <ProfileForm
          user={user}
          currentWeight={null}
          submitLabel="Set my target"
          onSave={async (profile) => {
            const updated = await api.saveProfile(profile);
            setUser(updated);
            navigate('/');
          }}
        />
      </div>
    </div>
  );
}
