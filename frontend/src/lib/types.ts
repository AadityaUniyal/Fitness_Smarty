// Mirrors backend/app/schemas.py. Dates are ISO strings (YYYY-MM-DD).

export type Sex = 'male' | 'female';
export type Activity = 'sedentary' | 'light' | 'moderate' | 'active' | 'very_active';
export type GoalKind = 'lose' | 'maintain' | 'gain';
export type Meal = 'breakfast' | 'lunch' | 'dinner' | 'snack';
export type Confidence = 'high' | 'medium' | 'low';

export interface TokenOut {
  access_token: string;
  token_type: string;
}

export interface User {
  id: number;
  email: string;
  name: string;
  is_demo: boolean;
  /** False for an account that signs in only with Google. */
  has_password?: boolean;
  onboarded: boolean;
  sex: Sex | null;
  birth_year: number | null;
  height_cm: number | null;
  activity: Activity | null;
  goal_kind: GoalKind | null;
  goal_rate_kg_per_week: number | null;
  life_stage?: LifeStageKind | null;
  life_stage_date?: string | null;
}

export interface ProfileIn {
  name: string;
  sex: Sex;
  birth_year: number;
  height_cm: number;
  weight_kg: number;
  activity: Activity;
  /** Leave both out to keep the current goal. Ignored by the server while a roadmap is active. */
  goal_kind?: GoalKind;
  goal_rate_kg_per_week?: number;
}

export interface Food {
  code: string;
  name: string;
  kcal_100g: number;
  protein_100g: number;
  carbs_100g: number;
  fat_100g: number;
  serving_unit: string | null;
  serving_g: number | null;
  source: string;
  quality_flags: string[];
  quality_notes: string[];
}

export interface Nutrients {
  kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
}

export interface ParsedItem {
  text: string;
  quantity: number;
  unit: string | null;
  food: Food | null;
  grams: number;
  nutrients: Nutrients;
  confidence: Confidence | 'none';
  notes: string[];
  alternatives: Food[];
}

export interface ParseOut {
  items: ParsedItem[];
  totals: Nutrients;
  /** The server can offer "Ask AI" for foods the parser couldn't find. */
  ai_available?: boolean;
  /** The server can read a meal photo. */
  photo_available?: boolean;
}

/** What the parser suggested for an item that came from a typed meal, saved next to the user's choice
 * so matching can be measured on real corrections. */
export interface MatchFeedbackIn {
  said: string;
  suggested_code: string | null;
  candidates: string[];
  parsed_grams: number;
}

export interface LogItemIn {
  food_code?: string;
  grams: number;
  portion_text?: string;
  custom_name?: string;
  custom_kcal?: number;
  custom_protein_g?: number;
  custom_carbs_g?: number;
  custom_fat_g?: number;
  feedback?: MatchFeedbackIn;
}

export interface LogIn {
  /** Client-generated id that makes the write idempotent: a retried request is stored once. */
  client_id?: string;
  eaten_on: string;
  meal: Meal;
  items: LogItemIn[];
}

export interface LogEntry extends Nutrients {
  id: number;
  eaten_on: string;
  meal: Meal;
  food_code: string | null;
  name: string;
  portion_text: string;
  grams: number;
  /** One standard deviation of this entry's calories, estimated from how the amount and food were given. */
  kcal_sd?: number;
}

export interface Day {
  date: string;
  entries: LogEntry[];
  totals: Nutrients;
  kcal_sd?: number;
}

export interface DailyTotal {
  date: string;
  kcal: number;
  protein_g: number;
  entries: number;
}

export interface Weight {
  id: number;
  measured_on: string;
  weight_kg: number;
}

export interface TrendPoint {
  date: string;
  weight_kg: number | null;
  trend_kg: number;
}

export interface Target {
  week_start: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  tdee: number;
  tdee_sd: number;
  confidence: Confidence;
  explanation: string[];
}

