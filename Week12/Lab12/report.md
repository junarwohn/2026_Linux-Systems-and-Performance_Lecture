# Week 12 실습 보고서 · FTL의 GC, 매핑 캐시, TRIM 측정

## 실행 환경

- 커널: `Linux 7.3.6-arch1-2` (x86_64)
- 도구: `nbdkit 1.48.0`, `nbd-client 3.27.1`, `fio 3.43`, `blktrace 1.3.0` (`blkparse`, `btt`), `python-matplotlib 3.11.2`
- 자원: `nproc = 18`, `MemAvailable = 7568 MB`, `/dev/nbd0` 및 `/sys/kernel/debug/block` 정상
- 환경 점검 원본: [check_env.txt](logs/check_env.txt) (모든 항목 `OK`)

---

## 0. 실습 준비 (`lab.sh 0`)

기본 설정([lab0-conf.txt](logs/lab0-conf.txt))은 노출 용량 512 MB(128 block × 4 MB), `op_pct=7`(spare 9 block, 총 137 block), `gc_low=2`, `gc_high=8`, `gc_policy=greedy`, `cmt_kb=0`, `time_scale=0`이다.

| 단계 | WAF | foreground victim | 평균 u | free block | `bkops_status` | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- |
| 순차 기록 512 MB 후 | 1.00 | 0 | 0.000 | 9 | — | [lab0-after-fill.txt](logs/lab0-after-fill.txt) |
| random 4 KB 512 MB 덮어쓰기 후 | 5.54 | 1,284 | 0.906 | 2 | 3 | [lab0-stat.txt](logs/lab0-stat.txt) |

- 순차 기록 직후에는 노출 128 block을 정확히 한 번씩 채웠으므로 GC가 0회이고 spare 9 block이 그대로 free 상태로 남는다.
- 이어서 512 MB를 4 KB 랜덤 덮어쓰기하면 `free_blocks`가 `gc_low=2`에 도달할 때마다 foreground GC가 실행되어 누적 1,284개의 victim(평균 `u = 0.906`)을 정리하며, `bkops_status=3`(긴급) 상태가 된다. 블록별 분포는 [lab0-blocks.png](logs/lab0-blocks.png)([lab0-blocks.csv](logs/lab0-blocks.csv))에 저장했다.

---

## 1. 실습 1 · OP와 TRIM에 따른 WAF 변화

### 1-1. OP 7, 15, 28, 50% (`lab.sh 1a`)

**사전 예측**: `emmcsim`은 `gc_low=2`만큼 free pool을 상시 유보하고 열려 있는 쓰기 스트림(`S_HOST`, `S_GC`)도 블록을 점유하므로, full 데이터 블록들이 실제로 나눠 쓰는 유효 여유 공간이 명목 OP보다 작다. 따라서 측정 WAF는 강의자료의 단순 시뮬레이터 값(7.3, 3.5, 2.0, 1.3)보다 모두 크고, 정상 상태에서는 `1 / (1 - u)`와 거의 일치할 것으로 예측했다.

| OP | 전체 (spare) block | 예측 경향 | 실측 WAF | victim u | `1 ÷ (1 − u)` | 강의자료 값 | foreground GC | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 7% | 137 (9) | > 7.3 (~10.5) | **10.48** | 0.905 | 10.48 | 7.3 | 1,342 | [lab1a-op7.raw](logs/lab1a-op7.raw) |
| 15% | 147 (19) | > 3.5 (~4.6) | **4.58** | 0.781 | 4.58 | 3.5 | 586 | [lab1a-op15.raw](logs/lab1a-op15.raw) |
| 28% | 164 (36) | > 2.0 (~2.6) | **2.61** | 0.617 | 2.61 | 2.0 | 334 | [lab1a-op28.raw](logs/lab1a-op28.raw) |
| 50% | 192 (64) | > 1.3 (~1.75) | **1.75** | 0.429 | 1.75 | 1.3 | 224 | [lab1a-op50.raw](logs/lab1a-op50.raw) |

요약표 원본: [lab1a-summary.txt](logs/lab1a-summary.txt)

### 1-2. 파일 삭제 후 `fstrim` 유무 (`lab.sh 1b`)

