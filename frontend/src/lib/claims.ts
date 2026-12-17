// Every public number on the landing page lives here, next to where it comes from, so a re-run of an
// evaluation changes one file. Sources: backend/eval/results/parser_eval.md, coach_eval.md, forecast_eval.md and planner_eval.md.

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
  planner: {
    value: 69.8,
    decimals: 1,
    suffix: '%',
    label: 'meal plans that hit every target',
    footnote:
      'Calories within 5%, protein at least 90% and fat at most 115% of target, for 1,000 fresh simulated people: 100% of non-vegetarians but only 50% of vegetarians, who usually fall short on protein. Within 0.3 points of the exact optimiser.',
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
    body: 'Tokenising, Hindi and English number words, household units (katori, plate, glass), then a character-trigram index narrows 1,800 food names to 30 candidates for fuzzy scoring: 7.9× faster with the same answers, quick enough for search-as-you-type. Deterministic, so results are repeatable.',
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
    title: 'A strength model that knows its error',
    body: 'A fitness-fatigue state-space model over all your lifts: per-person coefficients from a population prior, Student-t forecasts and averaging over fatigue time constants. On 1,000 fresh simulated lifters per scenario it cut forecast error by about 20% and its 80% range held 77%. Its fatigue readout failed its test, so it stays off.',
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
    body: 'Baselines next to every headline number, paired confidence intervals, and ship rules written down before the run. The reports also say where the shipped version loses: to an alias lookup on part of the parser score, and to a weight-only controller in the coach simulation.',
  },
];
