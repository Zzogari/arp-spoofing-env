# ARP 스푸핑 실습환경 구축 가이드 (VMware · A안)

> 사이버보안개론 11분반 3조 — **실습환경 구축** 파트
> 기준 문서: 팀 통합 자료 "ARP 스푸핑 중간자 공격 및 방어 — 통합 자료"
> 구성 결정: **VMware Workstation + LAN Segment**, **A안(서버가 게이트웨이 역할)**,
> 주소 체계 **192.168.100.0/24**

이 문서대로 하면 처음 하는 학생도 동일한 실습환경을 재현할 수 있습니다.
(교수님 피드백: "처음 하는 학생도 안정적으로 재현 가능해야 한다")

---

## 0. 전체 구성도

```
        VMware LAN Segment "arplab" (192.168.100.0/24, 외부 인터넷 완전 차단)
   ┌──────────────────────────────────────────────────────────────┐
   │   login-server (게이트웨이 역할)   attacker          victim     │
   │      192.168.100.1               192.168.100.10   192.168.100.20 │
   │   HTTP 로그인 서버(:80)          arp_attack.py      arp_guard.py  │
   │                                  (공격 담당)        (방어·노건호)  │
   └──────────────────────────────────────────────────────────────┘
```

| 역할 | IP | MAC(예시) | 담당 | 올라가는 것 |
|---|---|---|---|---|
| login-server (게이트웨이 역할) | 192.168.100.1 | 00:50:56:00:00:01 | **실습환경(나)** | `login_server.py` + systemd |
| attacker | 192.168.100.10 | 00:50:56:00:00:10 | 공격 | `arp_attack.py`, tcpdump/Wireshark |
| victim | 192.168.100.20 | 00:50:56:00:00:20 | 방어(노건호) | `arp_guard.py`, 브라우저/curl |

> A안에서는 victim이 실제로 프레임을 보내는 상대가 **서버**이므로, 이론의
> "게이트웨이" 자리를 서버(192.168.100.1)가 대신합니다. 공격/방어(정적 ARP)/
> 탐지 대상도 모두 이 서버 항목입니다.
>
> MAC은 통합 자료의 Wireshark 검증 지표와 맞추기 위한 **예시값**입니다. VMware
> VM 설정의 네트워크 어댑터 → Advanced에서 수동 지정하거나(00:50:56:00:00:00~
> 범위 유효), 자동 할당 후 실제 값을 기록해 표를 갱신하면 됩니다.

---

## 준비. Windows 호스트 세팅 (VMware Workstation)

집 데스크탑(Windows/x86)에서 환경을 만든다. 팀원 노건호 님과 동일한
VMware Workstation 17을 쓰므로 `.ova` 가 서로 호환된다.

1. **BIOS에서 가상화 활성화** — 안 켜져 있으면 64비트 VM이 안 뜬다.
   - 재부팅 → BIOS 진입 → **AMD SVM Mode**(또는 SVM/Virtualization)를 **Enabled**로.
   - 확인: Windows **작업 관리자 → 성능 → CPU**에 "가상화: 사용"으로 표시.
2. **VMware Workstation Pro 17 설치** — 개인용은 **무료**(Broadcom 계정으로 다운로드).
3. (충돌 시) **Hyper-V / 코어 격리(메모리 무결성) 끄기** — 최신 17.5+는 공존하지만,
   VM이 느리거나 안 켜지면 Windows 기능에서 Hyper-V를 끄고 재부팅.
4. **Ubuntu 22.04 Desktop ISO** 다운로드 (ubuntu.com).
5. 리소스 배분 가이드(32GB 기준): VM당 RAM 2~4GB, CPU 2코어면 충분. 3대 동시 OK.

---

## 1. 베이스 VM 1대 만들기 (공통 뼈대)

3대를 따로 설치하지 말고, **1대를 잘 만든 뒤 복제(Clone)**하면 빠르고 일관됩니다.

1. Ubuntu 22.04 Desktop(또는 Server) ISO로 VM 1대 생성 (RAM 2GB, 디스크 20GB면 충분)
2. 설치 후 업데이트 및 공통 도구:
   ```bash
   sudo apt update && sudo apt install -y net-tools tcpdump python3-pip
   # 공격 VM에서만 쓸 scapy는 attacker 복제본에서 설치: pip3 install scapy
   ```
3. `python3 --version` 로 Python 3 존재 확인 (Ubuntu 기본 포함)

> 이 시점의 VM을 **베이스 스냅샷**으로 찍어두면 되돌리기 편합니다.

---

## 2. LAN Segment(완전 격리망) 만들기 — ★ 핵심

이 단계가 "실제 네트워크를 건드리지 않음"을 보장하는 안전장치입니다.

1. VMware Workstation 상단 메뉴 **VM → Settings → Network Adapter** 선택
2. 연결 방식을 **LAN Segment** 로 변경 (NAT·Bridged·Host-only ❌)
   - Host-only도 호스트 PC가 같은 망에 붙어 완전 격리가 아니므로 쓰지 않습니다.
3. 오른쪽 **LAN Segments...** 버튼 → **Add** → 이름 `arplab` 생성 후 선택
4. 세 VM 모두 같은 `arplab` LAN Segment에 연결
5. (NAT 어댑터가 추가로 붙어 있다면 **제거**해 외부 경로를 완전히 끊습니다)

> 결과: 세 VM은 서로만 통신하고, 인터넷/호스트와는 완전히 분리됩니다.

---