export interface Coach {
  target: Target;
  formula_tdee: number;
  data_tdee: number | null;
  weight_slope_kg_per_week: number | null;
  avg_logged_intake: number | null;
  logged_days: number;
  weigh_ins: number;
  window_days: number;
  history: Target[];
  forecast: Forecast | null;
  /** Change-point check on the last 42 days of weigh-ins, while the goal is to lose weight. */
  plateau?: Plateau | null;
}

export interface Plateau {
  stalled: boolean;
  /** That the recent slope is above −0.1 kg a week. */
  probability: number;
  since: string;
  weeks: number;
  slope_kg_per_week: number;
  slope_sd: number;
  before_kg_per_week: number;
  checks: string[];
}

export interface ForecastPoint {
  date: string;
  mean_kg: number;
  low80_kg: number;
  high80_kg: number;
}

/** Eight-week weight forecast if the user keeps this week's target (backend/app/coach/forecast.py). */
export interface Forecast {
  as_of: string;
  level_kg: number;
  target_calories: number;
  burn: number;
  points: ForecastPoint[];
  explanation: string[];
}

/** Today's share of the weekly target: more carbs on a training day, fewer on a rest day. */
export interface DayTarget {
  kind: 'training' | 'rest' | 'even';
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  delta_kcal: number;
  note?: string | null;
}

export interface TodayView {
  date: string;
  target: Target;
  /** Set when training-day carbs are on and today is a training or rest day. */
  day_target?: DayTarget | null;
  day: Day;
  latest_weight: Weight | null;
  trend_kg: number | null;
  /** About how many calories today's logged lifting burned; shown, never added to the target. */
  training_kcal?: number | null;
}

// ── Blind labelling (held-out test set) ─────────────────────────────────────
export const LABEL_UNITS = [
  'katori',
  'bowl',
  'plate',
  'glass',
  'cup',
  'piece',
  'slice',
  'tbsp',
  'tsp',
  'handful',
  'serving',
  'g',
  'kg',
  'ml',
  'l',
] as const;
export type LabelUnit = (typeof LABEL_UNITS)[number];

export interface LabelItem {
  said: string;
  /** Every acceptable catalog food; empty means "not in the database". */
  codes: string[];
  qty: number;
  unit: LabelUnit | null;
}

export interface LabelledMeal {
  id: number;
  author: string;
  text: string;
  status: 'todo' | 'done' | 'skipped';
  items: LabelItem[] | null;
}

// ── Sakhi, the women's section ─────────────────────────────────────────────
export type LifeStageKind = 'pregnant' | 'breastfeeding' | 'postpartum' | 'perimenopause' | 'postmenopause';

export interface HerLifeStage {
  kind: LifeStageKind;
  /** Due date when pregnant, the baby's birth date after birth, null around menopause. */
  on: string | null;
  active: boolean;
  label: string;
  energy_kcal: number;
  protein_g: number;
  note: string | null;
  week: number | null;
  trimester: number | null;
  months: number | null;
  /** After birth: the day a doctor or midwife cleared exercise. */
  cleared_on?: string | null;
}

export interface HerStatus {
  eligible: boolean;
  reason: string | null;
  life_stage: HerLifeStage | null;
}

export interface HerMeal {
  meal: Meal;
  kcal: number;
  protein_g: number;
  fibre_g: number;
  carbs_g: number;
}

export interface HerMealPatterns {
  days: number;
  logged_days: number;
  fibre_coverage: number | null;
  days_with: Record<Meal, number>;
  avg_fibre_g: number | null;
  avg_protein_per_main_meal_g: number | null;
  by_day: { date: string; meals: HerMeal[] }[];
}

export type HerNutrientKey = 'iron_mg' | 'calcium_mg' | 'folate_ug';

export interface HerNutrient {
  key: HerNutrientKey;
  label: string;
  unit: string;
  /** Estimated Average Requirement: ICMR-NIN's figure for planning one person's diet. */
  ear: number;
  rda: number;
  /** Per logged day; null with no logs in the window. */
  average: number | null;
  days_at_ear: number;
}

