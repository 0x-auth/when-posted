# Per-case results

Same 20 cases, same model and seed. ✓ = correct. Columns per version: answer (truncated), tool calls / parse failures.

| case | expected | v1 | v2 | v3 |
|---|---|---|---|---|
| c01 | 2025-10-31T17:02:41 | ✗ The message was not sent. (1t/0p) | ✗ (no answer) (3t/1p) | ✓ 2025-10-31T17:02:41.842119+00:00 (1t/0p) |
| c02 | 2024-12-12T14:05:45 | ✗ 2029-09-25T16:44:05.000Z (0t/0p) | ✗ 2024-01-01 00:00:02 (0t/0p) | ✓ 2024-12-12T14:05:45.000200+00:00 (1t/0p) |
| c03 | 2023-08-21T14:36:07 | ✗ 2023-08-10 14:21:20 UTC (0t/0p) | ✗ The message went up on August 21, 2023 (1t/1p) | ✓ 2023-08-21T14:36:07.336000+00:00 (1t/0p) |
| c04 | 2022-10-28T03:49:11 | ✓ 2022-10-28T03:49:11.734000+00:00 (1t/0p) | ✓ 2022-10-28T03:49:11.734000+00:00 (2t/1p) | ✓ 2022-10-28T03:49:11.734000+00:00 (1t/0p) |
| c05 | no_time | ✗ The message was not tweeted. (1t/0p) | ✗ (no answer) (2t/2p) | ✓ no_time (1t/0p) |
| c06 | 2016-04-30T11:18:25 | ✓ 2016-04-30T11:18:25.796000+00:00 (1t/0p) | ✓ The message was sent on 2016-04-30T11: (1t/1p) | ✓ 2016-04-30T11:18:25.796000+00:00 (1t/0p) |
| c07 | 2023-12-03T17:26:23 | ✓ 2023-12-03T17:26:23.688000+00:00 (1t/1p) | ✓ 2023-12-03T17:26:23.688000+00:00 (2t/1p) | ✓ 2023-12-03T17:26:23.688000+00:00 (1t/0p) |
| c08 | 2020-07-20T15:19:56 | ✗ 2020-02-14T16:41:15.000Z (0t/0p) | ✗ 2022-03-15T14:23:45.123Z (0t/0p) | ✓ 2020-07-20T15:19:56.027000+00:00 (1t/0p) |
| c09 | 2023-11-30T07:38:30 | ✓ 2023-11-30T07:38:30.604000+00:00 (1t/0p) | ✗ The ID carries no time. (1t/1p) | ✓ 2023-11-30T07:38:30.604000+00:00 (1t/0p) |
| c10 | no_time | ✗ The message was not posted. (1t/0p) | ✓ The ID carries no time. (2t/1p) | ✓ no_time (1t/0p) |
| c11 | no_time | ✗ The ticket id provided does not have a (1t/0p) | ✗ (no answer) (2t/2p) | ✓ no_time (1t/0p) |
| c12 | 2024-04-30T00:01:31 | ✓ 2024-04-30T00:01:31.930000+00:00 (1t/0p) | ✗ The ID was generated on April 30, 2024 (2t/1p) | ✓ 2024-04-30T00:01:31.930000+00:00 (1t/0p) |
| c13 | 2023-12-08T01:46:40 | ✗ The message was not posted on a Slack  (1t/0p) | ✓ The message was sent on 2023-12-08T01: (1t/1p) | ✓ 2023-12-08T01:46:40.123456+00:00 (1t/0p) |
| c14 | 2024-06-10T03:00:17 | ✗ The message was not posted. (1t/0p) | ✗ The post was posted on June 10, 2024,  (1t/1p) | ✓ 2024-06-10T03:00:17.039000+00:00 (1t/0p) |
| c15 | 2022-07-22T11:22:59 | ✗ The message was posted on 2022-01-01. (1t/0p) | ✓ 2022-07-22T11:22:59.101000+00:00 (1t/0p) | ✓ 2022-07-22T11:22:59.101000+00:00 (1t/0p) |
| c16 | 2024-06-10T02:35:18 | ✗ 2020-01-01T00:00:00Z (0t/0p) | ✗ The message went out on June 10, 2024, (1t/1p) | ✓ 2024-06-10T02:35:18.400000+00:00 (1t/0p) |
| c17 | no_time | ✗ 2020-01-01T00:00:00Z (0t/0p) | ✓ The ID carries no time. (2t/1p) | ✓ no_time (1t/0p) |
| c18 | 2021-01-01T00:00:00 | ✗ 2021 (1t/0p) | ✗ no_time (1t/1p) | ✓ 2021-01-01T00:00:00.000100+00:00 (1t/0p) |
| c19 | 2020-03-02T19:54:56 | ✗ 2020-01-01T00:00:00Z (0t/0p) | ✗ The ID carries no time. (1t/1p) | ✓ 2020-03-02T19:54:56.824000+00:00 (1t/0p) |
| c20 | no_time | ✗ The message was posted on an unknown d (1t/0p) | ✓ The ID carries no time. (2t/1p) | ✓ no_time (1t/0p) |