**사전 예측**: `rm`은 ext4 메타데이터에서만 파일을 제거할 뿐 eMMC로 TRIM/DISCARD를 보내지 않으므로, `fstrim`을 생략하면 삭제된 5개 파일(240 MB)이 장치에 valid로 남아 victim `u`와 WAF가 크게 높아질 것이다.

| 조건 | 삭제 후 `valid_units` (용량) | `fstrim` 전달량 (`units_trimmed`) | 실측 WAF | victim u | `1 ÷ (1 − u)` | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- |
| `fstrim` 없음 | 116,848 (456.4 MB) | — (0) | **1.92** | 0.482 | 1.93 | [lab1b-trim-no.raw](logs/lab1b-trim-no.raw) |
| `fstrim` 실행 | 55,408 (216.4 MB) | 295.1 MiB (61,440 units) | **1.06** | 0.057 | 1.06 | [lab1b-trim-yes.raw](logs/lab1b-trim-yes.raw) |

요약표 원본: [lab1b-summary.txt](logs/lab1b-summary.txt), 실행 로그: [run-1b.log](logs/run-1b.log)

### 확인 질문 답변 (Q1.1–Q1.4)

- **Q1.1 (`WAF ≈ 1 / (1 - u)` 이유)**:
  블록 크기를 1로 두면 GC 1회는 victim 안의 valid 비율 $u$만큼을 GC 스트림으로 복사하고, 전체 1에서 복사한 $u$를 뺀 $1 - u$만큼의 순(net) 빈 공간을 호스트 쓰기에 돌려준다. 즉 호스트가 $1 - u$를 기록하기 위해 NAND에는 호스트 쓰기 $(1 - u)$와 GC 복사 $u$를 합친 총 1의 쓰기가 발생하므로, 정상 상태에서 $\text{WAF} = \frac{(1 - u) + u}{1 - u} = \frac{1}{1 - u}$가 된다. 실측에서도 4개 OP 모두 소수점 둘째 자리까지 일치했다.
- **Q1.2 (OP 7%에서 강의자료 7.3보다 10.48로 큰 이유)**:
  `emmcsim` 기본 설정은 노출 128 block + spare 9 block = 총 137 block이지만, `ftl.c`에서 `nfree <= gc_low(2)`일 때 foreground GC를 시작하므로 free pool에 항상 **2개**가 묶여 있고, GC 스트림(`S_GC`)의 open block **1개**(평균 절반 수준 점유)와 host가 막 채워 닫은 직후의 open slot을 제외하면 full data block은 **134개**이다(`lab1a-op7.raw`: `free_blocks=2`, `full_data_blocks=134`). 즉 spare 9개 중 `gc_low=2`개와 open block을 뺀 **약 6~6.5 block(실효 OP 약 5%)**만 유효 여유 공간으로 작동하므로, 강의의 이상적 7% 시뮬레이터보다 victim `u`가 높아져 WAF가 10.48이 된다.
- **Q1.3 (`fstrim` 미실행 시 삭제 파일의 상태와 WAF 차이)**:
  `fstrim` 없이 `rm`만 하면 삭제된 5개 파일(240 MB)의 LPN이 eMMC 매핑 테이블에서 여전히 `valid`로 남아 `valid_units = 116,848`(456.4 MB)을 유지한다. 이후 남은 4개 파일(192 MB)을 덮어쓰면서 GC가 돌면, 삭제된 파일이 섞인 블록도 유효 데이터로 취급해 GC 스트림으로 복사하게 되므로 victim 평균 `u = 0.482`, `WAF = 1.92`가 된다. 반면 `fstrim`을 실행하면 61,440 unit(240 MB, ext4 미할당 포함 295.1 MiB)이 `UNMAPPED`/invalid로 전환되어 `valid_units = 55,408`(216.4 MB)로 줄고, GC가 거의 빈 블록만 정리해 `u = 0.057`, `WAF = 1.06`으로 낮아진다.
