# Evaluation protocol: weight plateau detection

Written 18 December 2026, before the detector or its simulator existed. The git history of this file is the
record of what was decided in advance. Later changes go under **Deviations** at the end, with a date and a reason.

## Question

When someone is losing weight, can Smarty tell a real stall from water noise sooner and more reliably with a
change-point test than with the fixed rule many apps use?

What the user sees: a notice on Home and Progress when a stall is detected, with the evidence (how long, how
sure) and what to check. It does **not** change calories by itself. The weekly re-plan's body model already
adjusts the target from the same weigh-ins. Changing calories again would count the stall twice.

## Simulated people (`eval/plateau_sim.py`)

Each person is followed for 84 days on a loss goal. The detector's model (straight lines with noise) is not
the model the data comes from:

* **True rate before any stall:** a loss of 0.25 to 1.0 kg a week (uniform). Start weight 55 to 110 kg.
* **Two groups, half each.** *Steady:* the rate holds for all 84 days, apart from a slowdown of up to 30%
  that grows linearly over the period (adaptive thermogenesis). *Stall:* from an onset day drawn from 28 to 63,
  the rate becomes a draw from −0.05 to +0.05 kg a week (a stall, or a slight regain).
* **Water:** AR(1) day-to-day water, standard deviation 0.3 to 0.9 kg and persistence 0.4 to 0.85, as in
  `app/coach/simulate.py`. Spikes of 0.5 to 1.5 kg (salty meals, travel) on about 3% of days, decaying by half a
  day. Half of the women also carry 0.5 to 1.5 kg of extra water on 5 days of each 28-day cycle, starting at a
  random phase. 50% women.
* **Weigh-ins:** daily with 10% skipped (50%), three times a week (30%) or weekly (20%).

## Methods

Both are run at weekly check-ins (days 28, 35, …, 84), each using only weigh-ins up to that day.

| Name | Rule |
|---|---|
| R fixed rule | Gap-aware trend weight (`app/coach/trend.py`, α = 0.1). Stall when the trend fell by less than `δ` over the last 14 days. |
| CP change-point | Over the last 42 days, fit a continuous two-piece line with the bend at each candidate day (leaving at least 14 days and 4 weigh-ins after it), keep the best. Stall when the probability that the slope after the bend is above −0.1 kg a week exceeds `p`. The slope's standard error uses the residual variance inflated for day-to-day correlation, `(1 + φ) / (1 − φ)`, where φ is the residuals' lag-1 autocorrelation of a single line (clipped to 0 to 0.9). With fewer than 6 weigh-ins in the window, no decision. |

## Tuning (development seeds 7000–7399 only)

Each method's single threshold (`δ` for R, `p` for CP) is set on the development seeds so that 10% of steady
people get at least one false alarm over the 9 weekly checks. Nothing else is tuned. Thresholds are then frozen
and written to the results file before the held-out run.

## Held-out run (seeds 8000–8999, run once)

Metrics:

1. **Main: detected within 21 days.** Share of stall-group people with an alarm at a check 0 to 21 days after
   onset (any check at or after the onset day, up to onset + 21).
2. **False alarms.** Share of steady people with any alarm; and share of stall-group people with an alarm
   before onset.
3. **Delay.** Median days from onset to first alarm among those detected by day 84.
4. **By weigh-in habit** (daily, three times a week, weekly), for metric 1.

Statistics: Wilson 95% intervals; exact McNemar test on paired detection (same people, same noise); bootstrap 95%
interval for the difference in detection (people resampled, 10,000 draws, seed 0).

## Decision rule

The change-point detector ships if, on the held-out seeds:

1. CP minus R in detection within 21 days has a 95% interval above zero, and
2. CP's false-alarm share among steady people is at most 15%.

If CP fails (1) but R meets (2), the fixed rule ships instead. If neither meets (2), no plateau notice ships, and
the result is published as it is.

## Deviations

None yet.
