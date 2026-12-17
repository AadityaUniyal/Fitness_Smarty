# Pilot study: mess mode with hostel students

Draft, 17 December 2026. Not started. Every Smarty result so far comes from simulations or the developer's own
meals; this pilot is the first test with real users. It is written before anyone is recruited, and the
thresholds below are fixed before any data is seen, as with the other protocols in `backend/eval/`.

**Before recruiting anyone:** ask the department or the university's ethics committee whether this needs
approval, and follow what they say. It collects health-related data (weight, meals) from people, some of whom
may be classmates, so approval and genuinely voluntary consent matter more than speed.

## Questions

1. Do students follow mess-mode plans? (adherence, measured by the app)
2. Do they keep using it for four weeks? (retention)
3. Is it easy to use? (System Usability Scale)
4. Would they actually buy and eat the suggested add-ons? (survey)
5. Does logging a mess meal take little enough effort that they keep doing it? (logging days per week)

This is a pilot: small, with no control group. It can show whether mess mode is used and liked, and where it
breaks. It cannot show that Smarty changes anyone's weight, strength or health, and the write-up must not
claim that.

## Participants

- 10 to 20 adult students (18+) who eat most weekday meals in a hostel mess, recruited by an open notice, not
  by personal asks from the developer (classmates may find it hard to say no to a friend).
- Exclusions: anyone under 18; anyone pregnant, with a diagnosed eating disorder, or under medical dietary
  advice (calorie targets aren't appropriate for them without a clinician). The notice says so, and the
  consent form repeats it.
- No payment or grades tied to taking part.

## What participants do

- Week 0: sign the consent form, create an account (their own email; a nickname is fine), onboard, and fill a
  short baseline survey (mess, diet, current app use if any).
- Weeks 1 to 4: on most days, tick the mess menu and make a plan; log what they actually ate. Nothing else is
  required, and skipping days is fine; that is part of what is measured.
- End of week 4: the System Usability Scale (10 questions) and a short survey about the add-ons and the plans,
  plus an optional 15-minute interview.

## Measures (all fixed now)

| Measure | How | Source |
|---|---|---|
| Adherence | share of planned calories that was then logged, per planned day (the app's existing measure) | app |
| Logging days | days a week with at least one meal logged | app |
| Retention | logged at least once in week 4 | app |
| Plan use | days a week a mess-mode plan was made | app |
| Usability | System Usability Scale score, 0 to 100 | survey |
| Add-ons | "Did you buy or eat the suggested add-ons?" never / sometimes / mostly | survey |
| Problems | what was confusing, wrong or missing | interview notes |

## What would count as success (pilot thresholds)

These are the developer's choices for a first product test, not published standards:

- Median adherence on planned days at least 50%.
- At least half of participants still logging in week 4.
- Median System Usability Scale score at least 68 (the commonly quoted average for the scale; check the source
  before citing it in a report).
- At least half say they mostly or sometimes ate the suggested add-ons.

Missing a threshold is a finding, not a failure: it says what to fix first. Every result is reported,
including the ones that miss.

## Analysis

- Descriptive only: medians with interquartile ranges, and bootstrap 95% confidence intervals for the shares.
  With 10 to 20 people the intervals will be wide, and the write-up says so.
- People who stop early are counted, not dropped: retention is one of the questions.
- Interview notes are grouped into themes by hand. Quotes are used only with permission and without names.

## Data and privacy

- The app already stores what it needs. Analysis uses an export of only the study accounts, made by the
  developer, with emails removed and each person given a code (P01, P02, ...). The key linking codes to emails
  is kept separately and deleted when the study ends.
- Surveys collect no names.
- Data stays on the developer's machine and the app's existing hosts, is never shared with third parties, and is
  deleted (accounts included, unless a participant wants to keep theirs) within three months of the study
  ending.
- Anyone can stop at any time, without giving a reason, and ask for their data to be deleted; the app's own
  "Delete account" does it immediately.

## Consent form (template)

> **Smarty pilot study: mess-mode meal plans**
>
> You're invited to try Smarty, a student project app that plans meals from what your hostel mess serves, for
> four weeks. Taking part is voluntary and has no effect on grades or anything else.
>
> **What you'd do:** use the app on most days to plan and log your meals, then answer a short survey (about 10
> minutes) and, if you want, a 15-minute interview.
>
> **What is collected:** what the app already stores for any user (your meals, weight and plans), your survey
> answers, and interview notes if you take part. Your email is removed before analysis and replaced by a code.
>
> **Who sees it:** only the student running the study [and their supervisor, if any]. Results are reported
> without names.
>
> **Please don't take part** if you are under 18, pregnant, have or had an eating disorder, or follow a diet
> set by a doctor or dietitian. The app gives general nutrition targets, not medical advice.
>
> **Stopping:** you can stop any time without saying why. Deleting your account in the app removes your data
> immediately; you can also ask the student to delete your survey answers. Everything is deleted within three
> months of the study ending.
>
> **Questions or concerns:** [student's university email]; [supervisor or ethics contact, if required].
>
> I have read this, I am 18 or older, and I agree to take part: ____________  Date: ________
