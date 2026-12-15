// Every public number on the landing page lives here, next to where it comes from, so a re-run of an
// evaluation changes one file. Sources: backend/eval/results/parser_eval.md, coach_eval.md and insights_eval.md.

export interface Stat {
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  label: string;
  footnote: string;
}

export const CLAIMS = {
  parser: {
    value: 94,
    suffix: '%',
    label: 'right food picked',
    footnote:
      'Top-1 food match on 49 items of 40 test meals written by the developer (95% CI 83–98%). A plain alias lookup gets 76% on the same items. A test set written by other people is being collected.',
  } satisfies Stat,
  coach: {
    value: 0.21,
    decimals: 2,
    suffix: ' kg',
    label: 'weekly miss vs goal',
    footnote:
      'Average gap between planned and actual weekly change for 500 fresh simulated users (0.205 kg); a fixed formula missed by 0.444 kg, but a simple controller that only reads weigh-ins missed by 0.157 kg. A simulation, not a clinical trial.',
  } satisfies Stat,
  flaggedStat: {
    value: 286,
    label: 'suspicious recipes flagged',
    footnote: 'Of 1,014 INDB recipes, mostly fried foods with all the frying oil counted. Values are never edited; they carry a warning.',
  } satisfies Stat,
  foods: {
    value: 1050,
    label: 'foods, Indian first',
    footnote: '1,014 INDB recipes plus 36 USDA staples like milk, eggs and fruit.',
  } satisfies Stat,
  flagged: { value: 286, of: '1,014' },
};

export const ENGINEERING: { title: string; body: string }[] = [
  {
    title: 'A parser, not a chatbot',
    body: 'Tokenising, Hindi and English number words, household units (katori, plate, glass), then a character-trigram index narrows 1,800 food names to 30 candidates for fuzzy scoring: 6.4× faster with the same answers, quick enough for search-as-you-type. Deterministic, so results are repeatable.',
  },
  {
    title: 'A coach that weighs evidence',
    body: 'The formula estimate is a prior; your intake and weight trend give a data estimate. They are combined by precision weighting, so the target moves to your data only as fast as your data earns it, inside safety caps.',
  },
  {
    title: 'A forecast with honest error bars',
    body: 'Where your weight should be each week for 8 weeks, with a band 8 in 10 weigh-ins should land in. On 500 fresh simulated users the band held 83% of later weigh-ins and beat simply extending the weigh-in trend.',
  },
  {
    title: 'Offline-first logging',
    body: 'Meals are written to an IndexedDB outbox first and sent with a client-generated id. The server stores each id once per user, so retries after a dropped connection never double-log a meal.',
  },
  {
    title: 'A real app shell',
    body: 'A hand-written service worker caches the app so it opens without a network, and recent reads are cached on the device. Food search and meal parsing still need a connection.',
  },
  {
    title: 'Production plumbing',
    body: 'Versioned Alembic migrations (with a drift test), token-bucket rate limits on sign-in, JWT auth, and CI that runs the backend and frontend test suites.',
  },
  {
    title: 'Honest evaluation',
    body: 'Baselines next to every headline number, paired confidence intervals, and ship rules written down before the run. A Kalman-filter coach, a learned food-match ranker and a Bayesian plateau detector were built and tested this way; none met its bar, so none shipped. The reports also say where the shipped version loses: to an alias lookup on part of the parser score, and to a weight-only controller in the coach simulation.',
  },
];
