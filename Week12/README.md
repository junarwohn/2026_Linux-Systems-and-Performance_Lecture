# Week 12 — FTL과 eMMC 호스트 인터페이스

- [실습 실행 안내](Lab12/README.md) · [실습 보고서](Lab12/report.md)
- [과제 구현·실행 안내](Assignment12/FTL/README.md) · [과제 보고서](Assignment12/FTL/report.md)

`emmcsim` FTL(`/dev/nbd0`, `Linux 7.3.6-arch1-2`, `nbdkit 1.48.0`)에서 OP·TRIM과 WAF, DFTL CMT 크기와 read 지연, OTA 중 foreground GC와 `blktrace`(Q2D/D2C)를 측정했고, Assignment 12 Level 1(`gc.c`)·Level 2(`cachestore.c`)·Level 3(`maintpolicy.c`) 구현 및 검증(`l1_check`, `l2_check`, `l3_check` 모두 PASS)과 DFTL/정전 복구·Check-off 실험을 완료했다.
