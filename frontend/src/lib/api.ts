import { localToday } from './dates';
import type {
  ActivitySummary,
  CardioSession,
  CardioSessionIn,
  Coach,
  DailyMetric,
  DailyMetricIn,
  DailyTotal,
  Day,
  Food,
  HerNutrients,
  HerStatus,
  HerMealPatterns,
  HerSuggestions,
  LifeStageKind,
  HerVault,
  HerVaultIn,
  ExerciseFeedbackOut,
  ExerciseHistory,
  ExerciseRating,
  TrainingProfile,
  TrainingProfileIn,
  PushConfig,
  ReminderPrefs,
  TrainingProgram,
  WorkoutLog,
  ExerciseInfo,
  WorkoutSetIn,
  LabelItem,
  LabelledMeal,
  Meal,
  LogEntry,
  LogIn,
  ParseOut,
  ProfileIn,
  TodayView,
  TokenOut,
  TrendPoint,
  User,
  Weight,
  MealPlan,
  PlanAdherence,
  WeekPlan,
  GoalInput,
  Measurement,
  RoadmapData,
  RoadmapView,
  Tape,
} from './types';

const BASE = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
const TOKEN_KEY = 'smarty.token';

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** A stable reason the server gave alongside the message, such as `reauth_required`. */
    public code?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

/** The server's 403 code when an action needs a recent sign-in (deleting the account, signing out everywhere,
 * setting a first password): the app asks the person to sign in again, then come back. */
export const REAUTH_REQUIRED = 'reauth_required';

export function needsRecentSignIn(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403 && error.code === REAUTH_REQUIRED;
}

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

let onUnauthorized: (() => void) | null = null;

/** Called when a signed-in request comes back 401 (expired or revoked token). */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler;
}

interface ValidationIssue {
  loc?: (string | number)[];
  msg?: string;
}

function describeIssue(issue: ValidationIssue): string {
  const field = issue.loc?.filter((p) => typeof p === 'string' && p !== 'body' && p !== 'query').pop();
  const msg = (issue.msg ?? 'is invalid').replace(/^Value error, /, '');
  if (!field) return msg;
  const label = String(field).replace(/_/g, ' ');
  return `${label.charAt(0).toUpperCase()}${label.slice(1)}: ${msg.charAt(0).toLowerCase()}${msg.slice(1)}`;
}

async function errorDetail(res: Response): Promise<{ message: string; code?: string }> {
  try {
    const data = await res.json();
    if (typeof data?.detail === 'string') return { message: data.detail };
    if (typeof data?.detail?.message === 'string') {
      return {
        message: data.detail.message,
        code: typeof data.detail.code === 'string' ? data.detail.code : undefined,
      };
    }
    if (Array.isArray(data?.detail)) return { message: data.detail.map(describeIssue).join('. ') };
  } catch {
    // Not JSON; fall through to the generic message.
  }
  return { message: `Something went wrong on the server (error ${res.status}).` };
}

export async function errorMessage(res: Response): Promise<string> {
  return (await errorDetail(res)).message;
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : 'Something went wrong.';
}

// ── Offline read cache ─────────────────────────────────────────────────────
// Successful GETs are kept in localStorage so the app still opens offline. Writes go through the outbox.
const CACHE_PREFIX = 'smarty.cache:';
const CACHE_INDEX = 'smarty.cache-index';
const CACHE_LIMIT = 40; // least recently written entries are evicted past this
const UNCACHED = ['/api/foods/', '/api/me/export', '/api/labels'];

function cacheWrite(path: string, data: unknown) {
  if (UNCACHED.some((p) => path.startsWith(p))) return;
  try {
    const index: string[] = JSON.parse(localStorage.getItem(CACHE_INDEX) ?? '[]');
    const next = [path, ...index.filter((k) => k !== path)];
    for (const evicted of next.splice(CACHE_LIMIT)) localStorage.removeItem(CACHE_PREFIX + evicted);
    localStorage.setItem(CACHE_PREFIX + path, JSON.stringify(data));
    localStorage.setItem(CACHE_INDEX, JSON.stringify(next));
  } catch {
    // Storage full or disabled: the cache is an optimisation, never a requirement.
  }
}

function cacheRead<T>(path: string): T | undefined {
  try {
    const raw = localStorage.getItem(CACHE_PREFIX + path);
    return raw === null ? undefined : (JSON.parse(raw) as T);
  } catch {
    return undefined;
  }
}