- **Q1.4 (선택 · 수명 계산과 OP의 대가)**:
  32 GB × 1,000 P/E = 32,000 GB 쓰기 예산, 하루 호스트 쓰기 3 GB 기준:
  - OP 7% (실측 WAF 10.48): 일 NAND 쓰기 $3 \times 10.48 = 31.44\text{ GB/일}$ → $\frac{32000}{31.44 \times 365} \approx \mathbf{2.79\text{년}}$
  - OP 28% (실측 WAF 2.61): 일 NAND 쓰기 $3 \times 2.61 = 7.83\text{ GB/일}$ → $\frac{32000}{7.83 \times 365} \approx \mathbf{11.20\text{년}}$ (약 4배 수명 증가)
  - **대가**: 동일 물리 NAND 칩에서 OP를 늘리면 사용자(OS·앱·캐시)에게 노출할 수 있는 논리 용량이 줄어들거나, 같은 노출 용량을 유지하려면 더 큰 물리 NAND 칩을 채택해 BOM 비용이 증가한다.

---

## 2. 실습 2 · DFTL의 CMT 크기와 접근 지역성에 따른 read 지연

**사전 예측**:
- 256 MB 범위는 4 KB LPN **65,536개**이며, CMT entry는 8 B이므로 512 KB = 65,536개(100%), 128 KB = 16,384개(25%), 32 KB = 4,096개(6.25%)이다. uniform 랜덤 읽기에서는 hit rate가 각각 100%, ~25%, ~6.25%에 수렴하고, read-only이므로 miss당 translation page read 1회($t_R\ 60 + \text{channel}\ 2.56 \approx 62.6\ \mu\text{s}$)만 더해진다.
- `zipf:1.1` 분포에서는 소수의 hot LPN에 읽기가 집중되므로 32 KB CMT에서도 hit rate가 70% 이상으로 높게 유지된다.

| 분포 | CMT 크기 | CMT entry 수 | 예측 hit rate | 실측 hit rate | translation read | 장치 평균 read (µs) | `wafsum.py` 모델 (µs) | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| uniform | 512 KB | 65,536 | 100.0% | **100.0%** | 0 | **73.0** | 73.8 | [lab2a-cmt512.raw](logs/lab2a-cmt512.raw) |
| uniform | 128 KB | 16,384 | 25.0% | **24.9%** | 24,822 | **120.3** | 120.8 | [lab2a-cmt128.raw](logs/lab2a-cmt128.raw) |
| uniform | 32 KB | 4,096 | 6.25% | **6.1%** | 28,702 | **132.2** | 132.6 | [lab2a-cmt32.raw](logs/lab2a-cmt32.raw) |
| zipf:1.1 | 512 KB | 65,536 | 100.0% | **100.0%** | 0 | **73.0** | 73.8 | [lab2b-cmt512.raw](logs/lab2b-cmt512.raw) |
| zipf:1.1 | 128 KB | 16,384 | ~80%+ | **83.5%** | 7,241 | **83.4** | 84.1 | [lab2b-cmt128.raw](logs/lab2b-cmt128.raw) |
| zipf:1.1 | 32 KB | 4,096 | ~75% | **77.6%** | 9,535 | **87.1** | 87.8 | [lab2b-cmt32.raw](logs/lab2b-cmt32.raw) |

요약표 원본: [lab2a-summary.txt](logs/lab2a-summary.txt), [lab2b-summary.txt](logs/lab2b-summary.txt)

### 확인 질문 답변 (Q2.1–Q2.4)

- **Q2.1 (uniform hit rate = `CMT entry / 65,536` 이유 및 예열/시드 영향)**:
  256 MB(65,536 LPN)를 균일 분포로 독립 추출하면 어떤 LPN이 현재 CMT(크기 $C$) 안에 들어 있을 확률은 정상 상태에서 $C / 65{,}536$이다(512 KB: 100%, 128 KB: 25%, 32 KB: 6.25%).
  - **예열을 생략**하면 초기 CMT가 비어 있는 cold miss 구간이 측정에 섞여 hit rate가 실제 정상 상태보다 낮아진다.
  - **예열과 측정에 같은 `randseed`**를 쓰면 예열 직전에 접근해 CMT에 남아 있던 시퀀스를 그대로 재방문할 가능성이 커져(특히 구간이 짧거나 겹칠 때) hit rate가 인위적으로 과대 측정된다.
