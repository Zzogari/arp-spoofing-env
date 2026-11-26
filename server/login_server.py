#!/usr/bin/env python3
# =========================================================================
#  login_server.py  —  실습용 HTTP(평문) 로그인 서버
#  사이버보안개론 11분반 3조 — "실습환경 구축" 파트
#
#  목적 (이론 4-1 / 4-2 "하이라이트 장면")
#    오늘날 대부분의 사이트는 HTTPS라 트래픽을 가로채도 내용이 안 보인다.
#    "평문 비밀번호가 그대로 노출되는" 장면을 보여주기 위해, 의도적으로
#    HTTP(암호화 없음)로만 동작하는 로그인 사이트를 실습망에 직접 세운다.
#    이 서버가 A안 구성에서 '게이트웨이 역할' 호스트가 된다.
#
#  ⚠ 이 페이지는 '실습용 가짜 로그인 페이지'다.
#    - 실제 기관·서비스를 사칭하지 않는다(브랜드·로고·도메인 없음).
#    - 외부 인터넷과 분리된 격리 실습망(VMware LAN Segment) 안에서만 띄운다.
#    - 입력된 계정은 어디로도 전송·저장되지 않으며, "서버가 평문으로 받았다"는
#      사실을 보여주기 위해 화면/로그에만 표시한다.
#
#  의존성: 없음 (Python 3 표준 라이브러리만 사용) → 깨끗한 Ubuntu에서 바로 실행
#
#  실행
#    sudo python3 login_server.py           # 80번 포트(기본)
#    python3 login_server.py --port 8080    # 비특권 포트로 실행
#
#  관찰 포인트
#    attacker VM에서 공격 중 아래로 평문 로그인이 그대로 보인다:
#      sudo tcpdump -i <iface> -A host <victim_ip> and port 80
# =========================================================================
import argparse
import html
import logging
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

LOG_FILE = "login_server.log"
logging.basicConfig(
    filename=LOG_FILE, level=logging.INFO,
    format="%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S",
)

PAGE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>실습용 로그인 (HTTP)</title>
<style>
 body{{font-family:system-ui,AppleGothic,sans-serif;background:#f3f4f6;margin:0}}
 .box{{max-width:360px;margin:7vh auto;background:#fff;padding:28px 26px;
       border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.08)}}
 h1{{font-size:18px;margin:0 0 4px}}
 .warn{{background:#fff7ed;border:1px solid #fdba74;color:#9a3412;
        font-size:12px;padding:8px 10px;border-radius:8px;margin:10px 0 18px}}
 label{{display:block;font-size:13px;color:#374151;margin:12px 0 4px}}
 input{{width:100%;box-sizing:border-box;padding:10px;border:1px solid #d1d5db;
        border-radius:8px;font-size:14px}}
 button{{width:100%;margin-top:18px;padding:11px;border:0;border-radius:8px;
         background:#2563eb;color:#fff;font-size:15px;cursor:pointer}}
 .foot{{font-size:11px;color:#9ca3af;text-align:center;margin-top:16px}}
 .result{{font-size:14px;line-height:1.6}}
 code{{background:#f3f4f6;padding:2px 6px;border-radius:6px}}
</style></head><body>
<div class="box">
<h1>🔓 실습용 로그인 (HTTP·비암호화)</h1>
<div class="warn">⚠ ARP 스푸핑 실습용 <b>가짜 페이지</b>입니다. 실제 계정을
 입력하지 마세요. 입력값은 평문으로 전송되어 중간자에게 노출되는 것을
 보여주기 위한 것입니다.</div>
{body}
</div></body></html>"""

FORM = """<form method="POST" action="/login">
 <label>아이디</label>
 <input name="username" autocomplete="off" placeholder="예: student01">
 <label>비밀번호</label>
 <input name="password" type="password" autocomplete="off" placeholder="아무 값">
 <button type="submit">로그인</button>
</form>
<div class="foot">http:// (자물쇠 없음) — 주소창을 보여주며 설명하기 좋음</div>"""


def result_body(user, pw, client):
    return ("""<div class="result">
 ✅ 서버가 로그인 정보를 <b>평문으로</b> 수신했습니다.<br><br>
 · 아이디: <code>{u}</code><br>
 · 비밀번호: <code>{p}</code><br>
 · 보낸 곳: <code>{c}</code><br><br>
 이 값은 HTTP 본문에 그대로 담겨 전송되었으므로, 중간자(attacker)의
 tcpdump/Wireshark에도 <b>동일하게</b>보입니다. 이것이 "왜 HTTPS가
 필요한가"의 실증입니다.<br><br>
 <a href="/">← 다시 로그인</a>
</div>""").format(u=html.escape(user), p=html.escape(pw), c=html.escape(client))


class Handler(BaseHTTPRequestHandler):
    server_version = "ARPLab-LoginDemo"

    def _send(self, body_html, code=200):
        page = PAGE.format(body=body_html).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self):
        self._send(FORM)

    def do_POST(self):
        if self.path != "/login":
            self._send(FORM, code=404)
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", "replace")
        form = parse_qs(raw)
        user = (form.get("username") or [""])[0]
        pw = (form.get("password") or [""])[0]
        client = self.client_address[0]
        # 서버가 평문으로 받았음을 증명(화면+로그). 실제 인증/저장은 하지 않음.
        msg = f"[평문 수신] from={client}  username={user!r}  password={pw!r}"
        logging.info(msg)
        print(msg, flush=True)
        self._send(result_body(user, pw, client))

    def log_message(self, fmt, *args):
        # 기본 접근 로그는 조용히(위에서 핵심만 출력)
        pass


def main():
    ap = argparse.ArgumentParser(description="실습용 HTTP 평문 로그인 서버")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=80,
                    help="기본 80 (sudo 필요). 비특권으로 쓰려면 8080 등 지정")
    args = ap.parse_args()

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    banner = f"[*] 실습용 HTTP 로그인 서버 시작 → http://{args.host}:{args.port}/"
    print(banner)
    print("[*] 이 호스트가 A안의 '게이트웨이 역할' 대상입니다. Ctrl+C 로 종료.")
    logging.info(banner)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] 종료합니다.")
        srv.shutdown()


if __name__ == "__main__":
    main()
