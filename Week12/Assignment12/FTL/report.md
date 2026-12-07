# Assignment 12 기술 보고서 · FTL GC, 앱 캐시 저장소, TV 스토리지 관리 정책

## 환경 및 공통 조건

- 호스트 환경: `Linux 7.3.6-arch1-2` (x86_64), `nproc = 18`, `MemAvailable ≈ 7.5 GB`
- 도구 버전: `nbdkit 1.48.0`, `nbd-client 3.27.1`, `fio 3.43`, `blktrace 1.3.0`, `python-matplotlib 3.11.2`
- 고정 파라미터([tools/params.sh](tools/params.sh)):
  - Level 1: `L1_OP=10%`, `L1_ZONE=zoned:90/10:10/90` (90/10), `L1_GAP=16`
  - Level 2: `L2_KEYS=8000` (예산 125 MB), `L2_HOT=20%`, `L2_UPD=90%`
  - Level 3: `L3_STB=25 s`, `L3_OTA=96 MB`, `L3_EPG=2 MB/s`
- 수정한 소스 파일: [src/emmcsim/gc.c](src/emmcsim/gc.c), [src/apps/cachestore.c](src/apps/cachestore.c), [src/apps/maintpolicy.c](src/apps/maintpolicy.c) (나머지 소스·헤더·`tools/` 무수정)
- 사전 예측 기록: [analysis/predictions.md](analysis/predictions.md)
- 자동 검증 결과: Level 1 **PASS**([logs/l1-check.txt](logs/l1-check.txt)), Level 2 **PASS**([logs/l2-check.txt](logs/l2-check.txt)), Level 3 **PASS**([logs/l3-check.txt](logs/l3-check.txt))

---

## Level 1 · FTL GC 및 Wear Leveling (`src/emmcsim/gc.c`)

### 구현 요약

- `gc_pick_victim()`: `ftl_blk_can_clean(b) == 1`이고 `valid < units`(100% valid 제외)인 블록 중 `GC_GREEDY`는 최소 valid unit 블록을, `GC_CB`는 `valid == 0` 즉시 선택 후 `age * (1 - u) / (2u)` 최대화(`age = ftl_now() - ftl_blk_mtime(b)`)로 선택한다.
- `gc_clean(b)`: victim 블록의 모든 valid unit을 `ftl_copy_unit(b, i)`로 GC 스트림에 먼저 복사한 뒤 `ftl_erase(b)`로 지운다.
- `wl_pick_free()` (Dynamic WL): `B_FREE` 블록 중 `ftl_blk_erases(b)` 최솟값을 반환한다.
- `wl_static_victim()` (Static WL): 전체 블록의 `erase_max - erase_min > cfg.wl_gap`일 때 cleanable 블록 중 최소 erase count(동률 시 최소 `mtime`, 즉 가장 오래 움직이지 않은 cold 블록)를 선택해 재배치한다.

### 공식 검사 (`l1_check.sh`)

- `ftlcheck` 3종(`greedy`, `cb`, `cb + wl=1 wl_gap=16`): 각 389,306 unit writes, 1,367 trims, 133,615 units 검증 → **0 wrong (0 erased), 0 I/O errors, `lost_units=0`, `bad_picks=0`** ([logs/l1-check.txt](logs/l1-check.txt), [ftlcheck-gc_policy-cb_wl-1_wl_gap-16.txt](logs/l1/ftlcheck-gc_policy-cb_wl-1_wl_gap-16.txt)).
- Uniform greedy WAF `6.7733` (`1/(1-u) = 6.77`, 참고 구현 `6.77 × 1.10` 이내) → **OK**.
- Hot/Cold 90/10: greedy `6.9256` vs CB `5.4652` (`<= 0.9×`) → **OK**.
- Half-space WL: erase 최대-최소 차이 `58 → 16` (`<= wl_gap + 8 = 24`) → **OK**.

### 측정 결과 (2회 반복: `r1 / r2`)

| 설정 | 사전 예측 | WAF (`r1 / r2`) | victim `u` (`r1 / r2`) | `1 ÷ (1 − u)` | erase min / max (`r1`) | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- |
| uniform, OP 7%, greedy | > 7.3 (~10.5) | **10.51 / 10.48** | 0.905 / 0.905 | 10.50 / 10.48 | 17 / 21 | [op7-greedy.raw](logs/l1/op7-greedy.raw), [op7-greedy-r2.raw](logs/l1/op7-greedy-r2.raw) |
| uniform, OP 15%, greedy | > 3.5 (~4.6) | **4.57 / 4.57** | 0.781 / 0.781 | 4.57 / 4.57 | 7 / 8 | [op15-greedy.raw](logs/l1/op15-greedy.raw), [op15-greedy-r2.raw](logs/l1/op15-greedy-r2.raw) |
| uniform, OP 28%, greedy | > 2.0 (~2.6) | **2.61 / 2.61** | 0.617 / 0.617 | 2.61 / 2.61 | 3 / 4 | [op28-greedy.raw](logs/l1/op28-greedy.raw), [op28-greedy-r2.raw](logs/l1/op28-greedy-r2.raw) |
| uniform, OP 50%, greedy | > 1.3 (~1.75) | **1.75 / 1.75** | 0.429 / 0.429 | 1.75 / 1.75 | 1 / 2 | [op50-greedy.raw](logs/l1/op50-greedy.raw), [op50-greedy-r2.raw](logs/l1/op50-greedy-r2.raw) |
| uniform, OP 10%, greedy | ~6.8 | **6.78 / 6.78** | 0.853 / 0.852 | 6.78 / 6.78 | 11 / 13 | [uniform-op10-greedy.raw](logs/l1/uniform-op10-greedy.raw), [r2](logs/l1/uniform-op10-greedy-r2.raw) |
| uniform, OP 10%, CB | >= greedy | **7.30 / 7.31** | 0.863 / 0.863 | 7.30 / 7.30 | 11 / 15 | [uniform-op10-cb.raw](logs/l1/uniform-op10-cb.raw), [r2](logs/l1/uniform-op10-cb-r2.raw) |
| hot/cold 90/10, OP 10%, greedy | ~5–7 | **6.90 / 6.95** | 0.855 / 0.856 | 6.90 / 6.95 | 5 / 54 | [zoned-greedy.raw](logs/l1/zoned-greedy.raw), [r2](logs/l1/zoned-greedy-r2.raw) |
| hot/cold 90/10, OP 10%, CB | <= 0.9× greedy | **5.48 / 5.46** | 0.818 / 0.817 | 5.48 / 5.46 | 14 / 24 | [zoned-cb.raw](logs/l1/zoned-cb.raw), [r2](logs/l1/zoned-cb-r2.raw) |
| half-space (`100/50:0/50`), WL off | 낮은 WAF, 큰 편차 | **3.99 / 3.98** | 0.749 / 0.749 | 3.99 / 3.98 | **0 / 56** (편차 56) | [half-nowl.raw](logs/l1/half-nowl.raw), [r2](logs/l1/half-nowl-r2.raw) |
| half-space, WL on (`wl_gap=16`) | 편차 <= 24, WAF 증가 | **7.02 / 7.13** | 0.858 / 0.860 | 7.03 / 7.13 | **36 / 52** (편차 **16**) | [half-wl.raw](logs/l1/half-wl.raw), [r2](logs/l1/half-wl-r2.raw) |
| half-space, WL on (`wl_gap=8`) | 더 좁은 편차, 더 높은 WAF | **7.18** | 0.861 | 7.18 | **44 / 52** (편차 **8**) | [half-wl-gap8.raw](logs/l1/half-wl-gap8.raw) |
| half-space, WL on (`wl_gap=32`) | 넓은 편차, 낮은 WAF | **6.05** | 0.835 | 6.05 | **21 / 53** (편차 **32**) | [half-wl-gap32.raw](logs/l1/half-wl-gap32.raw) |