- **Q2.2 (강의자료 식 `0.1 + (1 − hit) × 0.43 ms`와의 비교)**:
  강의자료(49쪽)는 $t_R = 0.1\text{ ms}$, $t_{\text{PROG}} = 1.0\text{ ms}$, 그리고 miss 시 축출되는 CMT victim의 **30%가 dirty**라 가정해, dirty eviction 시 기존 translation page 읽기(0.1 ms) + 새 translation page 쓰기(1.0 ms) 비용인 `0.3 × (0.1 + 1.0) = 0.33 ms`를 miss당 translation read(0.1 ms)에 더해 `0.43 ms`를 얻었다.
  반면 실습 2는 256 MB 쓰기 후 `end_fsync=1`로 모든 dirty entry를 flush하고 **read-only**로만 측정하므로 `cmt_dirty_evict = 0`, `map_writes = 0`이다. 또한 `emmcsim`은 $t_R = 60\ \mu\text{s}$, NAND 채널 4 KB 전송 $2.56\ \mu\text{s}$이므로 CMT miss 1회 추가 비용이 약 `62.6 µs`만 발생한다.
- **Q2.3 (`zipf:1.1`에서 32 KB CMT로도 높은 hit rate인 이유와 TV 워크로드)**:
  `zipf:1.1`은 상위 수천 개 LPN이 전체 읽기의 대다수를 차지하므로, 4,096 entry(32 KB)짜리 segmented LRU(probationary + protected)가 hot LPN을 protected 영역에 안정적으로 유지해 77.6%의 hit rate를 낸다.
  TV에서는 **자주 켜는 홈 UI·런처·주요 OTT 앱의 바이너리/리소스 재실행, 자주 참조하는 EPG/설정 페이지**가 zipf형(높은 지역성)에 가깝고, **대형 미디어/DB 인덱스 전역 탐색이나 해시 분산된 대형 캐시 스캔**이 uniform형(낮은 지역성)에 가깝다.
- **Q2.4 (선택 · `cmt_kb=128`, `randrw --rwmixread=70` 실측)**:
  [lab2-q24-randrw.txt](logs/lab2-q24-randrw.txt)([lab2-q24-randrw.raw](logs/lab2-q24-randrw.raw)) 측정 결과:
  - 5초 동안 `host_reads = 21,869`, `host_writes = 9,449`, `cmt_lookups = 31,824`, `cmt_hits = 8,321`(26.1%)
  - **`cmt_dirty_evict = 316`**, **`map_writes = 316`**, `map_reads = 23,819`, `WAF = 1.03`
  - dirty eviction 시 translation page program(1 ms)이 동반되면서 장치 read latency가 평균 `179.8 µs`, **`p99 = 1,118 µs`**로 read-only(`136 µs`) 대비 크게 상승했다.
  - **translation page 단위 일괄 기록 이유**: NAND는 최소 4 KB(translation page 1개 = 512 entry) 단위로만 기록 가능하므로, dirty entry 하나를 내보낼 때 같은 `mvpn`에 속한 다른 dirty entry를 모두 함께 병합 기록하면(`dftl.c`의 `writeback()`), 이후 같은 페이지의 다른 dirty entry가 축출될 때 추가 read-modify-write를 피할 수 있기 때문이다.

---

## 3. 실습 3 · OTA 수행 중 GC가 앱 실행 read에 미치는 영향

**사전 예측**:
- `3b`(캐시 삭제 후 `fstrim`·대기 없이 즉시 OTA 96 MB): `free_blocks=2`인 상태에서 96 MB를 쓰면 대량의 foreground GC가 높은 `u`(~0.8)로 발생하여 OTA 시간이 크게 늘고, 같은 die의 GC program/erase 뒤에서 대기하는 앱 실행 read의 장치 `p99.9`가 수십 ms까지 급증할 것이다.
- `blktrace`에서는 block layer 대기(`Q2D`)보다 드라이버 발행 이후(`D2C`)가 크게 증가할 것이다(앱 read가 QD 1 동기 요청이고 병목이 장치 내부 GC에 있기 때문).

### 3a(기준) · 3b(무조치) · 3c(`fstrim` + 10 s 대기) 비교

- **3a 기준**([lab3-a-stat.raw](logs/lab3-a-stat.raw), [lab3-a-q2d.txt](logs/lab3-a-q2d.txt)): 장치 내부 read `p50 = 73 µs`, `p99 = 73 µs`, `p99.9 = 73 µs` / `blkq.py` read `Q2D mean = 3 µs` (`p99 8 µs`), `D2C mean = 95 µs` (`p99 114 µs`). (`D2C 95 µs - 장치 73 µs ≈ 22 µs`가 이 호스트의 nbd 경로 오버헤드.)

