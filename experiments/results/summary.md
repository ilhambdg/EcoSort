| skenario | cpu_limit | mem_limit | threads | mode | request | gagal | gagal_pct | rps | p50_ms | p95_ms | p99_ms | cpu_puncak_m | mem_puncak_mi | throttled_pct | restart | oomkilled | replika_maks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu-250m | 250m | 512Mi | default | fixed | 373 | 323 | 86.6 | 3.11 | 1100 | 30000 | 30000 | 250 | 233 |  | 3 | ya | 1 |
| cpu-250m-t1 | 250m | 512Mi | 1 | fixed | 386 | 335 | 86.8 | 3.23 | 1100 | 30000 | 30000 | 251 | 275 |  | 3 | ya | 1 |
| cpu-500m | 500m | 512Mi | default | fixed | 360 | 315 | 87.5 | 3.01 | 1100 | 30000 | 30000 | 181 | 275 |  | 3 | ya | 1 |
| cpu-500m-t1 | 500m | 512Mi | 1 | fixed | 388 | 305 | 78.6 | 3.24 | 1100 | 30000 | 31000 | 219 | 399 |  | 3 | ya | 1 |
| cpu-1000m | 1000m | 512Mi | default | fixed | 481 | 309 | 64.2 | 4.01 | 110 | 30000 | 30950 | 102 | 386 |  | 3 | ya | 1 |
| mem-1Gi | 1000m | 1Gi | default | fixed | 423 | 401 | 94.8 | 3.53 | 2100 | 30000 | 32000 | 226 | 275 |  | 3 | ya | 1 |
| mem-512Mi | 1000m | 512Mi | default | fixed | 360 | 359 | 99.7 | 3 | 3000 | 31000 | 32000 | 3 | 275 |  | 3 | ya | 1 |
| coba | 500m | 512Mi | default | fixed | 56 | 12 | 21.4 | 1.95 | 1100 | 5600 | 6150 | 4 | 23 | 93.3 | 1 | ya | 1 |
| s3-hpa-1-4pod | 500m | 512Mi | default | hpa | 1447 | 1202 | 83.1 | 4.83 | 1100 | 30000 | 30000 | 381 | 275 |  | 21 | ya | 2 |
| s3-tetap-1pod | 500m | 512Mi | default | fixed | 1039 | 966 | 93 | 3.47 | 3100 | 30000 | 31000 | 248 | 275 |  | 5 | ya | 1 |