![Half-space WL off block plot](logs/l1/half-nowl.png)
![Half-space WL on (wl_gap=16) block plot](logs/l1/half-wl.png)

### 질문 답변 (Q1–Q4)

1. **Q1 (`1/(1-u)` 일치와 강의 OP 표와의 차이, 실효 여유 블록 계산)**:
   정상 상태에서 GC 1회는 victim의 valid 비율 $u$를 복사하고 $1-u$만큼의 순(net) 공간을 호스트 쓰기에 제공하므로 $\text{WAF} = \frac{1}{1-u}$가 모든 OP에서 소수점 둘째 자리까지 일치한다.
   반면 강의 표(7.3, 3.5, 2.0, 1.3)보다 실측이 높은 이유는 **`emmcsim`에서 GC가 실제로 사용할 수 있는 여유 블록 수가 명목 spare보다 적기 때문**이다. 노출 블록 $N_{\text{exp}} = 128$, 전체 블록 $N_{\text{tot}} = 128 + N_{\text{spare}}$일 때 foreground GC 시점에 free pool에 `gc_low = 2` 블록이 상시 남고(`free_blocks=2`), GC 스트림 `S_GC`의 open block 1개가 평균 약 0.5 블록을 점유한다(`full_data_blocks = N_tot - 3`). 따라서 full 데이터 블록이 나눠 갖는 실효 여유 공간은 약 **$N_{\text{spare}} - 2.5$ 블록**이다:
   - OP 7%: spare 9 → 실효 **~6.5 블록** (실효 OP ~5.1%) → WAF 10.48 (vs 강의 7.3)
   - OP 10%: spare 13 → 실효 **~10.5 블록** (실효 OP ~8.2%) → WAF 6.78
   - OP 15%: spare 19 → 실효 **~16.5 블록** (실효 OP ~12.9%) → WAF 4.57 (vs 강의 3.5)
   - OP 28%: spare 36 → 실효 **~33.5 블록** (실효 OP ~26.2%) → WAF 2.61 (vs 강의 2.0)
   - OP 50%: spare 64 → 실효 **~61.5 블록** (실효 OP ~48.0%) → WAF 1.75 (vs 강의 1.3)

2. **Q2 (Hot/Cold에서 CB의 우위와 CB가 이기지 못하는 조건)**:
   90/10 워크로드에서 greedy는 `WAF = 6.90/6.95 (u = 0.855)`인 반면 CB는 `WAF = 5.48/5.46 (u = 0.817)`로 약 **21% 감소**했다. 강의(54쪽)의 블록 A(hot, 작은 age)와 블록 B(cold, 큰 age) 예시처럼, greedy는 당장 invalid가 많아 보이는 hot 블록을 성급히 청소해 곧 저절로 무효화될 hot 데이터를 복사해 버리고 cold 데이터와 섞는다. CB는 `age × (1 − u) / 2u`로 오래 변경이 멈춘 블록을 우선 정리해 hot 블록이 스스로 더 비워지도록 기다리므로 평균 victim `u`가 낮아진다.
   반면 **uniform random 접근**(`uniform-op10-greedy` vs `uniform-op10-cb`)에서는 모든 블록의 무효화 속도가 같아 `age`가 cold/hot 구분 정보를 주지 못하고 오히려 `u`가 더 큰 오래된 블록을 고르게 만들어, **greedy `6.78 (u=0.852)`보다 CB `7.30 (u=0.863)`이 더 나빴다.**

