# Phase 14 - Performance Report

**Measured:** 2026-11-07 on the local Windows/Python 3.13/XAMPP MariaDB
environment. Measurements use the Flask test client and local database, not
network requests to a deployed server.

## Method

`tests/phase14_performance.py`, invoked through
`tests/run_isolated_tests.py --performance`, creates and removes a disposable
database clone. It uses a temporary station with 20 available chargers, 50
faulty chargers, 50 EVs, and 50 affected bookings. The allocation benchmark
performs 50 allocation calls. Conflict scan performs three scans. Recovery runs
once over the 50 affected bookings. The API timings use five booking API calls
and ten health API calls. The load test submits 100 requests to one charger with
a maximum of eight worker threads.

Do not invoke the benchmark script directly against the regular application
database. Use the isolated runner so all benchmark fixtures are placed in and
removed from a temporary clone.

## Results

| Measurement | Runs / workload | Minimum | Median | Mean | Maximum |
|---|---:|---:|---:|---:|---:|
| Greedy allocation | 50 EVs, 20 compatible chargers | 15.121 ms | 36.505 ms | 35.552 ms | 54.322 ms |
| Conflict detection | 3 scans with 50 simulated faults | 26.451 ms | 33.253 ms | 36.011 ms | 48.329 ms |
| Booking API (`POST /schedule`) | 5 successful temporary bookings | 39.922 ms | 56.492 ms | 52.789 ms | 59.005 ms |
| Health API (`GET /api/health`) | 10 requests | 0.619 ms | 0.664 ms | 0.722 ms | 1.192 ms |

Recovery of the 50 faulted bookings completed in **1,402.094 ms**: 20 bookings
were reallocated to available compatible chargers, 30 were moved to the waiting
queue, and 0 recovery actions failed.

The 100-request booking batch completed in **313.369 ms** with exactly **1
created booking and 99 HTTP 409 conflicts**. The executor was capped at eight
workers to keep the workload light for the 4 GB RAM environment. Thus this was
100 total requests with bounded concurrency, not 100 simultaneous workers.

## Interpretation and caveats

- Allocation timings include local SQL lookups for each candidate charger.
- Conflict scan timing reflects the seeded database plus the temporary 50-fault
  fixture.
- Recovery timing covers the actual recovery loop, audit writes, and queue
  fallback on this small local database.
- The development Flask test client omits browser, network, reverse-proxy, and
  production hosting overhead.
- These are single-machine project validation measurements, not service-level
  guarantees or a comparison against another application.
- The benchmark did not exhaustively test 100-worker concurrency or a larger
  production dataset.