export type HerDay = { date: string; kcal: number } & Record<HerNutrientKey, number>;

export interface HerNutrients {
  days: number;
  logged_days: number;
  /** Share of logged calories from foods whose iron, calcium and folate are known. */
  coverage: number | null;
  source: string;
  nutrients: HerNutrient[];
  daily: HerDay[];
}

export interface HerGap {
  key: HerNutrientKey;
  label: string;
  unit: string;
  average: number;
  ear: number;
  gap: number;
  added: number | null;
  closed: boolean | null;
}

export type HerSuggestionItem = {
  code: string;
  name: string;
  portion: string;
  portions: number;
  grams: number;
  kcal: number;
  /** Logged in the last 30 days. */
  familiar: boolean;
} & Record<HerNutrientKey, number>;

export interface HerSuggestions {
  status: 'not_enough_logs' | 'no_gap' | 'closed' | 'partial' | 'none_fit' | 'life_stage';
  days: number;
  logged_days: number;
  budget_kcal: number;
  method: string;
  gaps: HerGap[];
  items: HerSuggestionItem[];
  added_kcal: number;
}

/** Sakhi's vault as the server stores it: ciphertext it cannot read. */
export interface HerVault {
  scheme: string;
  salt: string;
  kdf_iterations: number;
  iv: string;
  ciphertext: string;
  version: number;
  updated_at: string;
}

export interface HerVaultIn {
  scheme: string;
  salt: string;
  kdf_iterations: number;
  iv: string;
  ciphertext: string;
  base_version: number | null;
}

// ── Trainer ────────────────────────────────────────────────────────────────
export type TrainingGoal = 'strength' | 'muscle' | 'fat_loss' | 'fitness';
export type Experience = 'beginner' | 'intermediate' | 'advanced';
export type Equipment = 'none' | 'dumbbells' | 'gym';

export interface TrainingProfile {
  goal: TrainingGoal;
  experience: Experience;
  days_per_week: number;
  session_minutes: number;
  equipment: Equipment;
  avoid: string[];
  swaps: Record<string, string>;
  split?: SplitStyle;
  /** Training weekdays, 0 = Monday; null means the default spread. */
  weekdays?: number[] | null;
  /** Only for split = custom: one entry per training day, in order. */
  custom_days?: CustomDay[] | null;
  /** More carbs on training days, fewer on rest days, same weekly total. */
  day_carbs?: boolean;
}

export type SplitStyle = 'auto' | 'full_body' | 'upper_lower' | 'ppl' | 'bro' | 'custom';

export interface CustomDay {
  name: string;
  exercises: string[];
}

export interface ExerciseInfo {
  key: string;
  name: string;
  pattern: string;
  primary: string;
  equipment: Equipment;
  level: number;
  loaded: boolean;
}

export interface WorkoutLogDay {
  date: string;
  sets: number;
  volume_kg: number;
  kcal: number | null;
  exercises: {
    key: string;
    name: string;
    primary: string | null;
    sets: number;
    best: { weight_kg: number | null; reps: number };
    volume_kg: number;
  }[];
}

export interface WorkoutLogWeek {
  /** Monday of the week. */
  start: string;
  sessions: number;
  sets: number;
  volume_kg: number;
  muscles: Record<string, number>;
}

export interface WorkoutLog {
  weeks: WorkoutLogWeek[];
  /** Newest first. */
  days: WorkoutLogDay[];
  planned_per_week: number;
  streak_weeks: number;
  total_sessions: number;
}

export interface TrainingProfileIn extends Omit<TrainingProfile, 'swaps'> {
  sync_diet: boolean;
}

export interface WorkoutSetIn {
  weight_kg: number | null;
  reps: number;
  rir: number;
}

export interface LoggedSession {
  date: string;
  sets: WorkoutSetIn[];
}

export interface StrengthPoint {
  date: string;
  e1rm: number;
  low: number;
  high: number;
}