3. **Q3 (WL 활성화 시 erase 분포와 WAF 변화, `wl_gap` 트레이드오프)**:
   [half-nowl.png](logs/l1/half-nowl.png)에서는 쓰이지 않는 절반의 cold 블록 약 64개가 `erase = 0`에 고정되고 나머지 hot 블록만 최대 56–57회까지 마모되었다(`WAF = 3.99`). [half-wl.png](logs/l1/half-wl.png)(`wl_gap=16`)에서는 static WL이 229–292회 개입해 `erase`가 적은 cold 블록을 강제 재배치하고 dynamic WL이 새 쓰기를 저마모 free 블록으로 보내면서 **erase 분포가 `36–52`(편차 16)로 평탄화**되었으나, 100%에 가까운 cold 블록을 복사하는 비용과 hot/cold 혼합으로 **`WAF`가 `3.99 → 7.02/7.13`으로 상승**했다.
   `wl_gap`을 `32 → 16 → 8`로 줄이면 최대-최소 erase 편차는 `32 → 16 → 8`로 엄격히 줄어(블록별 수명 균등화 개선) 특정 블록의 조기 고장을 막지만, `WAF`는 `6.05 → 7.02 → 7.18`, 총 `blk_erases`는 `3,096 → 3,596 → 3,678`로 늘어 전체 NAND 마모 예산 소모가 빨라지는 트레이드오프가 확인된다.

4. **Q4 (`gc_clean`에서 erase를 copy보다 먼저 실행한 경우와 실제 eMMC 정전 복구)**:
   `gc_clean`에서 `ftl_erase(b)`를 `ftl_copy_unit` 앞으로 옮겨 실험([q4-erase-before-copy.txt](logs/l1/q4-erase-before-copy.txt), [q4-erase-before-copy.stat](logs/l1/q4-erase-before-copy.stat))한 결과, `ftlcheck`는 `131,726 units checked, 31,026 wrong (31,026 erased) -> DATA ERROR`를 출력했고, `emmcctl stat`는 `WAF = 1.00`, **`BUG lost units 38603 bad picks 0`**를 보고했다. 유효 데이터를 옮기기 전에 지우면 해당 LPN이 `LOST` 상태가 되어 지워진 NAND(`0xFF`)를 돌려주기 때문이다.
   실제 eMMC에서 copy와 erase 사이에 전원이 차단되더라도 데이터가 살아남으려면, **새 위치에 복사된 데이터 페이지(+OOB의 원래 LPN)**와 **새 매핑을 담은 translation page(및 복구 가능한 GTD 체크포인트/로그)**가 먼저 NAND에 영속화된 뒤에만 옛 victim 블록을 erase해야 한다(자세한 단계별 복구 표는 DFTL 및 정전 분석 절의 Q14 참조).

---

## Level 2 · TV 앱용 Log-Structured Cache Store (`src/apps/cachestore.c`)

### 구현 요약

- `WBUF`: `(4u << 20)` (4 MB — `emmcsim` erase block 크기와 정렬). 세그먼트 전체를 한 번의 순차 4 MB `O_DIRECT` `pwrite()`로 기록한다.
- `stream_for(kind)`: `CS_HOT → ST_HOT`, `CS_COLD → ST_COLD`로 분리해 자주 덮어쓰이는 EPG(hot)와 정적 썸네일(cold)을 별도 세그먼트에 저장한다.
- `pick_victim(s)`: `SEG_SEALED` 세그먼트 중 `live == 0`을 즉시 선택하고, 그 외에는 `age × (1 − u) / (2u)` (`u = live / SEG_BYTES`) 최대화로 선택한다.
- `compact(s, v)`: `live > 0`이면 4 KB 정렬 `pread()` 1회로 세그먼트 전체를 `s->rbuf`에 읽어 인덱스가 여전히 `(v, off)`를 가리키는 live 레코드만 `ST_GC` 스트림으로 `append()`하고 `copied_bytes`를 누적한 뒤 `drop_seg(s, v)`로 파일을 삭제한다(`unlink()`).

### 공식 검사 (`l2_check.sh`) 및 제어 비교 (`r1 / r2`)

- `l2_check.sh`([logs/l2-check.txt](logs/l2-check.txt)): 값 오류 **0**, 최대 파일 크기 **124.0 MB <= 125.0 MB 예산**, **`e2e = 1.376 <= 기준 1.840 × 0.9 (1.656)`** → **PASS** (기준 대비 e2e **25.2% 절감**).

