import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { ProfileIn, User } from '@/lib/types';
import { ProfileForm, type RoadmapPace } from './ProfileForm';

function person(overrides: Partial<User> = {}): User {
  return {
    id: 7,
    email: 'asha@example.com',
    name: 'Asha',
    is_demo: false,
    onboarded: true,
    sex: 'female',
    birth_year: 1995,
    height_cm: 160,
    activity: 'light',
    goal_kind: 'lose',
    goal_rate_kg_per_week: 0.5,
    ...overrides,
  };
}

async function save(user: User, roadmap: RoadmapPace | null = null): Promise<ProfileIn> {
  const onSave = vi.fn<(profile: ProfileIn) => Promise<void>>().mockResolvedValue(undefined);
  render(
    <MemoryRouter>
      <ProfileForm user={user} currentWeight={62} submitLabel="Save changes" onSave={onSave} roadmap={roadmap} />
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
  await waitFor(() => expect(onSave).toHaveBeenCalledOnce());
  return onSave.mock.calls[0][0];
}

describe('profile form pace', () => {
  it('shows and saves a pace that is not one of the listed ones', async () => {
    const user = person({ goal_rate_kg_per_week: 0.62 });
    const sent = save(user);
    const pace = screen.getByRole('combobox', { name: 'How fast?' });

    expect(pace).toHaveValue('0.62');
    expect(screen.getByRole('option', { name: '0.62 kg a week (your current pace)', selected: true })).toBeVisible();
    expect(await sent).toMatchObject({ goal_kind: 'lose', goal_rate_kg_per_week: 0.62 });
  });

  it('shows the pace it will save when the stored one is above what can be picked here', async () => {
    const sent = save(person({ goal_rate_kg_per_week: 1.07 }));

    expect(screen.getByRole('combobox', { name: 'How fast?' })).toHaveValue('0.5');
    expect(screen.queryByRole('option', { name: /1\.07/ })).not.toBeInTheDocument();
    expect(await sent).toMatchObject({ goal_rate_kg_per_week: 0.5 });
  });

  it('keeps the own pace when switching goal and back', () => {
    render(
      <MemoryRouter>
        <ProfileForm
          user={person({ goal_rate_kg_per_week: 0.62 })}
          currentWeight={62}
          submitLabel="Save changes"
          onSave={vi.fn()}
        />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole('radio', { name: 'Gain weight' }));
    expect(screen.getByRole('combobox', { name: 'How fast?' })).toHaveValue('0.25');
    expect(screen.queryByRole('option', { name: /your current pace/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: 'Lose weight' }));
    expect(screen.getByRole('option', { name: '0.62 kg a week (your current pace)' })).toBeInTheDocument();
  });

  it('with a roadmap, shows its pace in place of the goal fields and leaves them out of the save', async () => {
    const roadmap = { look: 'Slim and toned', phase: 'Lean out', rateKgPerWeek: -1.07 };
    const sent = save(person({ goal_rate_kg_per_week: 1.07 }), roadmap);

    expect(screen.getByText('Losing about 1.07 kg a week this week (Lean out).')).toBeVisible();
    expect(screen.getByText(/Your slim and toned roadmap sets the pace each week\./)).toBeVisible();
    expect(screen.getByRole('link', { name: 'Change the look' })).toHaveAttribute('href', '/goal');
    expect(screen.queryByRole('combobox', { name: 'How fast?' })).not.toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: 'Gain weight' })).not.toBeInTheDocument();

    const body = await sent;
    expect(body).not.toHaveProperty('goal_kind');
    expect(body).not.toHaveProperty('goal_rate_kg_per_week');
    expect(body).toMatchObject({ name: 'Asha', weight_kg: 62 });
  });
});