export interface Prescription {
  weight_kg: number | null;
  reps: number;
  rir: number;
  basis: 'first_time' | 'rir_rule' | 'reps' | 'light_day' | 'after_birth';
  reason: string;
}

export interface PlannedExercise {
  slot: string;
  key: string;
  name: string;
  primary: string;
  secondary: string[];
  equipment: Equipment;
  loaded: boolean;
  cue: string;
  sets: number;
  reps_low: number;
  reps_high: number;
  rir: number;
  rest_s: number;
  /** Smallest load step for this exercise (0 for bodyweight). */
  increment_kg?: number;
  prescription: Prescription;
  last: LoggedSession | null;
  logged_today: LoggedSession | null;
  e1rm: StrengthPoint | null;
  /** Performance model: today's one-rep max, median and 80% range (null before 5 sessions). */
  forecast?: StrengthPoint | null;
  /** True when the user's past ratings put this exercise here instead of the library's first choice. */
  from_ratings?: boolean;
  alternatives: { key: string; name: string }[];
  /** About how many calories one set and its rest burn (null without a weigh-in). */
  kcal_per_set?: number | null;
}

export interface PlannedSession {
  day: number;
  /** 0 = Monday. */
  weekday?: number;
  template: string;
  name: string;
  minutes: number;
  kcal?: number | null;
  exercises: PlannedExercise[];
}

export interface TrainingProgram {
  sessions: PlannedSession[];
  weekly_sets: Record<string, number>;
  notes: string[];
  next_day: number;
  /** The session planned for today's weekday, or null on a rest day. */
  today_day?: number | null;
  kcal_today?: number | null;
  /** Today is a lighter day: every exercise is eased and today's sets stay out of progression. */
  light_today?: boolean;
  /** Getting back to training in the first year after birth; null otherwise. */
  after_birth?: AfterBirth | null;
  split?: SplitStyle;
  split_label?: string;
  trained_days_total: number;
  weekly_cardio_minutes?: number;
  week_sessions_done?: number;
  week_sessions_planned?: number;
  diet: {
    current: string | null;
    suggested: 'lose' | 'maintain' | 'gain';
    rate_kg_per_week: number;
    matches: boolean;
    paused: boolean;
    message: string;
  };
}

export type ExerciseRating = 'good' | 'disliked' | 'skipped' | 'pain';

export interface ExerciseFeedbackOut {
  saved: boolean;
  rating: ExerciseRating;
  avoided: boolean;
  message: string | null;
}

export type CardioKind = 'walk' | 'run' | 'cycle' | 'swim' | 'sport' | 'other';

export interface DailyMetric {
  day: string;
  steps: number | null;
  sleep_min: number | null;
  water_ml: number | null;
}

export interface DailyMetricIn {
  day: string;
  steps?: number | null;
  sleep_min?: number | null;
  water_ml?: number | null;
}

export interface CardioSession {
  id: number;
  day: string;
  kind: CardioKind;
  minutes: number;
  distance_km: number | null;
  rpe: number | null;
}

export interface CardioSessionIn {
  day: string;
  kind: CardioKind;
  minutes: number;
  distance_km?: number | null;
  rpe?: number | null;
  client_id?: string;
}

export interface ActivitySummary {
  days: DailyMetric[];
  cardio: CardioSession[];
  weekly_cardio_minutes: number;
}

export interface ExerciseHistory {
  exercise: string;
  name: string;
  sessions: LoggedSession[];
  trend: StrengthPoint[];
}

// ── Meal planner ───────────────────────────────────────────────────────────
export interface PlanItem {
  meal: Meal;
  code: string;
  name: string;
  /** One household portion, e.g. "2 roti"; `level` is how many portions (0.5 to 2). */
  portion: string;
  level: number;
  grams: number;
  kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  /** Logged by this person in the last 30 days. */
  familiar: boolean;
  /** Mess mode: not served by the mess; something to keep in your room or buy. */
  addon?: boolean;
  /** Rupees for this portion: the developer's estimate of a home-cooked or hostel price, not a survey. */
  price?: number;
}

