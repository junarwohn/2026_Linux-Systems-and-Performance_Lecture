# Week 11 · eMMC 안에서 정해지는 I/O 시간

2 vCPU KVM 게스트에서 제공된 emmcsim, fio, ext4 및 bpftrace로 측정했다. 커널은 `7.3.6-arch1-1`이다. [README](README.md)에 재현 명령과 도구 버전이 있고, [사전 예측](logs/predictions.md)과 [상한 계산](logs/l1-predictions.csv)은 본 실험에 앞서 기록했다.

## Level 1 · die, plane, page, bus

4 KiB 읽기를 기준으로 명령 전송 1 µs, TLC read 120 µs, NAND 채널 전송 2.56 µs, HS400 반환 10.24 µs를 더하면 QD 1 장치 지연은 133.80 µs다. TS=4에서 535.20 µs가 된다. QD 32 상한은 die 수를 스케일된 tR로 나눈 값, NAND 채널의 4 KiB 전송 역수, host bus의 명령과 4 KiB 합산 시간의 역수 중 최솟값이다. 쓰기 상한에는 (dies × planes × page / tPROG)와 두 버스의 대역폭을 적용했다.

| 설정 | 예상 QD1 µs | QD1 IOPS | 장치 µs | fio µs | QD32 상한 | QD32 IOPS | die0 % | bus % | 쓰기 상한 MB/s | 쓰기 MB/s | logs/l1/ 접두사 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dies-1 | 535.20 | 1327/1643 | 535/535 | 692/586 | 2083 | 2083/2083 | 100.0/100.0 | 9.4/9.4 | 8.19 | 7.7/7.7 | run1-dies-1, run2-dies-1 |
| dies-2 | 535.20 | 1657/1650 | 535/535 | 586/586 | 4167 | 4069/4077 | 97.9/98.2 | 18.3/18.3 | 16.38 | 15.4/15.4 | run1-dies-2, run2-dies-2 |
| dies-4 | 535.20 | 1658/1594 | 535/535 | 586/602 | 8333 | 7885/7899 | 96.7/96.9 | 35.5/35.5 | 32.77 | 30.9/30.9 | run1-dies-4, run2-dies-4 |
| dies-6 | 535.20 | 1659/1647 | 535/535 | 586/586 | 12500 | 11442/11439 | 91.1/91.1 | 51.5/51.4 | 49.15 | 46.3/46.3 | run1-dies-6, run2-dies-6 |
| dies-8 | 535.20 | 1651/1660 | 535/535 | 586/586 | 16667 | 14571/14665 | 88.1/88.7 | 65.5/66.0 | 65.54 | 61.7/61.7 | run1-dies-8, run2-dies-8 |
| planes-1-page-4 | 133.80 | 4884/5847 | 133/133 | 185/161 | 16667 | 16307/16276 | 98.0/97.8 | 18.3/18.3 | 8.19 | 8.2/8.2 | run1-planes-1-page-4, run2-planes-1-page-4 |
| planes-1-page-8 | 133.80 | 5763/5827 | 133/133 | 161/161 | 16667 | 16295/16323 | 98.9/99.1 | 18.3/18.4 | 16.38 | 16.3/16.3 | run1-planes-1-page-8, run2-planes-1-page-8 |
| planes-1-page-16 | 133.80 | 4890/5843 | 133/133 | 185/161 | 16667 | 16351/16335 | 98.4/98.3 | 18.4/18.4 | 32.77 | 32.4/32.4 | run1-planes-1-page-16, run2-planes-1-page-16 |
| planes-2-page-4 | 133.80 | 5036/5607 | 133/133 | 181/163 | 16667 | 16296/16215 | 97.9/97.5 | 18.3/18.2 | 16.38 | 16.3/16.3 | run1-planes-2-page-4, run2-planes-2-page-4 |
| planes-2-page-8 | 133.80 | 5230/5580 | 133/133 | 175/167 | 16667 | 16373/16373 | 99.4/99.4 | 18.4/18.4 | 32.77 | 32.4/32.4 | run1-planes-2-page-8, run2-planes-2-page-8 |
| planes-2-page-16 | 133.80 | 4887/5385 | 133/133 | 185/171 | 16667 | 15817/16293 | 95.2/98.0 | 17.8/18.3 | 65.54 | 61.6/61.7 | run1-planes-2-page-16, run2-planes-2-page-16 |
| qlc-ddr52-1 | 192.94 | 3141/3574 | 192/192 | 285/257 | 6667 | 6657/6663 | 99.9/100.0 | 26.9/26.9 | 21.85 | 19.5/19.5 | run1-qlc-ddr52-1, run2-qlc-ddr52-1 |
| qlc-ddr52-2 | 192.94 | 4039/3831 | 192/192 | 232/241 | 13333 | 13080/13114 | 98.3/98.5 | 52.8/53.0 | 43.69 | 39.0/39.0 | run1-qlc-ddr52-2, run2-qlc-ddr52-2 |
| qlc-ddr52-4 | 192.94 | 3996/3711 | 192/192 | 234/249 | 24762 | 21521/21380 | 81.0/80.4 | 86.9/86.4 | 87.38 | 78.0/77.9 | run1-qlc-ddr52-4, run2-qlc-ddr52-4 |

