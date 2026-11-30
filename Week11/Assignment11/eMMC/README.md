# Assignment 11 · eMMC 내부 I/O 시간

과제 명세는 [LG_Assignment11_Final_Storage.docx](../LG_Assignment11_Final_Storage.docx)에 있다. [기술 보고서](report.md)에 사전 계산, 측정, 각 검사 결과를 정리했다.

최고 완료 수준은 Level 3이다. [Level 1 검사](logs/l1-check.txt), [Level 2 검사](logs/l2-check.txt), [Level 3 검사](logs/l3-check-ts4-64-10.txt)가 모두 PASS였고 reliability 전후 실험도 두 번 수행했다.

| 파일 | 구현 |
| --- | --- |
| [tools/l1_sweep.sh](tools/l1_sweep.sh) | die, plane/page, QLC/DDR52의 14개 설정을 반복 측정 |
| [src/apps/logpolicy.c](src/apps/logpolicy.c) | 크기, 시간, 오류 줄에 따른 로그 배치와 파일·디렉터리 내구성 |
| [src/apps/otapolicy.c](src/apps/otapolicy.c) | chunk별 속도 제한과 읽기 완료 카운터 기반 유휴 시간 확인 |
| [analysis/](analysis/) | 사전 계산, 실행 기록, 원본에서 표 추출, 첫 UI read 추적 |

## 환경과 공통값

실측에는 KVM으로 가속한 QEMU 11.1.3 게스트를 사용했다. 게스트는 2 vCPU, 3 GiB RAM, Arch Linux `7.3.6-arch1-1`, glibc 2.44, nbdkit 1.42.3, nbd-client 3.27.1, fio 3.43, bpftrace 0.27.1이었다. NBD, ext4, BPF tracepoint는 게스트 커널에서 실행했고 호스트와는 실험 작업 디렉터리를 9p로 공유했다. `logs/guest-preflight-*.txt`에서 실행 환경을 확인할 수 있다. 실습 문서의 WSL2 6.6과는 커널과 가상화 방식이 달라 호스트 관측 시간 및 ext4 요청 구성이 달라질 수 있다.

- Level 1 die sweep은 TLC/HS400와 `time_scale=4`, plane/page는 TLC/HS400와 `time_scale=1`이다. QLC/DDR52는 150 µs read, 1,500 µs program, 4,000 µs erase, 104 MB/s, `time_scale=1`이다.
- Level 2는 200 B, 오류 간격 100줄, 최대 100 ms, 64 KiB RAM, `time_scale=1`이다. 배치 비교에서는 오류 없이 k를 1, 4, 16, 64, 256으로 바꿨다.
- Level 3는 burst당 4 KiB 읽기 200개, 500 ms 주기, 256 MiB OTA, `TS=4`로 비교한다. OTA CLI의 크기와 rate는 MiB 및 MiB/s를 사용한다.
- Reliability는 `read_retry_pct=30`, `time_scale=1`로 실행했다. 재기록 뒤 `fio --end_fsync=1`로 마치고 통계를 초기화해 두 read 구간을 따로 기록한다.

## 재현

아래 명령은 전용 실습 VM의 `eMMC/`에서 실행한다. 제공 스크립트는 VM의 `/dev/nbd0`를 연결하고 필요에 따라 포맷한다.

```bash
bash check_env.sh
make
mkdir -p logs
source tools/params.sh
bash analysis/l1_predictions.sh > logs/l1-predictions.csv

sudo bash analysis/run_experiments.sh l1 run1
sudo bash analysis/run_experiments.sh l1 run2
sudo bash analysis/run_experiments.sh l1-check

sudo bash analysis/run_experiments.sh l2 run1
sudo bash analysis/run_experiments.sh l2-check
sudo bash analysis/run_experiments.sh l2 run2

sudo TS=4 bash analysis/run_experiments.sh l3 run1
sudo TS=4 bash analysis/run_experiments.sh l3 run2
sudo TS=4 bash analysis/run_experiments.sh l3-first
sudo TS=4 bash analysis/run_experiments.sh l3-check -c 128 -q 20
sudo TS=4 bash analysis/run_experiments.sh l3-check -c 64 -q 10

sudo bash analysis/run_experiments.sh reliability run1
sudo bash analysis/run_experiments.sh reliability run2
sudo bash analysis/run_experiments.sh checkoff
sudo bash analysis/run_experiments.sh l2-delay
for section in l1 l2 l3 reliability; do
    python3 analysis/summarize.py "$section"
done
mkdir -p logs/figures
python3 analysis/timeline.py logs/l3/run1-quiet-trace.csv logs/figures/quiet-timeline.png \
    502 538 --first-read-ms 510.2642
```

측정 runner는 명령, 커널, 시작 시각과 경과 시간을 `logs/`에 기록한다. `run1`과 `run2`를 다른 이름으로 지정하면 새 결과를 얻는다. OTA 검사의 고정 출력 파일은 설정별 하위 디렉터리에도 보존한다. 현재 게스트에서 쓴 정확한 빌드 옵션은 [빌드 로그](logs/build.txt)에 있다.
