| mode | expected | counted | duplicates | lost | revenue diff (pennies) | exact | recovery after SIGKILL | max lag | end-to-end events/s |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| exactly-once | 369690 | 369690 | 0 | 0 | 0 | true | 5.7 s | 30738 | 14787 |
| autocommit | 369690 | 404466 | 34776 | 0 | 1745280230 | false | 6.2 s | 31863 | 14787 |
