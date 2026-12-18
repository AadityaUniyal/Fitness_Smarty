# Plateau detection: heldout seeds (1000 people: 513 steady, 487 stall)

Protocol: `eval/PLATEAU_PROTOCOL.md`. Thresholds (tuned on development seeds for 10% false alarms): CP stall probability > 0.894; rule trend drop < -0.019 kg in 14 days.

| Method | Detected within 21 days | False alarms, steady | Alarm before onset | Median delay |
|---|---|---|---|---|
| R fixed rule | 26.1% (22.4%–30.2%) | 9.9% (7.6%–12.8%) | 5.1% | 26 days |
| CP change point | 30.2% (26.3%–34.4%) | 10.5% (8.2%–13.5%) | 3.9% | 24 days |

CP minus R, detected within 21 days: +4.1 points (95% CI +0.2 to +8.0); only R 39, only CP 59, McNemar p = 0.054.

Detected within 21 days, by weigh-in habit:

| Habit | R | CP |
|---|---|---|
| 3x | 26.1% | 37.0% |
| daily | 22.8% | 36.8% |
| weekly | 34.3% | 4.0% |

Run time 10 s.
