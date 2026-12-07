# Assignment 12 · FTL GC, 앱 캐시 저장소, TV 스토리지 관리 정책

과제 명세는 [LG_Assignment12_Final_FTL.docx](../LG_Assignment12_Final_FTL.docx)에 있으며, 예측·측정·분석·Check-off 결과는 [기술 보고서(report.md)](report.md)에 정리했다.

- **최고 완료 수준**: **Level 3** (Level 1 [l1-check.txt](logs/l1-check.txt) **PASS**, Level 2 [l2-check.txt](logs/l2-check.txt) **PASS**, Level 3 [l3-check.txt](logs/l3-check.txt) **PASS**, DFTL/Power-Loss 및 Check-off 5종 완료)
- **수정한 과제 파일 (3개)**:
  - Level 1: [src/emmcsim/gc.c](src/emmcsim/gc.c) — greedy / cost-benefit victim 선택, valid unit 복사 후 erase, dynamic & static wear leveling
  - Level 2: [src/apps/cachestore.c](src/apps/cachestore.c) — `WBUF=4MB` 블록 정렬 쓰기, hot/cold 2-stream 분리, cost-benefit 세그먼트 compaction
  - Level 3: [src/apps/maintpolicy.c](src/apps/maintpolicy.c) — `standby` 전용 `fstrim` + auto BKOPS 유휴 대기 + OTA 스케줄링 정책
- **비교 정책 및 분석 스크립트**: [analysis/](analysis/) (`predictions.md`, `maintpolicy_notrim.c`, `maintpolicy_ota_late.c`, `maintpolicy_no_post_ota_trim.c`, `tvday_bg300.sh`, `summarize.py`, `plot_day.py`)

## 실행 환경

- 커널: `Linux 7.3.6-arch1-2` (x86_64)
- 도구: `nbdkit 1.48.0`, `nbd-client 3.27.1`, `fio 3.43`, `blktrace 1.3.0`, `python-matplotlib 3.11.2`
- CPU / 메모리: `nproc = 18`, `MemAvailable ≈ 7.5 GB`

## 빌드 및 실행 명령

```bash
cd Week12/Assignment12/FTL
make
bash check_env.sh
source tools/params.sh

# 자동 확인 (Level 1 ~ 3)
sudo bash tools/l1_check.sh | tee logs/l1-check.txt
sudo bash tools/l2_check.sh | tee logs/l2-check.txt
sudo bash tools/l3_check.sh | tee logs/l3-check.txt

# Level 1 및 DFTL 실험
for op in 7 15 28 50; do
  sudo bash tools/l1_run.sh op$op-greedy 1 random op_pct=$op gc_policy=greedy
done
sudo bash tools/l1_run.sh zoned-greedy 2 "$L1_ZONE" op_pct=$L1_OP gc_policy=greedy
sudo bash tools/l1_run.sh zoned-cb     2 "$L1_ZONE" op_pct=$L1_OP gc_policy=cb
sudo bash tools/l1_run.sh half-nowl    4 zoned:100/50:0/50 op_pct=$L1_OP gc_policy=cb wl=0
sudo bash tools/l1_run.sh half-wl      4 zoned:100/50:0/50 op_pct=$L1_OP gc_policy=cb wl=1 wl_gap=$L1_GAP
sudo bash tools/l1_run.sh dftl0   1 random op_pct=$L1_OP
sudo bash tools/l1_run.sh dftl128 1 random op_pct=$L1_OP cmt_kb=128
sudo bash tools/l1_run.sh dftl32  1 random op_pct=$L1_OP cmt_kb=32
python3 tools/plot.py blocks logs/l1/half-nowl-blocks.csv logs/l1/half-nowl.png
python3 tools/plot.py blocks logs/l1/half-wl-blocks.csv   logs/l1/half-wl.png

# Level 2 실험
sudo bash tools/l2_run.sh cachebench_inplace discard base
sudo bash tools/l2_run.sh cachebench discard mine
sudo bash tools/l2_run.sh cachebench nodiscard mine-nodiscard

# Level 3 실험 및 타임라인
sudo bash tools/l3_run.sh mine
python3 analysis/plot_day.py logs/l3/check logs/l3/timeline-proposed.png "Level 3 Proposed Policy Timeline"

# 전체 요약
python3 analysis/summarize.py
```