export interface PlanMacros {
  kcal: number;
  protein: number;
  carbs: number;
  fat: number;
}

export interface MealPlan {
  day: string;
  veg: boolean;
  /** Mess mode: the dishes the mess served at each meal; null for an everyday plan. */
  menu?: Partial<Record<Meal, string[]>> | null;
  method: string;
  targets: PlanMacros;
  totals: PlanMacros;
  items: PlanItem[];
  meets_target: boolean;
  notes: string[];
  /** Rupees for the day at the estimated prices. */
  cost?: number;
}

export interface WeekPlan {
  start: string;
  /** "week" plans the 7 days together; "day" chains the daily planner. */
  method: string;
  days: MealPlan[];
  cost: number;
  /** The budget the week was made with; only on the response that made it. */
  budget?: number | null;
  /** Different non-staple foods across the week. */
  distinct_foods: number;
}

export interface PlanAdherence {
  window_days: number;
  planned_days: number;
  /** Mean share of planned calories that was logged, 0 to 1; null before any planned day has passed. */
  mean: number | null;
  days: { day: string; adherence: number }[];
}

// ── Goal and roadmap (Smarty v3) ─────────────────────────────────────────────
export type Look = 'muscular' | 'fit' | 'slim' | 'strong' | 'healthy';
export type BodyType = 'lean' | 'average' | 'soft';

export interface RoadmapPhase {
  kind: 'lean_out' | 'build' | 'recomp' | 'maintain' | 'diet_break' | 'strength';
  label: string;
  start_week: number;
  weeks: number;
  /** Share of body weight per week, signed. */
  rate: number;
}

export interface RoadmapPoint {
  week: number;
  weight: number;
  weight_lo: number;
  weight_hi: number;
  body_fat: number;
  body_fat_lo: number;
  body_fat_hi: number;
  lean: number;
}

export interface RoadmapData {
  look: Look;
  look_label: string;
  band: [number, number] | null;
  weeks: number;
  phases: RoadmapPhase[];
  path: RoadmapPoint[];
  reaches_target: boolean;
  earliest_weeks: number | null;
  training_goal: TrainingGoal;
  protein_g_per_kg: number;
  this_week: {
    kind: RoadmapPhase['kind'];
    label: string;
    rate: number;
    rate_kg_per_week: number;
    weeks_left_in_phase: number;
  };
  estimate: {
    weight: number;
    fat_kg: number;
    lean_kg: number;
    body_fat: number;
    body_fat_sd: number;
    tdee: number;
    tdee_sd: number;
    kcal_per_kg: number;
  };
  reasons?: string[];
}

export interface GoalInfo {
  look: Look;
  start_date: string;
  start_weight: number;
  deadline: string | null;
  body_type: string | null;
}

export interface RoadmapView {
  goal: GoalInfo | null;
  roadmap: RoadmapData | null;
  reasons: string[];
  week_start: string | null;
}

export interface Tape {
  waist_cm: number;
  neck_cm: number;
  hip_cm?: number | null;
}

export interface GoalInput {
  look: Look;
  deadline: string | null;
  body_type?: BodyType | null;
  tape?: Tape | null;
}

export interface Measurement extends Tape {
  measured_on: string;
  body_fat: number | null;
}

export interface ReminderPrefs {
  weigh_in: boolean;
  meals: boolean;
  workout: boolean;
}

export interface PushConfig {
  /** Null when the server has no VAPID keys: reminders are hidden. */
  public_key: string | null;
  devices: number;
  prefs: ReminderPrefs;
}

export interface AfterBirth {
  /** recovery: waiting for the postnatal check; rebuild: the 6 weeks after it; done: back to the usual plan. */
  phase: 'recovery' | 'rebuild' | 'done';
  week: number | null;
  weeks_since_birth: number;
  cleared_on: string | null;
  running_from: string;
  running_ok: boolean;
}