| 설정 | `app_wa` (`r1 / r2`) | `device_waf` (`r1 / r2`) | `e2e` (`r1 / r2`) | compaction 복사 (세그먼트) | 최대 파일 / 예산 | eMMC fg GC (`u`) | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| in-place (`discard`, 기준) | 1.508 / 1.508 | 1.219 / 1.219 | **1.840 / 1.840** | 0.0 MB (0) | 125.0 / 125 MB | 117 (0.212) | [base.out](logs/l2/base.out), [base-r2.out](logs/l2/base-r2.out) |
| 제안 (`WBUF=4MB`, 2-stream, `discard`) | **1.159 / 1.159** | **1.165 / 1.170** | **1.376 / 1.382** | 46.8 MB (76) | 124.0 / 125 MB | 78 (0.187) | [mine.out](logs/l2/mine.out), [mine-r2.out](logs/l2/mine-r2.out) |
| 제안 (`WBUF=4MB`, 2-stream, `nodiscard`) | 1.159 / 1.159 | **1.266 / 1.266** | **1.496 / 1.496** | 46.8 MB (76) | 124.0 / 125 MB | 87 (0.270) | [mine-nodiscard.out](logs/l2/mine-nodiscard.out), [r2](logs/l2/mine-nodiscard-r2.out) |
| `WBUF=4MB`, 1-stream (`discard`, Check-off #3) | 1.333 / 1.333 | 1.235 / 1.235 | **1.678 / 1.678** | 103.7 MB (89) | 124.0 / 125 MB | 101 (0.237) | [wbuf4m-s1.out](logs/l2/wbuf4m-s1.out), [r2](logs/l2/wbuf4m-s1-r2.out) |
| `WBUF=256KB`, 2-stream (`discard`) | 1.183 / 1.183 | 1.235 / 1.236 | **1.469 / 1.469** | 46.8 MB (76) | 124.0 / 125 MB | 85 (0.246) | [wbuf256k-s2.out](logs/l2/wbuf256k-s2.out), [r2](logs/l2/wbuf256k-s2-r2.out) |
| `WBUF=256KB`, 1-stream (`discard`) | 1.375 / 1.375 | 1.134 / 1.140 | **1.567 / 1.575** | 103.7 MB (89) | 124.0 / 125 MB | 93 (0.149) | [wbuf256k-s1.out](logs/l2/wbuf256k-s1.out), [r2](logs/l2/wbuf256k-s1-r2.out) |

*(참고: 모든 `e2e`는 `app_wa × device_waf`보다 약 1~2% 큰데, ext4 저널·메타데이터 쓰기가 `host bytes`에 포함되기 때문이다.)*

### 질문 답변 (Q5–Q8)

5. **Q5 (in-place의 `app_wa = 1.508 > 1` 이유와 partial 4 KB overwrite의 계층)**:
   `cachebench`의 업데이트 90%는 hot 키(값 크기 2–6 KB, 평균 ~3.5 KB), 10%는 cold 키(6–15 KB)이다. `cachestore_inplace.c`는 8 B 키 헤더 + 값을 16 KB 고정 슬롯에 **`O_DIRECT` 4 KB 올림 단위**로 덮어쓴다(`n = (8 + len + 4095) & ~4095`). 예를 들어 4.1 KB 값은 8 KB(패딩 3.9 KB)로, 2.1 KB 값은 4 KB(패딩 1.9 KB)로 쓰이므로, 300.0 MB의 사용자 값을 저장하는 데 452.3 MB를 기록해 `app_wa = 1.508`이 된다.
   강의자료(71쪽)의 "부분 4 KB 덮어쓰기의 read-modify-write"는 **장치(eMMC HIL 버퍼 / FTL) 계층**에서 매핑 단위가 NAND 페이지(16 KB)와 같을 때 발생하며, 4 KB 매핑 FTL에서는 즉시 RMW 대신 기존 4 KB unit을 invalid로 남겨 **FTL GC 복사(WAF)**로 비용이 전가된다. 반면 여기서 `app_wa = 1.508`은 앱이 `O_DIRECT` 4 KB 섹터 정렬 요구를 맞추며 0-패딩을 채워 넣는 **애플리케이션/블록 경계 계층**의 증폭이다.

6. **Q6 (`e2e` 분해와 hot/cold 스트림 분리의 효과)**:
   제안 저장소(`WBUF=4MB`, 2-stream, discard)는 300.0 MB의 사용자 쓰기를 `app_wa = 1.159`(compaction 복사 46.8 MB + 32 B 레코드 헤더)와 `device_waf = 1.165`(eMMC GC 78회, `u = 0.187`)로 분해해 `e2e = 1.376`을 달성했다. 기준 in-place(`app_wa = 1.508`, `device_waf = 1.219`, `e2e = 1.840`) 대비 앱 계층의 4 KB 슬롯 패딩(152.3 MB)을 레코드 패킹 + 소량 compaction(47.8 MB)으로 **104.5 MB 줄였고**, 동시에 장치 GC도 `117회 → 78회`(`u: 0.212 → 0.187`)로 줄여 양쪽 모두에서 이득을 얻었다.
   **Hot/Cold 분리 효과**는 `WBUF=4MB`에서 1-stream vs 2-stream 비교로 명확히 드러난다: 스트림을 합치면(1-stream) compaction 복사량이 **`46.8 MB (76 seg) → 103.7 MB (89 seg)`로 2.2배 폭증**해 `app_wa`가 `1.159 → 1.333`, `device_waf`가 `1.165 → 1.235`, `e2e`가 `1.376 → 1.678`로 악화된다. Hot 레코드와 cold 썸네일이 같은 세그먼트에 섞이면 hot이 모두 죽어도 cold가 살아 남아 victim의 live 비율이 높아지기 때문이다.

7. **Q7 (`WBUF` 256 KB → 4 MB 변화와 eMMC 4 MB 블록 정렬)**:
   2-stream에서 `WBUF`를 `256 KB → 4 MB`로 키우면 `device_waf`가 **`1.235 → 1.165`**(victim `u`: `0.246 → 0.187`, eMMC fg GC `85 → 78`), `app_wa`도 `1.183 → 1.159`(256 KB마다 발생하던 4 KB 경계 패딩 제거)로 감소해 `e2e`가 **`1.469 → 1.376`**으로 개선된다. `WBUF = 256 KB`일 때는 `ST_HOT`, `ST_COLD`, `ST_GC`가 eMMC의 단일 `S_HOST` 블록(4 MB)에 256 KB 조각을 번갈아 섞어 쓰므로, 나중에 hot 세그먼트 4 MB를 지워 TRIM해도 eMMC 블록 일부만 invalid가 된다. 반면 `WBUF = 4 MB`는 4 MB 세그먼트 하나를 연속 `pwrite()` 1회로 내려보내 eMMC 4 MB erase block과 거의 1:1로 정렬되므로, 세그먼트 삭제 + TRIM 시 블록 전체가 한꺼번에 무효화된다.
   실제 TV에서 이 크기를 정하려면 **eMMC의 erase group / allocation unit 크기(또는 벤더 권장 최적 쓰기 단위)**, **앱이 감내할 수 있는 RAM 버퍼 예산(`스트림 수 × WBUF`)**, 그리고 **갑작스러운 전원 차단/앱 재시작 시 캐시 손실 허용 범위**를 알아야 한다.

8. **Q8 (`nodiscard`에서 `device_waf` 증가 이유와 Level 3 연계)**:
   `nodiscard`로 마운트하면 `drop_seg()`의 `unlink()`가 eMMC로 TRIM을 보내지 않는다(`units_trimmed`: `72,978 → 0`). 그 결과 eMMC는 이미 삭제된 76개 세그먼트(304 MB)를 여전히 valid로 인식해 GC에서 복사하게 되고, eMMC victim `u`가 `0.187 → 0.270`, fg GC가 `78 → 87`, `device_waf`가 **`1.165 → 1.266`**, `e2e`가 **`1.376 → 1.496`**으로 악화된다.
   TV에서는 online `discard` 대신 주기적 `fstrim`이 권장되므로(강의 89–90쪽), Level 3처럼 **시스템 유지보수 데몬(예: `tvmaintd` / `systemd fstrim.timer`)이 TV가 `standby` 상태일 때** `fstrim`을 실행하고 이어서 유휴 시간을 확보해 eMMC auto BKOPS가 삭제된 세그먼트 공간을 정리하도록 해야 한다.

---

## Level 3 · TV 스토리지 관리 정책 (`src/apps/maintpolicy.c`)

### 구현 요약

[src/apps/maintpolicy.c](src/apps/maintpolicy.c)의 `maint_decide()`는 제품 규칙(`standby`에서만 `M_FSTRIM`·`M_START_OTA`, 하루 내 OTA 완료)을 지키며 다음 우선순위로 동작한다:
1. `!v->standby`, `v->fstrim_running`, `v->ota == OTA_RUNNING`이면 항상 `M_NONE`.
2. `standby`이고 잔여 시간 `left_s >= 2.0`이며, 아직 한 번도 trim하지 않았거나(`since_fstrim_s > 1e8`, 부팅/초기 삭제분 정리) 직전 trim 이후 `deleted_mb >= 4.0`(OTA 구 이미지 삭제 또는 active EPG 삭제분)이면 `M_FSTRIM`.
3. `ota == OTA_WAITING`일 때 `bkops == 0`(auto BKOPS가 `free_blocks`를 `gc_high=26`까지 채움)이고 `left_s >= 10.0`이면 `M_START_OTA` (마지막 cycle에서 `bkops == 0`에 못 미치더라도 `6.0 <= left_s <= 14.0`이면 폴백 실행해 당일 OTA 완료 보장).
4. 그 외에는 `M_NONE`을 반환해 eMMC에 1초 이상의 유휴 시간을 제공(auto BKOPS 활성화).

### 비교 정책 코드

- 비교 정책 1 (`notrim`, `fstrim` 완전 제거): [analysis/maintpolicy_notrim.c](analysis/maintpolicy_notrim.c)
- 비교 정책 2 (`ota_late`, `standby` 말미 `left_s <= 3.0 s`에 OTA 시작): [analysis/maintpolicy_ota_late.c](analysis/maintpolicy_ota_late.c)
- Check-off #4 (`no_post_ota_trim`, Cycle 1 OTA 직후 `fstrim`만 제거): [analysis/maintpolicy_no_post_ota_trim.c](analysis/maintpolicy_no_post_ota_trim.c)

### 측정 결과 비교

| 정책 | 사전 예측 | 하루 WAF | active fg GC | 하루 bg GC (평균 `u`) | burst `p90 / max` (ms) | 규칙 위반 / OTA | C1 standby 후 / active 후 `free` | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 제안 (`check`, r1) | WAF <= 1.2, fg 0 | **1.160** | **0** | 77 (0.110) | 42.1 / 43.3 | **0 / 완료** | 26 / 16 | [check/summary.txt](logs/l3/check/summary.txt), [tvmaintd.log](logs/l3/check/tvmaintd.log) |
| 제안 (`mine`, r2) | r1과 동일 | **1.162** | **0** | 77 (0.112) | 42.3 / 43.5 | **0 / 완료** | 26 / 16 | [mine/summary.txt](logs/l3/mine/summary.txt), [tvmaintd.log](logs/l3/mine/tvmaintd.log) |
| 비교 1: `notrim` | 높은 WAF, 느린 회수 | **6.061** | **0** *(standby fg 17)* | **318** (0.825) | 40.0 / 42.9 | 0 / 완료 | **19 / 9** | [notrim/summary.txt](logs/l3/notrim/summary.txt), [tvmaintd.log](logs/l3/notrim/tvmaintd.log) |
| 비교 2: `ota_late` | OTA 후 회수 부족/위반 위험 | **1.065** | **0** | 72 (0.046) | 42.1 / 43.2 | 0 / 완료 | **11 / 3** | [ota_late/summary.txt](logs/l3/ota_late/summary.txt), [tvmaintd.log](logs/l3/ota_late/tvmaintd.log) |

![Level 3 Proposed Policy Timeline](logs/l3/timeline-proposed.png)
![Level 3 No fstrim Timeline](logs/l3/timeline-notrim.png)
![Level 3 Late OTA Timeline](logs/l3/timeline-ota-late.png)

### 질문 답변 (Q9–Q12)

9. **Q9 (하루 타임라인과 각 결정의 근거)**:
   [timeline-proposed.png](logs/l3/timeline-proposed.png)([check/tvmaintd.log](logs/l3/check/tvmaintd.log)):
   - `0.00 s` (C1 standby 시작, `bkops=3, free=2`): `FSTRIM` 실행(0.20 s 소요). 부팅 전 삭제되었으나 미-TRIM 상태인 `cache.bin`(~240 MB)을 eMMC에 알려 GC 복사량(`u`)을 먼저 낮춘다.
   - `0.20–1.20 s`: `M_NONE`으로 유휴 유지 → auto BKOPS(`bg_idle_ms=1000`)가 빈 블록을 빠르게 청소해 `free_blocks`를 `2 → 26`(`bkops=0`)으로 채운다.
   - `1.20–3.02 s`: 충분한 잔여 시간(23.8 s)과 `free=26`(104 MB > 96 MB) 상태에서 `START_OTA` → foreground GC **0회**, **1.8 s** 만에 완료 후 구 `ota_cur.bin`(96 MB) 자동 삭제.
   - `3.02 s`: 삭제된 구 OTA 96 MB를 즉시 `FSTRIM`(0.20 s)하고 남은 ~21.8 s 동안 유휴 유지 → `free_blocks: 2 → 26` 완전 회복 후 C1 active 진입.
   - `25.07–91.60 s` (C1 active → C2 standby → C2 active): C1 active에서 EPG 40 MB 기록(`keep=24` 파일 = 48 MB 이하라 삭제 0 MB), C2 standby에서 auto BKOPS로 `free: 16 → 26`, C2 active에서 구 EPG 32 MB 삭제.
   - `91.60 s` (C3 standby 시작, `deleted=32 MB, free=16`): `FSTRIM` 실행 후 유휴로 `free: 16 → 26` 회복 → C3 active까지 전 구간 **active fg GC = 0**, `day_waf = 1.160`.

10. **Q10 (`notrim` 정책의 높은 WAF 원인과 TV 수명 영향)**:
    `notrim`([notrim/summary.txt](logs/l3/notrim/summary.txt))은 active 중 fg GC가 0회였음에도 하루 호스트 쓰기 219 MB에 대해 NAND **1,325 MB**를 기록해 **`day_waf = 6.061`**이 되었다. 삭제된 `cache.bin`, 구 `ota_cur.bin`, 구 EPG 파일이 모두 eMMC에 valid로 남아 **GC victim 평균 `u = 0.825`**에 달했고, 하루 동안 무려 **318개의 bg GC + 17개의 standby fg GC**로 **282,887 unit(1,105 MB)**의 유효/죽은 데이터를 반복 복사했기 때문이다(제안 정책의 8,675 unit 대비 **32.6배**). 게다가 standby 25초 내내 GC를 돌려도 `free_blocks`가 26에 한 번도 도달하지 못했다(19, 17, 16).
    강의 수명식(32 GB × 1,000 P/E = 32 TB, 일 3 GB 호스트 쓰기)을 적용하면:
    - 제안 정책 (`WAF 1.160`): $\frac{32{,}000}{3 \times 1.160 \times 365} \approx \mathbf{25.2\text{년}}$
    - `notrim` (`WAF 6.061`): $\frac{32{,}000}{3 \times 6.061 \times 365} \approx \mathbf{4.8\text{년}}$ (5배 이상 단축, TV 기대 수명 미달)

11. **Q11 (`standby` 말미 OTA 정책의 영향, bg GC 회복 시간 계산, 규칙 위반)**:
    `ota_late`([ota_late/tvmaintd.log](logs/l3/ota_late/tvmaintd.log))는 `22.04 s`(`left_s = 3.0 s`)에 OTA를 시작해 `24.07 s`(2.0 s 소요, 잔여 `1.0 s`)에 마쳤다.
    - **무엇이 악화되었고 왜 active fg GC는 0으로 버텼는가**: `left_s < 2.0 s`라 OTA 직후 `fstrim`을 실행하지 못했고, C1 active 시작 시 `free_blocks`가 제안 정책의 26개가 아니라 **11개(44 MB)**에 불과했다. EPG 40 MB 기록 후 C1 active 종료 시 `free_blocks = 3`(`gc_low = 2` 바로 위, `bkops = 2`)까지 떨어져 fg GC 직전까지 몰렸다. 그럼에도 `free_blocks`가 `2`가 아니라 `11`까지 회복될 수 있었던 이유는, 초기 `fstrim`으로 이미 비워 둔 `cache.bin` 잔여 블록들의 `u`가 매우 낮았기 때문(`c1stb_u = 0.066`)이다.
    - **victim `u`로 계산한 bg GC 회복 시간**: `u = 0.066`이면 블록당 복사량 $\approx 68$ unit(17개 16 KB 페이지)으로, 2-die 병렬 program(~8–10 ms) + erase(3 ms) ≈ **12–14 ms/블록**에 불과하다. 따라서 OTA 종료(`24.07 s`) 후 `bg_idle_ms = 1.0 s` 대기 직후 0.1~0.2 s 남짓한 짧은 틈에 9개 블록을 빠르게 지워 `free = 2 → 11`로 올렸다(24개 전부 채우는 데는 idle 1.0 s + ~0.35 s ≈ **1.35 s** 필요).
    - **OTA가 예상보다 길어질 때 위반되는 제품 규칙**: 만약 초기 free 블록이 부족했거나 장치 지연이 늘어 OTA가 3.0 s를 넘겨 active 구간(`25.07 s`)까지 이어졌다면 **`RULE OTA still running in active`** 제품 규칙을 위반한다(강의 76쪽: active 중 OTA 쓰기가 앱 실행 읽기와 직접 경합).

12. **Q12 (실제 webOS 보드에서의 `maint_view` 출처와 얻을 수 없는 값)**:

    | `maint_view` 필드 | 실제 webOS / Linux 출처 | 획득 가능 여부 |
    | --- | --- | --- |
    | `standby`, `left_s`, `cycle`, `ncycles` | webOS Power/Screen Manager(화면 꺼짐/대기 모드 상태). 단, 사용자가 언제 TV를 다시 켤지(`left_s`)는 **미래값이므로 정확히 알 수 없고** 야간 사용 패턴 통계로만 추정 | `standby`: 가능 / `left_s`: **불가(추정만)** |
    | `bkops` | `mmc extcsd read /dev/mmcblk0`의 **`EXT_CSD BKOPS_STATUS[246]`** (0~3) | 가능 |
    | `free_blocks`, `gc_low`, `gc_high` | **실제 eMMC에서 획득 불가** (FTL 내부 비공개 상태; `PRE_EOL_INFO[267]`은 수명 경고용 예비 블록 비율이지 현재 free block pool 개수가 아님) | **불가 (`emmcsim` 전용)** |
    | `ota`, `ota_mb`, `ota_last_s` | webOS Software Update(OTA) 서비스 상태·메타데이터·이전 다운로드 이력 | 가능 |
    | `deleted_mb`, `since_fstrim_s`, `fstrim_running` | 앱/캐시 매니저의 삭제 누적량(또는 `statvfs` free block 변화량), `systemd` `fstrim.timer` / 유지보수 데몬 자체 기록 | 가능 |

---

## DFTL 및 정전 복구 분석 (Section 8)

### 13. `cmt_kb` 0 / 128 / 32 KB 측정 (OP 10%, uniform random 512 MB, `r1 / r2`)

| `cmt_kb` | CMT hit rate | `waf` (`r1 / r2`) | `waf_gc` (`(host+gc)/host`) | `u` | `map_blocks` | `units_host` | `units_gc` (`r1`) | `map_writes` (`= units_map`, `r1 / r2`) | `map_reads` (`r1`) | `dirty_evict` | 원본 로그 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 KB (전체 SRAM) | — | **6.77 / 6.77** | 6.77 | 0.852 | 0 | 131,072 | 755,698 | **0 / 0** | 0 | 0 | [dftl0.raw](logs/l1/dftl0.raw), [r2](logs/l1/dftl0-r2.raw) |
| 128 KB (16,384 ent) | 13.27% | **10.02 / 10.04** | **8.20** | 0.878 | **2** | 131,072 | 943,131 | **238,981 / 238,506** | 353,722 | 4 / 11 | [dftl128.raw](logs/l1/dftl128.raw), [r2](logs/l1/dftl128-r2.raw) |
| 32 KB (4,096 ent) | 3.84% | **10.07 / 10.03** | **8.22** | 0.878 | **2** | 131,072 | 946,188 | **242,725 / 240,848** | 369,939 | 2 / 2 | [dftl32.raw](logs/l1/dftl32.raw), [r2](logs/l1/dftl32-r2.raw) |

- **WAF 증가의 두 가지 원인 분해 (`6.77 → 10.02~10.07`, 총 +48%)**:
  1. **간접 OP 감소(`+1.43` WAF)**: `cmt_kb > 0`이면 translation page 저장용으로 **`map_blocks = 2`개**가 물리 블록에서 빠진다(`full_data_blocks: 138 → 136`). OP 10%의 실효 여유 ~10.5 블록 중 2 블록이 줄면서 데이터 GC victim의 `u`가 `0.852 → 0.878`로 올라 `waf_gc`만 `6.77 → 8.20`으로 뛰었다.
  2. **직접 translation page 쓰기(`+1.82 ~ +1.85` WAF)**: `units_map / units_host = 238,981 / 131,072 = 1.82` (`cmt=128`), `242,725 / 131,072 = 1.85` (`cmt=32`)가 추가되어 합계 `8.20 + 1.82 = 10.02`가 된다.
- **translation page 1회 기록당 반영되는 dirty entry 수**:
  - 512 MB는 총 $131{,}072 / 512 = 256$개의 translation page로 구성된다.
  - 측정 구간 총 매핑 변경 횟수는 `units_host + units_gc` = `1,074,203` (`cmt=128`), `1,077,260` (`cmt=32`)이며, 이를 `map_writes`로 나누면:
    - `cmt=128`: $1{,}074{,}203 / 238{,}981 \approx \mathbf{4.50\text{ entry / translation page}}$ (512 entry 중 **0.88%**)
    - `cmt=32`: $1{,}077{,}260 / 242{,}725 \approx \mathbf{4.44\text{ entry / translation page}}$ (512 entry 중 **0.87%**)
  - 랜덤 쓰기에서는 GC 1회(~900 valid unit 이동)가 256개 translation page의 90% 이상을 고르게 건드리므로, `dftl.c`의 `writeback()`이 해당 페이지의 dirty CMT entry를 함께 플러시해 `cmt_dirty_evict`는 2~11회에 그치고 대신 GC가 대부분의 `map_writes`(~228–231 page/GC round)를 주도한다. 결과적으로 128 KB와 32 KB 모두 full page map 대비 **WAF 약 +48% (+3.25)**와 **약 35만~37만 회의 추가 translation page read** 비용을 치른다(강의 49·51쪽의 메모리 vs I/O 트레이드오프).
- *(참고: `dftl128`에서 `bad_picks=2, lost_units=0`이 관측되었는데, [ftl.c](src/emmcsim/ftl.c#L291-L310)에서 `ftl_erase()`가 `dftl_gc_done()`을 내부 호출해 `S_MAP`이 방금 지워진 victim 블록을 즉시 `B_OPEN`으로 재할당할 경우, 호출부 `gc_round()`의 `blk[b].state != B_FREE` 검사가 이를 오탐하는 starter 코드 동작 때문이며 데이터 손실은 0이다.)*

### 14. 실제 FTL의 GC 중 정전 복구 순서와 `gc_clean` 대응 (강의 50쪽)

실제 DFTL에서 데이터 블록 GC(Case 1)는 **① valid 데이터 복사 → ② 새 translation page 기록 → ③ GTD/CMT 갱신(체크포인트) → ④ victim 블록 erase** 순서를 반드시 지켜야 한다.

| 정전 발생 시점 | NAND에 이미 영속화되어 있어야 할 것 | 복구 방법 및 상태 |
| --- | --- | --- |
| **① 복사 중 / 복사 직후** (새 translation page 기록 전) | 원본 victim 블록의 valid 데이터(+OOB의 LPN)와 기존 translation page(+GTD 체크포인트) | 확정 매핑은 여전히 원본 victim을 가리키며 victim이 지워지지 않았으므로 원본에서 정상 복구. 부분 복사본은 미참조 고아 페이지로 무시 |
| **② 새 translation page 기록 직후** (GTD 갱신 전) | ①의 복사된 데이터 페이지(+OOB) **전부** + 새 translation page(+OOB의 `mvpn`/순번) | 재부팅 시 translation 블록 스캔으로 최신 translation page를 찾아 GTD를 재구성 → 복사된 새 데이터 위치를 안전하게 참조 |
| **③ GTD·CMT 갱신 직후** (victim erase 전) | ①의 복사 데이터 + ②의 새 translation page + (필요 시) GTD 체크포인트 | 휘발성 SRAM의 GTD·CMT는 사라지지만 체크포인트 + 최신 translation 블록 스캔으로 재구성 완료. 옛 victim은 더 이상 참조되지 않음 |
| **④ victim erase 완료 후** | ①의 복사 데이터 + ②의 새 translation page + 복구 가능한 GTD | 완전 일관 상태. 지워진 victim은 free 블록으로 재사용 가능 |
| *(잘못된 순서)* **복사/매핑 영속화 전 erase** | *(없음 — 원본 소실)* | 확정 매핑이 지워진 페이지(`0xFF`)를 가리켜 **복구 불가능한 데이터 손실** |

- **`gc_clean`과의 대응**: Level 1의 `gc_clean(b)`는 모든 valid unit에 대해 `ftl_copy_unit(b, i)`(① 데이터 복사 및 매핑 갱신 예약)를 끝낸 뒤 마지막에 `ftl_erase(b)`(② `dftl_gc_done()`으로 translation page 기록 + ④ 블록 erase)를 호출한다. Q4 실험에서 이 순서를 뒤집었을 때 38,603개 unit이 영구 유실(`0xFF`)된 것이 바로 위 표의 마지막 행에 해당한다.

---

## Final Check-Off 예측 및 실측 검증 (Section 12)

| # | 변경 조건 | 사전 예측 | 실측 결과 | 해석 및 원본 로그 |
| --- | --- | --- | --- | --- |
| 1 | OP 7%, uniform, `gc_low` 2 → 6 | 여유 블록이 ~6.5 → ~2.5개로 급감해 `u` 급상승, WAF 2배 이상 증가 | WAF **10.48 → 25.98** (`u`: `0.905 → 0.962`, fg GC `1,342 → 3,326`) | spare 9개 중 6개가 free pool에 묶여 full 블록 130개에 128개 분량의 valid가 몰림(`1/(1-0.9615) = 25.97`). [gclow2](logs/l1/checkoff-gclow2.raw), [gclow6](logs/l1/checkoff-gclow6.raw) |
| 2 | Hot/Cold 90/10, CB에서 `age` 제거 (`1 − u`만 사용) | `1 − u` 최대화는 최소 valid(greedy)와 단조 동치이므로 greedy와 동일한 WAF | WAF **6.88** (`u = 0.855`), greedy `6.90/6.95`와 사실상 동일 (CB `5.46` 이득 소멸) | `age`가 없으면 hot/cold 구분 불가, 정확히 greedy로 퇴화. [cb-noage](logs/l1/checkoff-cb-noage.raw) |
| 3 | Level 2 캐시 스토어 1-stream 병합 (`WBUF=4MB`) | hot/cold 혼합으로 compaction 복사 증가 → `app_wa`·`device_waf` 모두 상승 | `app_wa` **1.159 → 1.333** (복사 `46.8 → 103.7 MB`), `device_waf` **1.165 → 1.235**, `e2e` **1.376 → 1.678** | 2-stream 대비 compaction 복사 2.2배 증가, eMMC victim `u`도 `0.187 → 0.237`로 상승. [mine](logs/l2/mine.out), [wbuf4m-s1](logs/l2/wbuf4m-s1.out) |
| 4 | Level 3에서 Cycle 1 OTA 직후 `fstrim`만 제거 | 구 OTA(96 MB)가 미-TRIM이라 WAF 상승 및 다음 active `free_blocks` 감소 예상 | `day_waf` **1.160 → 1.101**, C1 active 시작 `free_blocks` **26 유지**, fg GC **0** | **예측과 달랐던 이유**: `t=0`의 초기 `fstrim`이 이미 `cache.bin`(~240 MB ≈ 60 block)을 TRIM해 두어 OTA 후에도 빈 블록 여유가 충분했고, 구 OTA 96 MB는 Cycle 2 standby 시작 시점에 TRIM되어 오히려 C2 standby bg GC의 `u`를 낮췄다(`d_gc: 8,675 → 5,408`). 만약 초기 미사용 공간이 96 MB 미만이었다면 예측대로 WAF와 `free_blocks`가 악화된다. [no_post_ota_trim](logs/l3/checkoff_no_post_ota_trim/summary.txt) |
| 5 | Level 3 `bg_idle_ms` 1000 → 300 ms | `epgwriter`가 1 s마다 `fdatasync`하므로 active 중 ~0.8 s 빈틈에 bg GC가 작동해 `free` 유지 | C1/C2/C3 active 중 **bg GC 14 / 12 / 10회** 실행, active 끝 `free_blocks` **26 / 26 / 25** 유지(기존 16/16/15), `day_waf` **1.160 → 1.202**, burst `p90 42.4 / max 43.3 ms` | active 중 유휴 틈에서 auto BKOPS가 실행되어 `free`를 계속 채웠으나, C3 standby `fstrim` 전에 삭제된 EPG 블록을 먼저 건드려 `day_waf`가 소폭(+0.04) 상승했다. [bg300](logs/l3/checkoff_bg300/summary.txt) |

---

## AI 사용 내역

AI 도구를 활용해 Level 1–3 정책 구현 초안 작성, 반복 실험 자동화 스크립트 및 로그 요약·타임라인 플롯 스크립트([analysis/summarize.py](analysis/summarize.py), [analysis/plot_day.py](analysis/plot_day.py))를 작성했다.
검증 과정에서 다음 항목들을 직접 원본 코드·로그와 대조해 확인·수정했다:
1. DFTL(`cmt_kb=128`) 실행 시 `emmcctl stat`에 `bad_picks=2`가 표시된 문제를 두고 `gc.c` 버그로 단정하지 않고 [ftl.c](src/emmcsim/ftl.c#L291-L310)를 추적해 `ftl_erase()` 내부의 `dftl_gc_done()`이 방금 지운 블록을 `S_MAP`에 재할당하면서 `gc_round()`의 `B_FREE` 검사에 걸리는 현상(`lost_units=0`)임을 확인했다.
2. Check-off #4(OTA 직후 `fstrim` 제거)에서 초기 예측(WAF 상승·`free_blocks` 감소)과 달리 실측이 `day_waf=1.101`, `free_blocks=26`으로 나온 이유를 `c1-standby-0/1.raw`와 `tvmaintd.log`로 역추적해, 초기 `cache.bin` 240 MB TRIM 잔여분과 Cycle 2 시작 시점의 지연 TRIM 효과를 정량적으로 규명했다.