표에서 `run1/run2` 순으로 값을 적었다. 장치 및 fio 열은 QD 1 p50이다. 원본은 `logs/l1/<접두사>-{qd1,qd32,write}.{json,raw}`와 [results.csv](logs/l1/results.csv)에 있다.

- TLC/HS400에서 1→8 dies는 QD32가 2,083→14,571 IOPS로 계속 올랐다. die0 busy는 100.0→88.1%, bus busy는 9.4→65.5%였다. 이 범위에서는 증가율이 낮아지기 시작했지만 bus가 포화된 지점은 관측되지 않았다. 8-die 상한 16,667 IOPS와 bus 상한 22,242 IOPS의 차이도 이에 맞는다. [1 die](logs/l1/run1-dies-1-qd32.raw), [8 dies](logs/l1/run1-dies-8-qd32.raw)
- QLC/DDR52 1→2→4 dies는 6,657→13,080→21,521 IOPS였다. 4 dies에서 bus busy가 86.9%까지 증가하면서 die0 busy는 98.3%에서 81.0%로 내려갔다. 이 조합에서 bus 상한 24,762 IOPS가 die 상한 26,667보다 작다. 같은 2-die/2-plane/16 KiB에서 TLC→QLC/DDR52는 장치 p50 133→192 µs, 순차 쓰기 61.6→39.0 MB/s였다. [TLC](logs/l1/run1-planes-2-page-16-qd1.raw), [QLC 2 dies](logs/l1/run1-qlc-ddr52-2-qd1.raw), [QLC 4 dies](logs/l1/run1-qlc-ddr52-4-qd32.raw)
- 쓰기는 1-plane 4 KiB에서 예측 8.19 MB/s와 실측 8.2 MB/s였다. 2-plane 16 KiB는 65.54 MB/s 상한 아래인 61.6 MB/s였다. 이 경우 64 MiB 쓰기에 NAND 채널 41.94 ms와 slot stall 누적 3.75초가 기록됐다. slot stall은 요청별 누적이고 fio 경과 시간과 직접 합산할 수 없다. [4 KiB write](logs/l1/run1-planes-1-page-4-write.raw), [16 KiB write](logs/l1/run1-planes-2-page-16-write.raw)
- 4-die TS=4의 fio clat p50은 586/602 µs, 장치 p50은 535/535 µs로 중앙값 간 차이는 51/67 µs였다. NBD, 게스트 스케줄링 등에 의한 submit·completion 병목이 충분히 크면 die 수를 늘려도 fio IOPS가 먼저 평평해져 과제의 장치 병목처럼 보일 수 있다. TS=4는 장치 시간을 확대했고, 이 실험에서 QD32의 die busy와 die 수에 따른 IOPS 증가를 함께 관측할 수 있었다. [fio run1](logs/l1/run1-dies-4-qd1.json), [fio run2](logs/l1/run2-dies-4-qd1.json), [장치 run1](logs/l1/run1-dies-4-qd1.raw)