/** Forget every cached response (on sign-out, so the next person on this device sees none of it). */
export function clearCache() {
  const index: string[] = JSON.parse(localStorage.getItem(CACHE_INDEX) ?? '[]');
  for (const key of index) localStorage.removeItem(CACHE_PREFIX + key);
  localStorage.removeItem(CACHE_INDEX);
}

// ── Connection state ───────────────────────────────────────────────────────
type Listener = (online: boolean) => void;
const listeners = new Set<Listener>();
let reachable = true;

function setReachable(value: boolean) {
  if (value === reachable) return;
  reachable = value;
  listeners.forEach((l) => l(value));
}

/** Whether the last request reached the server. Pages show an offline banner when it didn't. */
export const connection = {
  get online() {
    return reachable;
  },
  subscribe(listener: Listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  markOnline: () => setReachable(true),
};

// ── Server waking up ───────────────────────────────────────────────────────
/** After this long without an answer, the app says the free server is probably waking from sleep. */
export const SLOW_AFTER_MS = 3000;
type WakeListener = (waking: boolean) => void;
const wakeListeners = new Set<WakeListener>();
let slowInFlight = 0;

function setSlow(delta: number) {
  const before = slowInFlight > 0;
  slowInFlight = Math.max(0, slowInFlight + delta);
  const now = slowInFlight > 0;
  if (before !== now) wakeListeners.forEach((l) => l(now));
}

/** Whether a request has been waiting longer than SLOW_AFTER_MS (a sleeping free-tier server, usually). */
export const serverWake = {
  get waking() {
    return slowInFlight > 0;
  },
  subscribe(listener: WakeListener) {
    wakeListeners.add(listener);
    return () => {
      wakeListeners.delete(listener);
    };
  },
};

/** Start waking the server early (from the landing page), so it is up by the time someone signs in. */
export function warmUpServer(): void {
  fetch(`${BASE}/health`).catch(() => undefined);
}

/** Where crash reports go (see lib/report.ts). */
export const API_BASE = BASE;

/** Longest wait for a response before giving up (the outbox retries saves later). Long enough for a free-tier
 * backend to wake from sleep (about 30-60 s on Render), short enough that a stalled request does not hang. */
export const REQUEST_TIMEOUT_MS = 75_000;

/** `cache: false` keeps a GET out of the offline read cache, for data whose stale copy would mislead. */
/** The browser's time zone, sent only with AI requests: Gemini's free tier may not serve Europe, so the server
 * turns Gemini features off for European zones (backend/app/ai/region.py). */
function timeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone ?? '';
  } catch {
    return '';
  }
}

/** `keepalive` lets a request finish after the page closes (sign-out, so the server still hears about it). */
async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  { cache = true, zone = false, keepalive = false } = {},
): Promise<T> {
  const token = tokenStore.get();
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (zone && timeZone()) headers['X-Time-Zone'] = timeZone();
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let res: Response;
  // Without a deadline a stalled connection keeps "Saving..." spinning forever and Retry can never start.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let slow = false;
  const slowTimer = setTimeout(() => {
    slow = true;
    setSlow(1);
  }, SLOW_AFTER_MS);
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      ...(keepalive ? { keepalive } : {}),
    });
  } catch {
    const timedOut = controller.signal.aborted;
    if (!timedOut) setReachable(false);
    const cached = method === 'GET' && token && cache ? cacheRead<T>(path) : undefined;
    if (cached !== undefined) return cached;
    // 408 counts as retryable for the outbox; a meal's client_id makes a repeat of a slow save harmless.
    if (timedOut) throw new ApiError(408, 'The server took too long to answer. Try again in a moment.');
    throw new ApiError(0, "Can't reach the server. Check your connection, or that the backend is running.");
  } finally {
    clearTimeout(timer);
    clearTimeout(slowTimer);
    if (slow) setSlow(-1);
  }
  setReachable(true);
  // Only if the refused token is still this device's: a late 401 for a token since replaced (renewed, or a new
  // sign-in after signing out) must not end the session that replaced it.
  if (res.status === 401 && token && tokenStore.get() === token) onUnauthorized?.();
  if (!res.ok) {
    const { message, code } = await errorDetail(res);
    throw new ApiError(res.status, message, code);
  }
  if (res.status === 204) return undefined as T;
  const data = (await res.json()) as T;
  // Skip if the person signed out (or someone else signed in) while this request was in flight.
  if (method === 'GET' && cache && token && tokenStore.get() === token) cacheWrite(path, data);
  return data;
}