## 3. VM 3대로 복제 + 고정 IP

LAN Segment엔 DHCP가 없으므로 **고정 IP**를 직접 넣습니다. (`netplan/` 폴더 제공)

1. 베이스 VM을 **Full Clone**으로 3개 복제 → 이름: `server`, `attacker`, `victim`
2. 각 VM에서 인터페이스 이름 확인:
   ```bash
   ip a          # 보통 ens33 — 다르면 netplan 파일의 ens33을 실제 이름으로 수정
   ```
3. 역할별 netplan 파일을 `/etc/netplan/01-netcfg.yaml` 로 복사 후 적용:
   ```bash
   # server VM   → 192.168.100.1
   sudo cp netplan/01-server.yaml   /etc/netplan/01-netcfg.yaml && sudo netplan apply
   # attacker VM → 192.168.100.10
   sudo cp netplan/01-attacker.yaml /etc/netplan/01-netcfg.yaml && sudo netplan apply
   # victim VM   → 192.168.100.20
   sudo cp netplan/01-victim.yaml   /etc/netplan/01-netcfg.yaml && sudo netplan apply
   ```
4. 연결 확인 (세 VM이 서로 ping 되어야 함):
   ```bash
   ping -c2 192.168.100.1    # server
   ping -c2 192.168.100.10   # attacker
   ping -c2 192.168.100.20   # victim
   ```

> 기존 `/etc/netplan/`에 다른 `*.yaml`이 있으면 충돌할 수 있으니, 그 파일은
> 지우거나 `.bak`으로 바꿔 하나만 남기세요.

---

## 4. 서버 VM에 HTTP 로그인 서버 설치 (부팅 자동 실행)

평문 비밀번호 캡처(통합 자료 4-1 하이라이트)의 **대상 사이트**입니다.

```bash
# server VM(192.168.100.1)에서
sudo cp server/login_server.py        /opt/login_server.py
sudo cp server/login-server.service   /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now login-server
systemctl status login-server          # active(running) 확인
```

확인: 같은 망의 다른 VM 브라우저에서 `http://192.168.100.1/` 접속 시
실습용 로그인 폼이 떠야 합니다. (주소창에 자물쇠 없음 = HTTP)

> 서버가 받은 평문 계정 로그를 실시간으로 보려면:
> `journalctl -u login-server -f`

---

## 5. 동작 검증 (환경이 완성됐는지 최종 확인)

| 확인 항목 | 방법 | 기대 결과 |
|---|---|---|
| 격리 | server에서 `ping -c2 8.8.8.8` | **실패**(외부 차단)가 정상 |
| 내부 통신 | 3대 서로 `ping` | 성공 |
| 고정 IP | 각 VM `ip a` | .1 / .10 / .20 |
| 로그인 서버 | victim 브라우저로 `http://192.168.100.1/` | 로그인 폼 표시 |
| 평문 흐름 | victim에서 로그인 → server `journalctl -u login-server -f` | 아이디·비번 평문 수신 |

여기까지 되면 공격(arp_attack.py)·방어(arp_guard.py) 팀원이 바로 실습을 얹을 수 있습니다.

---

## 6. `.ova`로 배포 (재현성)

완성된 환경을 다른 학생/조원이 설정 없이 그대로 쓰도록 내보냅니다.

1. VM 종료 후 **File → Export to OVF** 로 각 VM을 `.ova`로 내보내기
   (또는 3대를 묶어 배포)
   > ⚠ `.ova`는 용량이 커서(수 GB) 깃허브엔 올리지 않습니다. 이 레포에는
   > 스크립트·설정·가이드만 두고, 완성된 `.ova`는 구글드라이브·USB로 별도 공유.
2. 받는 쪽: **File → Open** 으로 `.ova` 가져오기
3. ⚠ 가져오기 후 반드시 재확인 (이 설정들은 이전되며 자주 깨짐):
   - 네트워크 어댑터가 **LAN Segment `arplab`** 인지
   - 고정 IP(.1/.10/.20)가 유지됐는지 (`ip a`)
   - 서버 VM에서 `login-server` 서비스가 active인지
4. VMware↔VirtualBox 간 `.ova` 이동은 네트워크 설정이 깨지기 쉬우므로,
   **배포도 VMware로 통일**합니다.

---

## 7. 윤리·법적 고지 (반드시 명시)

> 본 실습의 모든 공격 행위는 **격리된 가상 네트워크 내부에서만** 수행한다.
> 실제 네트워크(학교망·기숙사망·공용 와이파이 등)나 타인의 기기를 대상으로 한
> ARP 스푸핑·트래픽 가로채기는 **통신비밀보호법·정보통신망법 위반 소지가 있는
> 범죄**이며, 어떤 경우에도 시도해선 안 된다.
> 실습용 로그인 페이지는 특정 기관을 사칭하지 않는 가짜 페이지이며, 입력된
> 계정은 외부로 전송·저장되지 않는다.

---

## 파일 구성

```
arp-lab-env/
├─ README.md                     이 가이드(구축 전 과정)
├─ server/
│  ├─ login_server.py            실습용 HTTP 평문 로그인 서버(의존성 없음)
│  └─ login-server.service       부팅 자동 실행 systemd 유닛
└─ netplan/
   ├─ 01-server.yaml             server  고정 IP (192.168.100.1)
   ├─ 01-attacker.yaml           attacker 고정 IP (192.168.100.10)
   └─ 01-victim.yaml             victim  고정 IP (192.168.100.20)
```