eMMC의 host bus와 NAND 채널은 die들이 공유한다. 같은 bus에서 명령과 반환 전송이 맞물리므로 die를 늘려 읽기 내부 시간을 겹쳐도 bus 최대 작업률은 일정하다. 여러 독립 NAND 채널을 가진 SSD는 채널당 전송을 동시에 진행할 수 있다. 이론적으로 TLC/HS400에서 교차점은 약 10.68 dies이고 QLC/DDR52에서는 약 3.71 dies다.

쓰기에서는 page가 크고 plane이 두 개일수록 한 program이 더 많은 데이터를 처리한다. 실제 slot은 NAND 채널로 페이지가 빠져나갈 때 비고, 다음 페이지의 채널 전송은 대상 die의 이전 program 종료 시각을 기다릴 수 있다. 페이지를 4 KiB에서 16 KiB로 키우면 4 KiB 요청 하나만 담긴 page를 FLUSH할 때 최대 12 KiB가 padding이 된다. `buffer_kb=16`은 이 조합에서 4, 2, 1 슬롯을 제공하는 점도 비교에 영향을 준다.

동일 구조의 SLC/TLC/QLC 계산에 사용한 `tR`은 25/120/150 µs, `tPROG`는 200/1,000/1,500 µs다. SLC에서 QLC로 갈 때 읽기 시간이 6배, program 시간이 7.5배로 늘어난다. 같은 HS400에서의 SLC QD 1 추정치는 38.80 µs이며 2-die, 2-plane, 16 KiB의 쓰기 상한은 327.68 MB/s다. 실제 end-to-end 비교에는 DDR52 전송과 host overhead도 들어간다.

## Level 2 · 내구성과 NAND 비용