const q = encodeURIComponent;

export const api = {
  register: (body: { email: string; password: string; name: string }) =>
    request<TokenOut>('POST', '/api/auth/register', body),
  login: (body: { email: string; password: string }) => request<TokenOut>('POST', '/api/auth/login', body),
  authFeatures: () =>
    request<{ password_reset: boolean; meal_photo?: boolean; google_client_id?: string | null }>(
      'GET',
      '/api/auth/features',
      undefined,
      { zone: true },
    ),
  google: (credential: string) => request<TokenOut>('POST', '/api/auth/google', { credential }),
  forgotPassword: (email: string) => request<{ detail: string }>('POST', '/api/auth/forgot', { email }),
  resetPassword: (token: string, newPassword: string) =>
    request<TokenOut>('POST', '/api/auth/reset', { token, new_password: newPassword }),
  demo: () => request<TokenOut>('POST', '/api/auth/demo'),
  /** End this session on the server, not just on this device. */
  logout: () => request<void>('POST', '/api/auth/logout', undefined, { keepalive: true }),
  /** A new token for the same session (same sign-in time), so someone using the app every few days stays in. */
  renewSession: () => request<TokenOut>('POST', '/api/auth/renew'),

  me: () => request<User>('GET', '/api/me'),
  saveProfile: (body: ProfileIn) => request<User>('PUT', `/api/me/profile?today=${localToday()}`, body),
  exportData: () => request<unknown>('GET', '/api/me/export'),
  deleteAccount: () => request<void>('DELETE', '/api/me?confirm=DELETE'),
  changePassword: (body: { current_password: string; new_password: string }) =>
    request<TokenOut>('PUT', '/api/me/password', body),
  signOutEverywhere: () => request<TokenOut>('POST', '/api/me/sessions/revoke'),

  pushConfig: () => request<PushConfig>('GET', '/api/push/config', undefined, { cache: false }),
  pushSubscribe: (sub: PushSubscriptionJSON) => request<void>('PUT', '/api/push/subscription', sub),
  pushUnsubscribe: (endpoint: string) =>
    request<void>('DELETE', `/api/push/subscription?endpoint=${encodeURIComponent(endpoint)}`),
  pushPrefs: (prefs: ReminderPrefs) => request<ReminderPrefs>('PUT', '/api/push/prefs', prefs),
  pushTest: () => request<{ sent: number }>('POST', '/api/push/test'),

  today: () => request<TodayView>('GET', `/api/today?today=${localToday()}`),
  coach: () => request<Coach>('GET', `/api/coach?today=${localToday()}`),
  phaseFlag: () =>
    request<{ share_luteal_flag: boolean; late_luteal: boolean }>('GET', `/api/coach/phase-flag?today=${localToday()}`),
  setPhaseFlag: (share_luteal_flag: boolean, late_luteal: boolean) =>
    request<{ share_luteal_flag: boolean; late_luteal: boolean }>(
      'PUT',
      `/api/coach/phase-flag?today=${localToday()}`,
      { share_luteal_flag, late_luteal },
    ),

  searchFoods: (text: string, limit = 8) => request<Food[]>('GET', `/api/foods/search?q=${q(text)}&limit=${limit}`),
  parseMeal: (text: string) => request<ParseOut>('POST', '/api/foods/parse', { text }, { zone: true }),
  /** Only when the user asks: the meal text goes to the server's AI reader (Groq). */
  parseMealWithAI: (text: string) => request<ParseOut>('POST', '/api/foods/parse/ai', { text }, { zone: true }),
  parseMealPhoto: (image: string, mime_type: string) =>
    request<ParseOut>('POST', '/api/foods/parse/photo', { image, mime_type }, { zone: true }),
  food: (code: string) => request<Food>('GET', `/api/foods/${q(code)}`),

  addToLog: (body: LogIn) => request<LogEntry[]>('POST', '/api/log', body),
  day: (date: string) => request<Day>('GET', `/api/log/day?date=${date}`),
  summary: (days: number) => request<DailyTotal[]>('GET', `/api/log/summary?days=${days}&today=${localToday()}`),
  updateEntry: (id: number, grams: number, portion_text?: string) =>
    request<LogEntry>('PATCH', `/api/log/${id}`, { grams, portion_text, recorded_at: new Date().toISOString() }),
  deleteEntry: (id: number) => request<void>('DELETE', `/api/log/${id}`),

  saveWeight: (measured_on: string, weight_kg: number) =>
    request<Weight>('PUT', '/api/weights', { measured_on, weight_kg }),
  weights: (days: number) => request<Weight[]>('GET', `/api/weights?days=${days}`),
  trend: (days: number) => request<TrendPoint[]>('GET', `/api/weights/trend?days=${days}`),
  deleteWeight: (id: number) => request<void>('DELETE', `/api/weights/${id}`),

  herStatus: () => request<HerStatus>('GET', `/api/her/status?today=${localToday()}`),
  herNutrients: (days: number) => request<HerNutrients>('GET', `/api/her/nutrients?days=${days}&today=${localToday()}`),
  herSuggestions: (days: number, budget: number, veg: boolean) =>
    request<HerSuggestions>(
      'GET',
      `/api/her/suggestions?days=${days}&budget=${budget}&veg=${veg}&today=${localToday()}`,
    ),
  // The vault is ciphertext; an offline copy could be older than one saved from another device, so it isn't cached.
  herVault: () => request<HerVault>('GET', `/api/her/vault?today=${localToday()}`, undefined, { cache: false }),
  saveHerVault: (body: HerVaultIn) => request<HerVault>('PUT', `/api/her/vault?today=${localToday()}`, body),
  deleteHerVault: () => request<void>('DELETE', '/api/her/vault'),
  setLifeStage: (stage: LifeStageKind | null, on: string | null) =>
    request<HerStatus>('PUT', `/api/her/life-stage?today=${localToday()}`, {
      stage,
      on,
    }),
  herMeals: (days: number) => request<HerMealPatterns>('GET', `/api/her/meals?days=${days}&today=${localToday()}`),

  trainingProfile: () =>
    request<TrainingProfile>('GET', '/api/training/profile', undefined, {
      cache: false,
    }),
  saveTrainingProfile: (body: TrainingProfileIn) =>
    request<TrainingProfile>('PUT', `/api/training/profile?today=${localToday()}`, body),
  deleteTraining: () => request<void>('DELETE', '/api/training/profile'),
  program: () => request<TrainingProgram>('GET', `/api/training/program?today=${localToday()}`),
  /** Make today a lighter training day (eased plan, sets kept out of progression), or go back to the full plan. */
  setCleared: (on: string | null) =>
    request<HerStatus>('PUT', `/api/her/life-stage/cleared?today=${localToday()}`, { on }),
  lightDay: (on: boolean) =>
    request<{ day: string; light: boolean }>(on ? 'PUT' : 'DELETE', `/api/training/light-day?today=${localToday()}`),
  /** `recorded_at` orders saves from several devices: the server keeps the newest and refuses older ones (409). */
  saveSets: (
    exercise_key: string,
    sets: WorkoutSetIn[],
    performed_on: string = localToday(),
    recorded_at: string = new Date().toISOString(),
  ) => request<{ saved: number }>('PUT', '/api/training/sets', { performed_on, exercise_key, sets, recorded_at }),
  swapExercise: (slot: string, exercise_key: string | null) =>
    request<{ swaps: Record<string, string> }>('PUT', '/api/training/swap', {
      slot,
      exercise_key,
    }),
  goal: () => request<RoadmapView>('GET', `/api/goal?today=${localToday()}`),
  setGoal: (body: GoalInput) => request<RoadmapView>('PUT', `/api/goal?today=${localToday()}`, body),
  previewGoal: (body: GoalInput) => request<RoadmapData>('POST', `/api/goal/preview?today=${localToday()}`, body),
  measurements: () => request<Measurement[]>('GET', '/api/body/measurements'),
  saveMeasurement: (body: Tape & { measured_on: string }) =>
    request<Measurement>('PUT', `/api/body/measurements?today=${localToday()}`, body),
  trainingLog: (weeks = 12) => request<WorkoutLog>('GET', `/api/training/log?weeks=${weeks}&today=${localToday()}`),
  exerciseLibrary: () => request<ExerciseInfo[]>('GET', '/api/training/exercises'),
  exerciseHistory: (key: string) => request<ExerciseHistory>('GET', `/api/training/history?exercise=${q(key)}`),
  sendExerciseFeedback: (exercise_key: string, slot: string, rating: ExerciseRating) =>
    request<ExerciseFeedbackOut>('POST', '/api/training/feedback', {
      exercise_key,
      slot,
      rated_on: localToday(),
      rating,
    }),

  activity: (days = 14) => request<ActivitySummary>('GET', `/api/activity?days=${days}&today=${localToday()}`),
  saveActivityDay: (body: DailyMetricIn) => request<DailyMetric>('PUT', '/api/activity/day', body),
  addCardio: (body: CardioSessionIn) => request<CardioSession>('POST', '/api/activity/cardio', body),
  deleteCardio: (id: number) => request<void>('DELETE', `/api/activity/cardio/${id}`),

  mealPlan: (day: string) => request<MealPlan>('GET', `/api/plan?day=${day}`),
  makeMealPlan: (day: string, veg: boolean, menu?: Partial<Record<Meal, string[]>>) =>
    request<MealPlan>('POST', `/api/plan?day=${day}&today=${localToday()}`, menu ? { veg, menu } : { veg }),
  weekPlan: (start: string) => request<WeekPlan>('GET', `/api/plan/week?start=${start}`),
  makeWeekPlan: (
    start: string,
    veg: boolean,
    budget: number | null,
    menus?: Record<number, { menu: Partial<Record<Meal, string[]>> }>,
  ) =>
    request<WeekPlan>('POST', `/api/plan/week?start=${start}&today=${localToday()}`, {
      veg,
      ...(budget ? { budget } : {}),
      ...(menus && Object.keys(menus).length ? { menus } : {}),
    }),
  planAdherence: () => request<PlanAdherence>('GET', `/api/plan/adherence?today=${localToday()}`),
  swapPlanDish: (day: string, meal: Meal, code: string) =>
    request<MealPlan>('POST', `/api/plan/swap?day=${day}`, { meal, code }),

  labels: () => request<LabelledMeal[]>('GET', '/api/labels'),
  importLabels: (author: string, texts: string[]) =>
    request<{ added: number; skipped: number }>('POST', '/api/labels/import', {
      author,
      texts,
    }),
  saveLabels: (id: number, items: LabelItem[]) => request<LabelledMeal>('PUT', `/api/labels/${id}`, { items }),
  skipLabel: (id: number) => request<LabelledMeal>('POST', `/api/labels/${id}/skip`),
  deleteLabel: (id: number) => request<void>('DELETE', `/api/labels/${id}`),
};

