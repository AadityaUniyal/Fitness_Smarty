import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from '@/App';

vi.mock('@/lib/auth', () => ({
  useAuth: () => ({ status: 'signedOut', user: null, error: null, retry: vi.fn() }),
}));

describe('privacy page', () => {
  it('opens without signing in and says where the data lives', () => {
    render(
      <MemoryRouter initialEntries={['/privacy']}>
        <App />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { name: 'Privacy' })).toBeInTheDocument();
    expect(screen.getByText(/Neon Postgres, in Singapore/)).toBeInTheDocument();
    expect(screen.getByText(/server holds only the encrypted copy/)).toBeInTheDocument();
    expect(screen.getByText(/sends only the meal text you typed to Groq/)).toBeInTheDocument();
    expect(screen.getByText(/Smarty doesn’t store the photo/)).toBeInTheDocument();
    expect(screen.getByText(/Only the step and the date/)).toHaveTextContent('Nothing about what you log');
    expect(screen.getByRole('link', { name: 'GitHub' })).toHaveAttribute(
      'href',
      'https://github.com/AadityaUniyal/Fitness_Smarty/issues',
    );
    expect(screen.getByRole('link', { name: /Back/ })).toHaveAttribute('href', '/');
  });
});