정책은 200 B 로그를 순서대로 RAM에 모으고 다음 줄이 들어갈 공간이 부족하거나 가장 오래된 줄이 100 ms에 도달하거나 오류 줄이 들어오면 기록하고 sync한다. 정상 처리 경로에서 한 배치는 한 번의 `write()`로 내려가고, short write가 발생하면 나머지만 기록한다. `lp_durable_seq()`는 sync 성공 이후 갱신한다. 새 파일을 만든 뒤 파일과 부모 디렉터리를 모두 sync하므로 재시작 후 경로를 찾아갈 수 있다. 치명적인 I/O 오류가 발생한 배치는 일부가 기록됐을 수 있어 재전송을 막고 오류를 호출자에게 전달한다. [Linux fsync(2)](https://man7.org/linux/man-pages/man2/fsync.2.html)

4,000 lines/s에서 오류 간격 100줄은 약 25 ms다. 64 KiB의 수용량 327줄 및 최대 100 ms보다 오류 경계가 먼저 적용될 것으로 예측했다. app이 생성한 줄당 200 B를 기준으로, `host - 200`은 파일시스템이 늘린 트래픽이고 `padding`은 장치가 채운 바이트다.

| 실험 | host B/줄 | NAND B/줄 | padding B/줄 | sync | FLUSH | FUA | logs/l2/ 접두사 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| run1-line | 17174.5 | 33587.2 | 16412.7 | 1000 | 1000 | 1000 | run1-line |
| run2-line | 17174.5 | 33587.2 | 16412.7 | 1000 | 1000 | 1000 | run2-line |
| run1-mine | 448.7 | 657.8 | 209.1 | 201 | 201 | 201 | run1-mine |
| run2-mine | 448.7 | 657.8 | 209.1 | 201 | 201 | 201 | run2-mine |
| run1-mine-fdatasync | 448.7 | 657.8 | 209.1 | 201 | 201 | 201 | run1-mine-fdatasync |
| run2-mine-fdatasync | 448.7 | 657.8 | 209.1 | 201 | 201 | 201 | run2-mine-fdatasync |
| run1-k1 | 17183.0 | 33590.0 | 16407.0 | 8192 | 8194 | 8200 | run1-k1 |
| run2-k1 | 17182.5 | 33590.0 | 16407.5 | 8192 | 8194 | 8200 | run2-k1 |
| run1-k4 | 4887.0 | 8998.0 | 4111.0 | 2048 | 2049 | 2049 | run1-k4 |
| run2-k4 | 4885.0 | 8998.0 | 4113.0 | 2048 | 2049 | 2049 | run2-k4 |
| run1-k16 | 1813.5 | 2850.0 | 1036.5 | 512 | 512 | 512 | run1-k16 |
| run2-k16 | 1815.5 | 2850.0 | 1034.5 | 512 | 512 | 512 | run2-k16 |
| run1-k64 | 640.5 | 1018.0 | 377.5 | 128 | 128 | 128 | run1-k64 |
| run2-k64 | 639.0 | 1014.0 | 375.0 | 128 | 128 | 128 | run2-k64 |
| run1-k256 | 290.0 | 386.0 | 96.0 | 32 | 32 | 32 | run1-k256 |
| run2-k256 | 290.0 | 386.0 | 96.0 | 32 | 32 | 32 | run2-k256 |

OLS NAND B per sync = 39230.88 + 243.01 * k

| delay s | timer sync/100줄 | error sync/100줄 | NAND B/s | 수명 년 |
| --- | --- | --- | --- | --- |
| 1 | 99 | 1 | 39473.9 | 12.8 |
| 10 | 9 | 1 | 4166.1 | 121.7 |
| 60 | 1 | 1 | 1027.6 | 493.4 |
| 300 | 0 | 1 | 635.3 | 798.0 |

L2 원본은 `logs/l2/<접두사>-blkio.txt`와 `-stat.raw`에 있다. logger의 정책 모드 출력은 마지막 close가 실제로 추가 sync를 했는지에 관계없이 종료 시 1을 더한다. 그래서 물리 요청을 비교할 때는 `host_flushes`와 bpftrace의 `FF`, `WFSM`을 함께 사용했다. 초기 파일 및 디렉터리 sync와 측정 종료 시점의 ext4 동작도 물리 요청 수에 포함될 수 있다.

line→policy에서 32,929 B/줄을 줄였다. host에 제출된 쓰기는 17,174.5→448.7 B/줄로 16,725.8 B/줄 감소했고, padding은 16,412.7→209.1 B/줄로 16,203.6 B/줄 감소했다. bpftrace에서 line의 `WSM+WFSM`은 줄당 12,886 B, policy는 208 B였다. 이 두 분류에 journal·메타데이터 쓰기가 포함된다. `WS`는 4,289→241 B/줄, `FF`는 1.000→0.01005회/줄로 감소했다. 둘 사이 배치 크기와 sync 빈도가 ext4의 블록 재기록 및 NAND 페이지 padding을 함께 줄였다. [line trace](logs/l2/run1-line-blkio.txt), [policy trace](logs/l2/run1-mine-blkio.txt), [line 장치 통계](logs/l2/run1-line-stat.raw), [policy 장치 통계](logs/l2/run1-mine-stat.raw)

`fsync`와 `fdatasync`는 두 번 모두 줄당 host 448.7 B, NAND 657.8 B였고 FF/WFSM이 각각 201회였다. 오류 줄 앞의 100줄 배치와 append의 metadata 요구가 이어져 fdatasync의 이득이 관측되지 않았다. [fdatasync trace](logs/l2/run1-mine-fdatasync-blkio.txt), [fdatasync 장치 통계](logs/l2/run1-mine-fdatasync-stat.raw)

| 전원 차단 | 생성 | 내구성 확인 및 복구 | 손실/한도 | 검사 원본 |
| --- | --- | --- | --- | --- |
| 1 | 325 | 305 | 20/90 PASS | [check-pc1](logs/l2/check-pc1.txt) |
| 2 | 398 | 377 | 21/90 PASS | [check-pc2](logs/l2/check-pc2.txt) |
| 3 | 370 | 349 | 21/90 PASS | [check-pc3](logs/l2/check-pc3.txt) |

200 lines/s에서 100 ms는 약 20줄이고 64 KiB는 약 327줄이다. 앱의 1 ms tick 간격, sync 도중 생성 여부와 ack 파일 반영 시점이 경계 줄 수에 영향을 줄 수 있다. 검사 한도는 `2 × min(20, 327) + 50 = 90`줄이다. [l2_check](logs/l2-check.txt)

오래된 로그가 아직 RAM에 있을 때 전원이 끊기면 그 뒤의 줄은 사라질 수 있다. durable seq를 앞서 올리면 ack 파일이 실제 NAND 상태를 앞서서 손실 검사가 실패한다. 예를 들어 TV가 OTA 부팅 전환을 실패하거나 watchdog 재시작을 앞둔 경우에는 직전 상태와 오류 줄이 다음 부팅의 원인 분석에 필요하다.

append 로그에서 `fdatasync()`도 증가한 `st_size`를 복구할 수 있어야 한다. 예를 들어 고정 크기의 파일을 먼저 할당하고 초기화한 후 기존 슬롯에 `pwrite()`하면 크기 증가와 일부 extent 할당을 줄일 수 있다. 복구 시 유효한 슬롯은 seq와 checksum으로 판별하고 파일과 디렉터리 초기화의 sync를 완료한다. [Linux fsync(2)](https://man7.org/linux/man-pages/man2/fsync.2.html)

수명식은 16 GB × 1,000 P/E = 16 TB를 로그 트래픽에 나눈 결과다. 표의 최소제곱 근사는 두 반복의 NAND B/sync를 k별로 평균했다. 측정값 자체는 ext4 블록과 NAND 페이지 단위로 증가하고, 작은 k의 오차가 특히 크다. 100줄마다 오류 sync가 한 번 있고, `D`초마다 타이머로 추가 sync하므로 1 Hz에서 100줄당 타이머 sync는 `floor(99/D)`번이다. 이 모델은 장기 GC, wear leveling의 불균등, retention refresh, 실사용 데이터 쓰기 및 여유 공간 변화의 비용을 생략한다. Week 12에는 정상 상태가 된 장치에서 GC 이동량과 write amplification을 점유율별로 재측정해야 한다.

## Level 3 · OTA와 UI 경쟁

기본은 O_DIRECT 1 MiB chunk, 나머지는 동일한 200회 4 KiB QD 1 읽기, 500 ms 주기, 256 MiB OTA이다. TS=4에서 NAND read/program은 0.48/4 ms이며, 마지막 `fsync()`까지를 OTA 완료 시간으로 삼았다. `op_wait()`는 rate 기한과 quiet 기한을 같이 확인한다. 만료까지 약 1 ms 간격으로 완료 카운터를 갱신해 새 read가 보이면 quiet window를 연장한다. quiet로 인해 추가된 시간만 `paused_ns`에 반영한다.

| 실험 | OTA s | burst p50/p90/max ms | dev p99 µs | suspend | redo ms | UI 대기 s | burst별 최대 read의 중앙값 µs | logs/l3/ 접두사 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| run1-base | 18.08 | 726.9/761.0/770.4 | 4576 | 0 | 0.0 | 0 | 5024 | run1-base |
| run2-base | 18.30 | 739.4/778.4/810.5 | 4632 | 0 | 0.0 | 0 | 5229 | run2-base |
| run1-rate | 18.74 | 712.3/750.0/793.8 | 4616 | 0 | 0.0 | 0.00 | 5185 | run1-rate |
| run2-rate | 18.34 | 749.2/796.7/808.0 | 4629 | 0 | 0.0 | 0.00 | 5663 | run2-rate |
| run1-quiet | 25.98 | 142.3/149.2/152.2 | 3727 | 0 | 0.0 | 8.01 | 4499 | run1-quiet |
| run2-quiet | 25.80 | 133.2/150.6/250.8 | 3712 | 0 | 0.0 | 7.88 | 4505 | run2-quiet |
| run1-ips | 19.48 | 167.6/184.8/197.3 | 845 | 7456 | 0.0 | 0 | 3485 | run1-ips |
| run2-ips | 19.57 | 144.2/146.4/147.3 | 817 | 7553 | 0.0 | 0 | 1996 | run2-ips |
| run1-ipc | 19.99 | 136.5/144.0/146.8 | 769 | 7990 | 681.2 | 0 | 2209 | run1-ipc |
| run2-ipc | 20.15 | 129.6/130.8/131.8 | 776 | 8192 | 839.2 | 0 | 1752 | run2-ipc |
| run1-buffered | 17.79 | 1463.1/7300.1/7300.1 | 4484 | 0 | 0.0 | 0 | 499510 | run1-buffered |
| run2-buffered | 17.97 | 772.2/6814.7/7451.4 | 4592 | 0 | 0.0 | 0 | 4944 | run2-buffered |
| run1-quiet-64-10 | 24.22 | 128.9/133.6/137.6 | 2801 | 0 | 0.0 | 6.61 | 4490 | run1-quiet-64-10 |
| run2-quiet-64-10 | 24.96 | 128.2/131.0/136.4 | 2045 | 0 | 0.0 | 6.73 | 4479 | run2-quiet-64-10 |
| run1-quiet-256-40 | 27.24 | 137.8/152.5/161.7 | 4191 | 0 | 0.0 | 9.23 | 4523 | run1-quiet-256-40 |
| run2-quiet-256-40 | 26.98 | 138.0/146.2/149.1 | 4246 | 0 | 0.0 | 8.99 | 4546 | run2-quiet-256-40 |

| chunk KiB/quiet ms | burst 수 | 첫 read p50 µs | p90 µs | 최대 µs | logs/ |
| --- | --- | --- | --- | --- | --- |
| 64-10 | 52 | 2050 | 4221 | 4556 | l3-first-64-10.txt |
| 128-10 | 51 | 2435 | 4570 | 4890 | l3-first-128-10.txt |
| 128-20 | 52 | 2582 | 4083 | 4638 | l3-first-128-20.txt |
| 256-40 | 55 | 2971 | 4549 | 4790 | l3-first-256-40.txt |

`max_read_us`는 각 burst의 200개 read 중 최댓값이다. 첫 read 자체는 별도 bpftrace에서 `uiburst`의 4 KiB `pread64()` 중 1, 201, 401번째와 같은 호출을 골라 관측했다. 계측 결과는 `logs/l3-first-*.txt`에 있고, 정책 비교에는 계측 없이 실행한 결과를 사용했다.

quiet 10 ms로 고정하고 chunk를 64→128 KiB로 늘리면 첫 read p50이 2,051→2,435 µs, p90이 4,221→4,570 µs였다. 128 KiB를 유지하고 quiet를 10→20 ms로 늘리면 UI 대기가 6.78→7.41초로 늘었지만 첫 read p90은 4,570→4,083 µs였다. quiet는 첫 read가 이미 진행 중인 program의 어느 시점에 도착하는지 보장할 수 없다. 첫 read의 지연은 경쟁을 만날 확률과 남은 program 시간에 따라 분포한다. [64/10 첫 read](logs/l3-first-64-10.txt), [128/10 첫 read](logs/l3-first-128-10.txt), [128/20 첫 read](logs/l3-first-128-20.txt)

30 MiB/s 제한은 기본 OTA의 실측 약 14 MiB/s보다 높았다. 첫 반복의 burst p90은 base 761.0 ms와 rate 750.0 ms였고, 반복 사이에도 그 정도 차이가 났다. 8 MiB/s로 낮추면 chunk 간격이 125 ms로 늘어 p90은 315.5 ms, OTA는 32.10초였다. 그때 장치 read p99는 4,550 µs였다. 4 ms program을 만나는 빈도는 감소해도 이미 진행 중인 program이 한 read를 지연시키는 상한은 크게 바뀌지 않았다. [base](logs/l3-run1-base.txt), [rate 30](logs/l3-run1-rate.txt), [rate 8](logs/checkoff-rate8.txt)

64 KiB/10 ms를 최종 설정으로 골랐다. 작은 chunk는 한 호출이 밀어 넣는 program 수를 낮추고, 10 ms는 실험에서 burst 내의 연속 read 사이를 묶기에 충분했다. 공식 검사에서 burst p90은 790.6→146.9 ms, OTA는 18.71→25.27초, device read p99는 4,649→2,207 µs였다. 128 KiB/20 ms도 통과했으며, 256 KiB/40 ms의 첫 반복은 OTA가 27.24초이고 UI 대기가 9.23초로 더 길었다. 지나치게 짧은 quiet가 read 사이에 풀리면 새 쓰기가 버스트 중간에 진입하고, 지나치게 긴 quiet는 UI가 떠난 뒤에도 다음 chunk를 막는다. [64/10 검사](logs/l3-check-ts4-64-10.txt), [128/20 검사](logs/l3-check-ts4-128-20.txt), [256/40](logs/l3-run1-quiet-256-40.txt)

![128 KiB·20 ms에서 burst가 시작될 때의 die timeline](logs/figures/quiet-timeline.png)

첫 반복의 128 KiB/20 ms trace에서 마지막 쓰기 요청은 505.60 ms에 들어왔고 다음 burst 첫 read는 510.26 ms에 들어왔다. die 1의 이미 예약된 program이 끝난 513.19 ms에 그 read가 시작했다. 마지막 유입 chunk의 잔여 program은 약 517.85 ms에 끝났고, 이어지는 read는 0.48 ms NAND read 구간 위주로 진행됐다. chunk가 크면 첫 read가 반환되기 전까지 쌓인 동시 요청과 program이 더 많을 수 있다. [타임라인 원본](logs/l3/run1-quiet-trace.csv), [burst 원본](logs/l3/run1-quiet-bursts.csv)

프로그램을 suspend할 수 있는 장치에서는 UI read가 들어오는 순간이 중요하다. IPS는 다음 ISPP 경계에서 양보한다. IPC는 즉시 양보한 뒤 진행 중이던 phase 일부를 다시 실행할 수 있다. host quiet는 이미 들어간 프로그램을 중단할 수 없지만 다음 chunk의 유입을 줄인다. 장치를 선택할 수 없는 webOS에서는 작은 O_DIRECT chunk와 UI idle gate부터 적용하고, 장치를 선택할 수 있다면 suspend 지원과 replay 비용을 실제 UI와 OTA 워크로드에서 함께 확인할 수 있다.

첫 반복에서 IPS/IPC burst p90은 184.8/144.0 ms, device read p99는 845/769 µs였다. IPS는 redo가 없었고, IPC의 두 die 합계는 약 681 ms였다. OTA 시간은 19.48/19.99초로, host quiet의 25.98초보다 짧았다. [IPS](logs/l3-run1-ips.txt), [IPC](logs/l3-run1-ipc.txt), [host quiet](logs/l3-run1-quiet.txt)

Buffered OTA에서는 `write()`가 dirty page를 만든다. writeback이 뒤이어 큰 I/O를 보내므로 앱의 write 호출 종료 시각과 장치 write 종료 시각은 다르다. buffered 설치기는 별도 cgroup의 `io.max`에서 디바이스의 `wbps`를 제한해 이미 쌓인 dirty page의 writeback에도 속도 제한을 걸 수 있다. ext4의 writeback attribution 조건이 맞아야 하고, 이미 제출된 I/O는 계속 진행된다. `fsync()`는 완료 내구성을 보장하는 경계로 사용한다. [Linux cgroup v2 I/O controller](https://cdn.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html#io)

Buffered 첫 반복의 앱 write 호출은 0.10초 만에 끝났다. 최종 fsync는 추가로 17.69초를 기다렸다. 장치 trace의 마지막 `host_write` 완료는 stats reset 뒤 17.80초였다. UI가 시작한 뒤 첫 burst는 7.30초, 8.76초에 시작한 세 번째 burst는 6.34초였다. 마지막 burst는 0.54초로 줄어, 쓰기 대기열이 차는 구간과 비는 구간이 구분됐다. [OTA](logs/l3/run1-buffered-ota.txt), [burst](logs/l3/run1-buffered-bursts.csv), [장치 trace](logs/l3/run1-buffered-trace.csv)

## Reliability · 보존 중 느려지는 읽기

기본 설정에서 첫 read는 명령 1 µs, NAND 120 µs, 채널 2.56 µs, host bus 10.24 µs를 합쳐 133.80 µs다. retry가 추가 NAND read를 한 번 더 수행하면 253.80 µs다. 오래된 데이터에만 30%의 retry가 걸린다는 모델 예측을 같은 256 MiB 범위에서 재기록 전후로 확인했다.

| 실험 | read | retry | p50 µs | p99 µs | 장치 trace 최빈값 µs (횟수) | logs/ 접두사 |
| --- | --- | --- | --- | --- | --- | --- |
| rel-run1-old | 21951 | 6493 | 133 | 253 | 133.8 (15377), 253.8 (6452) | rel-run1-old |
| rel-run1-new | 19731 | 0 | 133 | 133 | 133.8 (19622), 133.7 (64) | rel-run1-new |
| rel-run2-old | 18735 | 5532 | 133 | 253 | 133.8 (13102), 253.8 (5490) | rel-run2-old |
| rel-run2-new | 26894 | 0 | 133 | 133 | 133.8 (26736), 133.9 (84) | rel-run2-new |

실제 NAND는 오래 저장할수록 문턱 전압 분포가 변해 기본 reference에서 ECC가 실패할 수 있다. reference를 바꿔 재독하면 읽을 수 있는 경우가 생긴다. 새로운 페이지에 데이터를 program하면 해당 분포가 다시 형성된다. 모델은 온도와 P/E에 따른 retention 변화, 수차례 reference 조정, soft-decision ECC, read disturb, refresh 시의 GC를 생략한다.

오랜 기간 그대로인 부트로더와 rootfs가 여러 retry를 요구하면 초기 부팅과 첫 앱 로드의 tail latency가 길어진다. 부팅 이미지를 검사해 주기적으로 다른 블록에 다시 쓰면, 크기 (S)와 주기 (T)에 대해 수명식 분모에 대략 (S/T × WAF)를 더한다. 작은 핵심 이미지를 enhanced pSLC 영역에 배치하면 저장 전압 여유를 확보할 수 있다. 대신 pSLC에 할당한 물리 용량만큼 사용자 데이터 영역이 줄어들어 주 로그의 P/E 예산 또는 OP가 줄 수 있으므로 각 영역의 수명 예산을 따로 계산한다. [Week 11 강의 Study Guide](../../Lecture/LGE_Lecture_Week11%28Inside_Flash_Storage%29-Study_Guide.pdf)

## Check-off

| 변경 | 측정과 해석 | 원본 |
| --- | --- | --- |
| 4 dies에서 QD 4 | 4,746 IOPS, QD 32의 7,885 IOPS보다 낮았다. 무경합 가정보다 낮고 장치 p99는 1,525 µs였다. 적은 in-flight 요청이 같은 die에 겹치면 다른 die의 빈 시간을 채우기 어렵다. | [fio](logs/checkoff-qd4-fio.json), [장치](logs/checkoff-qd4-stat.raw) |
| 4 KiB page에서 line sync | NAND 33,587→17,179 B/줄, padding 16,413→0 B/줄이었다. ext4는 비슷한 host bytes를 보냈으나 페이지 절반 이상을 비워 쓰는 비용이 사라졌다. | [page4](logs/checkoff-page4.txt), [기준](logs/l2-run1-line.txt) |
| delay 100→1,000 ms | 200 lines/s, 오류 없음에서 NAND 2,512→492 B/줄, FLUSH 31→4였다. 긴 delay의 전원 차단에서 200줄을 잃었고 ack 200줄은 모두 복구됐다. | [100 ms](logs/checkoff-cost-100.txt), [1,000 ms](logs/checkoff-cost-1000.txt), [전원 차단](logs/checkoff-long-delay.txt) |
| 128 KiB에서 quiet 20→0 ms | burst p90 149.2→737.0 ms, OTA 25.98→18.21초였다. 각 chunk의 크기는 동일했다. | [quiet 20](logs/l3-run1-quiet.txt), [quiet 0](logs/checkoff-quiet-off.txt) |
| IPC에서 suspend_max=1 | 무제한의 device read p99 769 µs가 4,407 µs로 증가했다. OTA는 19.99→18.92초, redo 합계는 681→343 ms였다. | [무제한](logs/l3-run1-ipc.txt), [suspend 1회](logs/checkoff-ipc-one.txt) |

## AI 사용

AI로 실험 실행기와 C 정책 초안을 작성했다. 초기 sweep은 제공 스크립트가 추가한 CSV 헤더 공백을 그대로 두었다. 실제 파일을 검사기의 `DictReader` 사용과 대조한 뒤 sweep에서 정규 헤더를 생성하도록 고쳤다. 명세의 `max_read_us`를 첫 read로 해석하려던 시도도 `uiburst.c`에서 전체 burst의 최댓값임을 확인한 뒤 별도 syscall trace로 교체했다.
