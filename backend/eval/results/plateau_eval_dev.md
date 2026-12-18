# Plateau detection: dev seeds (400 people: 201 steady, 199 stall)

Protocol: `eval/PLATEAU_PROTOCOL.md`. Thresholds (tuned on development seeds for 10% false alarms): CP stall probability > 0.894; rule trend drop < -0.019 kg in 14 days.

| Method | Detected within 21 days | False alarms, steady | Alarm before onset | Median delay |
|---|---|---|---|---|
| R fixed rule | 21.1% (16.0%–27.3%) | 10.0% (6.5%–14.9%) | 6.0% | 27 days |
| CP change point | 26.6% (21.0%–33.2%) | 10.0% (6.5%–14.9%) | 4.5% | 25 days |

CP minus R, detected within 21 days: +5.5 points (95% CI -1.0 to +12.1); only R 15, only CP 26, McNemar p = 0.12.

Detected within 21 days, by weigh-in habit:

| Habit | R | CP |
|---|---|---|
| 3x | 27.4% | 35.5% |
| daily | 14.9% | 33.0% |
| weekly | 25.6% | 0.0% |

Run time 20 s.
