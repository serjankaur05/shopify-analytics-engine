| mode | expected | counted | duplicates | lost | revenue diff (pennies) | exact | recovery after SIGKILL | max lag | end-to-end events/s |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| exactly-once | 369690 | 369690 | 0 | 0 | 0 | true | 0.0 s | 324492 | 77812 |
| autocommit | 369690 | 369690 | 0 | 0 | 0 | true | 0.0 s | 331942 | 73919 |
