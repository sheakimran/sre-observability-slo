# SLO design and math

## Definitions

| Term | Meaning in this project |
|---|---|
| SLI | A measured ratio of good events to valid events |
| SLO | The target ratio over a window (99.5% availability, 95% latency) |
| Error budget | `1 - SLO`; the allowed bad fraction |
| Burn rate | Bad-event ratio divided by the error-budget fraction |
| Window | 30 days in production; 7 days in the local dashboard because Prometheus retains 15 days |

## Availability SLI

```promql
1 - (
  sum(increase(http_requests_total{status=~"5.."}[7d]))
  /
  clamp_min(sum(increase(http_requests_total[7d])), 1)
)
```

- Valid events: every HTTP request except `/metrics` (the middleware skips it).
- Good events: status codes outside 5xx. 4xx responses are client errors and are not counted as availability failures; this is a deliberate product decision.
- The 7-day window is a local proxy. Change both the recording rule window and the dashboard label to 30d in production.

At 99.5%, the 30-day availability error budget is **216 minutes** (3.6 hours) of full outage, or an equivalent fraction of partial failures.

## Latency SLI

```promql
sum(rate(http_request_duration_seconds_bucket{le="0.3"}[5m]))
/
clamp_min(sum(rate(http_request_duration_seconds_count[5m])), 0.001)
```

- Good event: request duration <= 300ms.
- The histogram buckets include 0.3 explicitly; without that bucket the ratio would be interpolated and the SLO would be ambiguous.
- The metric is server-side request duration. It excludes network time and client rendering, so it is not a full user-experience SLO.
- At 95%, the 30-day latency budget is **5% of requests** slower than 300ms, about 36 hours of equivalent full violation.

## Error budget

| SLO | Budget fraction | 30-day budget |
|---|---|---|
| Availability 99.5% | 0.005 | 216 minutes |
| Latency 95% under 300ms | 0.05 | 5% of requests |

Budget remaining:

```promql
clamp_min(1 - ((1 - slo:http_availability:ratio_7d) / 0.005), 0)
```

A value of 1 means untouched; 0 means exhausted. The dashboard shows this as a percentage.

## Burn rate

Burn rate = observed bad ratio / allowed bad fraction.

```text
availability burn = error_ratio / 0.005
latency burn      = slow_ratio / 0.05
```

| Burn rate | Budget consumed in 1 hour | Time to exhaust 30-day budget | Use |
|---|---|---|---|
| 1 | 0.14% | 30 days | Normal |
| 6 | 0.83% | 5 days | Slow-burn ticket |
| 14.4 | 2% | ~2.08 days | Fast-burn page |
| 72 | 10% | ~10 hours | Severe |

Why 14.4? At 14.4x, 2% of the 30-day budget is consumed in one hour. Combined with a 5-minute short window, it pages quickly without firing on a single bad minute. Why 6? At 6x, 5% is consumed in six hours; combined with a 30-minute window it catches a steady leak that a 5-minute alert would miss.

## Multi-window alerting

Each burn-rate alert requires a **long window** and a **short window** to be above threshold:

- 1h + 5m for fast burn: sustained for an hour, still active in the last five minutes.
- 6h + 30m for slow burn: sustained for six hours, still active in the last thirty minutes.

The short window prevents a stale alert from firing after the incident has recovered. The long window prevents a brief spike from paging. This is the standard multi-window, multi-burn-rate approach; it is more actionable than a static error-rate threshold.

## Alert thresholds

| Alert | Long / short | Threshold | For | Severity |
|---|---|---|---|---|
| Availability fast | 1h / 5m | 14.4 | 2m | critical |
| Availability slow | 6h / 30m | 6 | 15m | warning |
| Latency fast | 1h / 5m | 14.4 | 2m | critical |
| Budget exhausted | 7d | < 99.5% | 10m | warning |
| High error rate | 5m | > 5% | 5m | warning |
| High p95 | 5m | > 500ms | 10m | warning |

The symptom alerts (error rate, p95) are deliberately less sensitive than the burn-rate alerts. They help during an incident but are not the primary paging signal.

## Error-budget policy

A policy makes the budget actionable:

1. **Budget healthy (>25%):** normal release cadence.
2. **Budget low (10-25%):** require a reliability review before risky changes; prioritize fixes.
3. **Budget exhausted (0%):** freeze feature releases for the service until the budget is restored or an explicit exception is approved by the service owner.
4. **Fast burn:** page the on-call, follow the runbook, and open an incident.
5. **Slow burn:** create a ticket with an owner and a due date; do not page outside hours unless it accelerates.

Exceptions must name the risk, the compensating control, and the expiry date.

## Measurement caveats

- Status labels use the numeric code (`200`, `503`) and path labels use the route path. Do not add user IDs or raw URLs; cardinality will explode.
- `/metrics` is excluded from request metrics to avoid self-scraping distortion.
- 4xx is excluded from availability. If the product treats 401/429 as failures, change the SLI and document it.
- The histogram is server-side; a slow client or a saturated network can be invisible.
- The local 7-day ratio is not statistically equivalent to a 30-day SLO; use it for demonstration and trend, not for a contractual claim.
- Prometheus restart loses in-memory data not yet persisted; the Compose volume keeps the TSDB across restarts.

## Changing an SLO

1. Update the objective in the dashboard, the recording rule denominators, and every alert threshold. They are intentionally explicit, not hidden in one variable.
2. Recalculate the budget and burn-rate thresholds.
3. Update docs/slo.md and the runbook.
4. Announce the change; an SLO is an agreement, not a dashboard setting.