| 항목 | 3b (`fstrim` 없음, 대기 없음) | 3c (`fstrim` + 10 s 대기) | 원본 로그 |
| --- | --- | --- | --- |
| OTA 96 MB 기록 시간 (s) | **7.99 s** (12.0 MB/s) | **1.85 s** (51.9 MB/s) | [lab3-b-ota.txt](logs/lab3-b-ota.txt), [lab3-c-ota.txt](logs/lab3-c-ota.txt) |
| foreground victim (평균 u) | **101** (u = **0.785**, bg 10) | **0** (u = 0.000, bg 0) | [lab3-b-stat.raw](logs/lab3-b-stat.raw), [lab3-c-stat.raw](logs/lab3-c-stat.raw) |
| WAF | **4.62** | **1.00** | [lab3-b-stat.txt](logs/lab3-b-stat.txt), [lab3-c-stat.txt](logs/lab3-c-stat.txt) |
| die GC 비율 (die0 / die1) | **69.8% / 69.9%** | **0.0% / 0.0%** | [lab3-b-stat.txt](logs/lab3-b-stat.txt), [lab3-c-stat.txt](logs/lab3-c-stat.txt) |
| 장치 내부 write `p99` (ms) | **663.2 ms** | **142.0 ms** | [lab3-b-stat.raw](logs/lab3-b-stat.raw), [lab3-c-stat.raw](logs/lab3-c-stat.raw) |
| 장치 내부 read `p99 / p99.9` (ms) | **1.069 / 20.928 ms** | **1.105 / 1.112 ms** | [lab3-b-stat.raw](logs/lab3-b-stat.raw), [lab3-c-stat.raw](logs/lab3-c-stat.raw) |
| `blkq.py` read `Q2D` mean / p99 (µs) | **6 / 21 µs** | **6 / 14 µs** | [lab3-b-q2d.txt](logs/lab3-b-q2d.txt), [lab3-c-q2d.txt](logs/lab3-c-q2d.txt) |
| `blkq.py` read `D2C` mean / p99 (µs) | **796 / 13,250 µs** | **265 / 1,164 µs** | [lab3-b-q2d.txt](logs/lab3-b-q2d.txt), [lab3-c-q2d.txt](logs/lab3-c-q2d.txt) |
| `blktrace` dropped / `blkparse` Skips | **0 / 0** | **0 / 0** | [lab3-b-bt.log](logs/lab3-b-bt.log), [lab3-c-bt.log](logs/lab3-c-bt.log) |

- **3c 사전 상태**([run-3c.log](logs/run-3c.log)): `fstrim` 전달량 **199.1 MiB**, `free_blocks`는 `fstrim` 직후 **2** → 10초 대기 후 **26**(`bg_gc = 35`, `bkops_status = 0`).

![Lab 3b die timeline](logs/lab3-b-timeline.png)

### 확인 질문 답변 (Q3.1–Q3.4)

- **Q3.1 (3b vs 3c 차이를 foreground victim 수와 `u`로 설명)**:
  3b는 `free_blocks=2`인 채로 96 MB(24 block)를 쓰기 때문에 매 블록 할당마다 foreground GC가 개입한다. 게다가 삭제된 `cache.bin`(180 MB)이 TRIM되지 않아 victim 평균 `u = 0.785`에 달하므로, 24 block 순공간을 확보하기 위해 **101개 victim**을 청소해야 했다($24 / (1 - 0.785) \approx 112$, WAF = 4.62). 이 때문에 die 시간의 약 70%가 GC에 쓰여 OTA가 7.99초, write `p99`가 663 ms, read `p99.9`가 20.9 ms로 치솟았다.
  반면 3c는 `fstrim`과 10초 유휴 시간으로 OTA 시작 전에 이미 `free_blocks = 26`(104 MB > 96 MB)을 확보했으므로 OTA 동안 **foreground victim 0개**, `WAF = 1.00`, OTA 시간 1.85초(4.3배 단축)로 끝났으며, read `p99.9`도 host program 1회(1 ms) 수준인 1.11 ms에 머물렀다.
