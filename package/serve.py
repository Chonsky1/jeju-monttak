"""run.bat이 부르는 실행기 (설계_기능명세.md F9).

127.0.0.1에서만 waitress로 서버를 켠다. 8000번이 차 있으면 빈 포트를 쓰고, 서버가 뜨면 브라우저를 연다.
bat에서 포트 찾기·대기를 하면 따옴표 처리가 복잡해져 Python으로 옮겼다.
"""
import socket
import threading
import time
import webbrowser

from waitress import serve

from backend.web.wsgi import application

HOST = "127.0.0.1"  # 이 PC 밖에서는 접속할 수 없게


def free_port(preferred=8000):
    with socket.socket() as s:
        try:
            s.bind((HOST, preferred))
        except OSError:
            s.bind((HOST, 0))  # 운영체제가 빈 포트를 고른다
        return s.getsockname()[1]


def open_when_ready(url, port, tries=50):
    for _ in range(tries):
        with socket.socket() as c:
            if c.connect_ex((HOST, port)) == 0:
                webbrowser.open(url)
                return
        time.sleep(0.2)


if __name__ == "__main__":
    port = free_port()
    url = f"http://{HOST}:{port}/"
    print(f"가게 건강검진이 켜졌습니다: {url}")
    print("브라우저가 열리지 않으면 위 주소를 Chrome이나 Edge에 붙여 넣어 주세요.")
    print("이 창을 닫으면 프로그램이 꺼집니다.")
    threading.Thread(target=open_when_ready, args=(url, port), daemon=True).start()
    serve(application, host=HOST, port=port, threads=4)