// ── Keeping a session alive ────────────────────────────────────────────────
/** A token lasts 3 days and the server renews it within the same session, up to 7 days after signing in. Asking
 * at most twice a day keeps anyone who opens the app every couple of days signed in for the whole 7 days. */
export const RENEW_AFTER_MS = 12 * 60 * 60 * 1000;

/** When the token was issued, in ms, read from its payload (no secret needed to read it), or null. */
export function tokenIssuedAt(token: string): number | null {
  try {
    const part = token.split('.')[1];
    if (!part) return null;
    const base64 = part.replace(/-/g, '+').replace(/_/g, '/');
    const iat = JSON.parse(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, '=')))?.iat;
    return typeof iat === 'number' ? iat * 1000 : null;
  } catch {
    return null;
  }
}

let renewing: Promise<void> | null = null;

/** Swap the token for a renewed one if it is older than RENEW_AFTER_MS. Never throws: if renewal fails the current
 * token keeps working until it expires, and a 401 signs out through the usual handler. */
export function renewSessionIfOld(now: number = Date.now()): Promise<void> {
  const token = tokenStore.get();
  const issued = token ? tokenIssuedAt(token) : null;
  if (!token || issued === null || now - issued < RENEW_AFTER_MS) return Promise.resolve();
  renewing ??= api
    .renewSession()
    .then(({ access_token }) => {
      // Skip if the person signed out, or someone else signed in, while this was in flight.
      if (tokenStore.get() === token) tokenStore.set(access_token);
    })
    .catch(() => undefined)
    .finally(() => {
      renewing = null;
    });
  return renewing;
}
