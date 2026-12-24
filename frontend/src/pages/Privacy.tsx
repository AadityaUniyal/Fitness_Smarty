import { ArrowLeft } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Logo } from '@/components/Layout';
import { Card, PageHeader } from '@/components/ui';

const ISSUES = 'https://github.com/AadityaUniyal/Fitness_Smarty/issues';

// Every claim here is checked against the code and the hosting setup. Change this page when either changes
// (for example a new table, a new host, or sending more to an AI service).
export function PrivacyPage() {
  return (
    <div>
      <PageHeader
        title="Privacy"
        subtitle="What Smarty stores, where it lives, and how to take it back. Last updated 18 December 2026 (sign-up steps)."
      />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card title="What the server stores" tone="cream">
          <List>
            <li>
              <b>Your account:</b> name, email, and a bcrypt hash of your password. The password itself is never stored.
            </li>
            <li>
              <b>Your profile:</b> sex, birth year, height, activity level and goal. In Sakhi, your life stage (such as
              pregnant, after birth or after menopause), its date and the day you were cleared for exercise after birth,
              if you set them.
            </li>
            <li>
              <b>What you log:</b> meals (the words you typed, and the foods and amounts), weigh-ins, workouts, steps,
              sleep, water, cardio, and the meal plans Smarty makes for you.
            </li>
            <li>
              <b>Corrections:</b> when you change a food or an amount Smarty suggested, it keeps both, to measure how
              well it matches real meals.
            </li>
            <li>
              <b>Password resets:</b> if you ask for one, a fingerprint (hash) of the one-time link and when it expires.
              The link itself is only in the email.
            </li>
            <li>
              <b>Sign-up steps:</b> the day you finished setting up, the day you saved your first meal, whether you came
              back a week after signing up (days 7 to 13) and four weeks after (days 28 to 34), and the last day you
              used Smarty. Only the step and the date, to count how many people get started and keep going. Nothing
              about what you log, and no time, IP address or device. Demo accounts record none of it.
            </li>
            <li>
              <b>Crash reports:</b> if the app crashes, it sends the error message, a few lines of code location and the
              page&apos;s path (such as /plan) to the server log, not the database. Never your meals, the rest of the
              address, or what you typed.
            </li>
          </List>
        </Card>

        <Card title="Your cycle data stays yours" tone="pink">
          <List>
            <li>
              Period dates in Sakhi are encrypted in your browser with a passphrase only you know, before anything is
              sent. The server holds only the encrypted copy and cannot read it.
            </li>
            <li>If you forget the passphrase, nobody can recover the dates, including us.</li>
            <li>
              If you turn on the optional water-retention note, the server stores which week it applies to, never your
              period dates.
            </li>
          </List>
        </Card>

        <Card title="Where it lives" tone="blue">
          <List>
            <li>Database: Neon Postgres, in Singapore (AWS ap-southeast-1).</li>
            <li>API server: Render, in Singapore. Website: Vercel.</li>
            <li>Everything travels over HTTPS. The hosts keep their own standard server logs, such as IP addresses.</li>
            <li>
              No ads, no analytics or tracking scripts, and no cookies. Fonts come from Smarty’s own site. Nothing is
              sold or shared.
            </li>
            <li>
              To slow down repeated sign-in attempts, the database keeps your IP address next to a counter. Entries with
              no attempts for a day are deleted the next time the server starts.
            </li>
          </List>
        </Card>

        <Card title="“Ask AI” and meal photos" tone="cream">
          <List>
            <li>
              Nothing goes to an AI service unless you press <b>Ask AI</b> or pick a photo with <b>Snap your plate</b>.
              Your name, email and the rest of your log are never sent.
            </li>
            <li>
              <b>Ask AI</b> sends only the meal text you typed to Groq, an AI service in the USA, to be rewritten as a
              food list. Groq’s policy says it does not keep requests by default, but may log them for up to 30 days to
              fix faults or investigate abuse. If Groq is busy, the same text goes to Google Gemini instead.
            </li>
            <li>
              <b>Snap your plate</b> shrinks the photo on your device (which also removes its location data) and sends
              it to Google Gemini only to name the foods. Smarty doesn’t store the photo.
            </li>
            <li>
              Smarty uses Gemini’s free tier. Google’s terms for it say Google may use what is sent, photos included, to
              improve its products, and that people at Google may review it after it is separated from Smarty’s account.
              So photograph only your food: no faces, documents or anything private.
            </li>
            <li>
              Google allows its free tier only outside the EU, EEA, UK and Switzerland, so Gemini is off there. Smarty
              decides this from your browser’s time zone, which it sends with these requests.
            </li>
            <li>The foods and amounts still come from Smarty’s own database, and you check them before saving.</li>
          </List>
        </Card>

        <Card title="On this device" tone="lime">
          <List>
            <li>
              Your sign-in token, recent foods, copies of pages so the app opens offline, and meals waiting to be sent
              when you are offline.
            </li>
            <li>Signing out removes the token and the saved pages, and ends the session on the server.</li>
            <li>
              Sakhi's discreet mode is a setting on this device only. While it is on, the unlocked cycle vault is
              cleared from memory whenever you switch away from the tab.
            </li>
          </List>
        </Card>

        <Card title="Taking it back" tone="sun">
          <List>
            <li>
              <b>Download:</b> Me → Your data → Download my data gives you everything as a JSON file.
            </li>
            <li>
              <b>Delete:</b> deleting your account removes it and everything linked to it straight away. Neon keeps a
              rolling 6-hour restore history, so a copy can remain there for up to 6 hours.
            </li>
            <li>
              <b>Sessions:</b> changing your password, or “Sign out everywhere else” on the Me page, signs out every
              other device. That, deleting your account and setting a first password need a sign-in from the last 10
              minutes. A sign-in lasts 3 days, renewed while you use Smarty, and at most 7 days.
            </li>
            <li>Demo accounts and everything in them are deleted automatically after 24 hours.</li>
          </List>
        </Card>

        <Card title="Not medical advice">
          <List>
            <li>
              Smarty is a student project. Its targets and suggestions are estimates for healthy adults, not a diagnosis
              or treatment. Talk to a doctor before big changes, especially if you are pregnant, unwell or managing a
              condition.
            </li>
            <li>
              Questions or a problem? Open an issue on{' '}
              <a href={ISSUES} target="_blank" rel="noreferrer" className="font-bold underline underline-offset-4">
                GitHub
              </a>
              . Issues are public, so don’t include personal details.
            </li>
          </List>
        </Card>
      </div>
    </div>
  );
}

/** The privacy page for people who aren't signed in, with a way back. */
export function PublicPrivacyPage() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-6 sm:py-10">
      <div className="mb-6 flex items-center justify-between gap-4">
        <Link to="/" aria-label="Smarty home">
          <Logo />
        </Link>
        <Link to="/" className="flex items-center gap-1 text-sm font-bold underline underline-offset-4">
          <ArrowLeft size={16} aria-hidden /> Back
        </Link>
      </div>
      <PrivacyPage />
    </div>
  );
}

function List({ children }: { children: ReactNode }) {
  return <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed">{children}</ul>;
}