- **Q3.2 (`Q2D` vs `D2C`, 그리고 "GC 때문"의 근거)**:
  3b에서 지연 증가는 `Q2D`(3 → 6 µs로 변화 미미)가 아니라 **`D2C`(평균 95 → 796 µs, p99 114 → 13,250 µs)**에 집중되었다.
  그러나 **D2C가 크다는 사실만으로 GC가 원인이라고 단정할 수 없다.** D2C는 호스트 컨트롤러·버스·장치 버퍼·DFTL CMT miss·host program·SLC folding·GC를 모두 합친 하나의 관측값(observed)이기 때문이다.
  - `emmcsim`에서는 `emmcctl stat`의 **`gc_fg`(foreground victim 수)**와 **`die (GC %)`**(3b: 101회, 69.8%/69.9%)를 함께 확인해 GC 기여를 입증한다.
  - **실제 TV(webOS)**에서는 FTL 내부 카운터가 비공개이므로 `mmc extcsd read`의 **`BKOPS_STATUS[246]`**, **`PRE_EOL_INFO[267]`**, `DEVICE_LIFE_TIME_EST_TYP_A/B`, 그리고 `fstrim`/유휴 시간 전후의 대조 실험(D2C 변화)으로 추론(inferred)한다.
- **Q3.3 (`fstrim`만 하고 대기 생략 vs 대기만 하고 `fstrim` 생략)**:
  - **`fstrim`만 실행하고 `sleep 10` 생략**: `fstrim` 직후에는 여전히 `free_blocks = 2`(`run-3c.log` 실측 확인)이므로 OTA 중 foreground GC가 **발생한다**(약 24~26회). 다만 victim 대부분이 TRIM으로 비워져 `u`가 매우 낮으므로(복사 거의 없음, 블록당 erase 3 ms 위주) WAF는 1.0에 가깝고 OTA 시간도 3b보다 훨씬 짧지만, 3c처럼 foreground GC 0회는 달성하지 못하고 erase(3 ms)로 인해 read tail이 3c보다 커진다.
  - **대기(`sleep 10`)만 하고 `fstrim` 생략**: 10초 유휴 동안 background GC가 돌아 `free_blocks`를 늘려 OTA 중 foreground GC는 줄어들 수 있으나, 삭제된 `cache.bin`이 여전히 valid로 보여 `u ≈ 0.78`의 높은 비용으로 GC 복사가 발생하므로 **총 NAND 쓰기(WAF)가 크게 증가**하고, 10초 안에 26 block을 채우지 못하면 OTA 도중 foreground GC도 재발할 수 있다.
  - **역할 구분**: `fstrim`은 **복사량(`u`와 WAF)을 줄이는 조치**(무엇이 죽었는지 장치에 통보)이고, 유휴 시간 대기는 **GC 실행 시점을 foreground에서 background로 옮겨 tail latency를 줄이는 조치**(auto BKOPS로 `free_blocks` 선확보)이다.
- **Q3.4 (선택 · 3b vs 3c timeline의 GC 뒤 대기 구간)**:
  - [lab3-b-trace.csv](logs/lab3-b-trace.csv) 분석 결과, 3b에서는 총 2,986회의 host read가 같은 die의 GC 작업 직후에 실행되었다. 대표 구간:
    - `t = 1554.722 ms`, `die 0`: GC **erase** (`1551.722–1554.722 ms`, 3 ms) 종료 직후 host read (`1554.722–1554.782 ms`) 시작
    - `t = 1607.384–1610.384 ms`, `die 1`: GC **erase** 직후 `1610.384 ms`에 host read 시작
    - `t = 1500.582–1501.582 ms`, `die 0`: GC **program** (1 ms) 직후 `1501.582 ms`에 host read 시작
  - 반면 3c([lab3-c-trace.csv](logs/lab3-c-trace.csv))에서는 OTA + 앱 실행 read 구간(`770.7–3393.7 ms`) 동안 **GC 작업이 0건**이어서 이런 대기 구간이 전혀 나타나지 않는다. (`3693.7 ms` 이후의 GC 이벤트는 모든 host I/O가 종료된 뒤 `bg_idle_ms=300 ms`가 지나고 `bt_stop` 도중 발생한 background GC이다.)
