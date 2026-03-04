from picarx import Picarx
import socket
import time

# =========================
# Server config (현재는 여기서 sign을 받아오는 구조)
# =========================
SERVER_HOST = "172.20.10.2"
SERVER_CMD_PORT = 5002

# =========================
# Speed control
# =========================
SPEED_SCALE = 0.6  # 0.6 느리게 / 1.0 기본 / 1.2 빠르게

SPD_FORWARD_CENTER = 45
SPD_FORWARD_SIDE = 40
SPD_FORWARD_UNKNOWN = 50

SPD_STRAIGHT_AFTER_CROSS = 20  # 교차로에서 방향 못 읽었을 때 살짝 직진

SPD_TURN_FORWARD = 20
SPD_TURN_BACKWARD = 20
SPD_TUNE_FORWARD = 5
SPD_BACK_TO_LINE = 40

ANGLE_LEFT = -30
ANGLE_RIGHT = 30
ANGLE_TURN_LEFT = -26
ANGLE_TURN_RIGHT = 25


def spd(x: int) -> int:
    v = int(x * SPEED_SCALE)
    return max(0, min(100, v))


# =========================
# ✅ Global states (필수)
# =========================
prev_on_line = False        # 직전 프레임에 라인을 잡고 있었는지
just_turned_until = 0.0     # 회전 직후 STOP 판정 막는 쿨다운 종료 시각(time.time 기준)


# =========================
# Main track function
# =========================
def track(px: Picarx, th):
    global prev_on_line, just_turned_until
    l, m, r = px.get_grayscale_data()

    # =========================
    # 교차로(정지선) 감지: 3개 센서가 모두 th 초과
    # =========================
    if l > th and m > th and r > th:
        print("[cross] stop line detected")

        # 1) 완전히 정지
        px.stop()
        time.sleep(2.5)

        # 2) 정지 상태에서 sign을 여러 번 읽어 확정
        detected_dir = None  # "turn_left" / "turn_right" / None
        detected_stop = False

        for _ in range(8):  # 8번 * 0.2s = 약 1.6초 동안 시도
            s = request_sign()
            if s:
                s_norm = s.strip().lower()
                print("[cross detect]", s_norm)

                if "turn_right" in s_norm or "turn right" in s_norm:
                    detected_dir = "turn_right"
                    break
                if "turn_left" in s_norm or "turn left" in s_norm:
                    detected_dir = "turn_left"
                    break
                if "stop" == s_norm or "stop" in s_norm:
                    detected_stop = True

            time.sleep(0.2)

        # stop 표지판 처리
        if detected_stop:
            print("[decision] STOP sign detected → wait 4s")
            px.stop()
            time.sleep(4)

        # 4) 방향에 따라 회전 실행
        if detected_dir == "turn_right":
            print("[decision] turn right")
            turn_right(px, th)

        elif detected_dir == "turn_left":
            print("[decision] turn left")
            turn_left(px, th)

        else:
            # 방향 못 읽으면 안전하게 살짝 직진 후 다시 라인 찾기
            print("[decision] no direction -> go straight a bit")
            px.set_dir_servo_angle(0)
            px.forward(spd(SPD_STRAIGHT_AFTER_CROSS))
            time.sleep(0.5)
            px.stop()

        # ✅ 교차로 처리 직후에는 "라인을 잡고 있었다"로 갱신해두면 edge 판정이 더 안정적
        prev_on_line = True

        # 5) 서버 sign 초기화
        reset_sign()
        time.sleep(0.05)
        return

    # =========================
    # 일반 라인트래킹
    # =========================
    on_line_now = (l > th) or (m > th) or (r > th)
    line_lost_now = (l <= th and m <= th and r <= th)
    in_turn_cooldown = (time.time() < just_turned_until)

    print(f"[track] l({l}) m({m}) r({r})", end=" >> ")

    # ✅ "잘 따라가다가" (prev_on_line=True) 갑자기 line_lost로 바뀐 순간에만 STOP
    #    단, 회전 직후 쿨다운 동안은 STOP 금지
    if prev_on_line and line_lost_now and (not in_turn_cooldown):
        print("[STOP] sudden line lost while tracking -> STOP")
        px.stop()
        prev_on_line = False
        return

    # ✅ 여기부터는 원래 트래킹 로직
    if m > th:
        print("forward")
        px.set_dir_servo_angle(0)
        px.forward(spd(SPD_FORWARD_CENTER))

    elif l > th:
        print("left")
        px.set_dir_servo_angle(ANGLE_LEFT)
        px.forward(spd(SPD_FORWARD_SIDE))

    elif r > th:
        print("right")
        px.set_dir_servo_angle(ANGLE_RIGHT)
        px.forward(spd(SPD_FORWARD_SIDE))

    else:
        # line_lost_now 인 상황이지만,
        # - prev_on_line이 True면 위에서 STOP(쿨다운 제외)
        # - prev_on_line이 False면 시작/일시적 상황일 수 있으니 기존대로 진행(원하면 stop으로 바꿔도 됨)
        print("forward? (no line)")
        px.set_dir_servo_angle(0)
        px.forward(spd(SPD_FORWARD_UNKNOWN))

    # ✅ 프레임 끝에서 상태 저장
    prev_on_line = on_line_now


# =========================
# Turn functions
# =========================
def turn_right(px, th):
    global just_turned_until  # ✅ 필수 (전역 갱신)
    print("[turn_right]")
    px.stop()
    time.sleep(0.1)

    px.set_dir_servo_angle(0)
    time.sleep(0.1)

    px.backward(spd(SPD_TURN_BACKWARD))
    time.sleep(0.5)

    px.stop()
    time.sleep(0.1)

    px.set_dir_servo_angle(ANGLE_TURN_RIGHT)
    time.sleep(0.1)

    px.forward(spd(SPD_TURN_FORWARD))
    time.sleep(1.8)

    px.stop()
    time.sleep(0.1)

    # 라인 다시 찾기: 오른쪽 센서가 th 넘을 때까지 천천히 전진
    while True:
        l, m, r = px.get_grayscale_data()
        if r > th:
            break
        px.forward(spd(SPD_TUNE_FORWARD))
        time.sleep(0.05)

    px.stop()
    time.sleep(0.1)

    px.set_dir_servo_angle(0)
    time.sleep(0.1)

    px.backward(spd(SPD_BACK_TO_LINE))
    time.sleep(0.4)
    px.stop()

    print("turn right done")
    just_turned_until = time.time() + 1.0  # ✅ 회전 직후 1초 쿨다운


def turn_left(px, th):
    global just_turned_until  # ✅ 필수 (전역 갱신)
    print("[turn_left]")
    px.stop()
    time.sleep(0.1)

    px.set_dir_servo_angle(0)
    time.sleep(0.1)

    px.backward(spd(SPD_TURN_BACKWARD))
    time.sleep(0.5)

    px.stop()
    time.sleep(0.1)

    px.set_dir_servo_angle(ANGLE_TURN_LEFT)
    time.sleep(0.1)

    px.forward(spd(SPD_TURN_FORWARD))
    time.sleep(1.4)

    px.stop()
    time.sleep(0.1)

    # 라인 다시 찾기: 왼쪽 센서가 th 넘을 때까지 천천히 전진
    while True:
        l, m, r = px.get_grayscale_data()
        if l > th:
            break
        px.forward(spd(SPD_TUNE_FORWARD))
        time.sleep(0.1)

    px.stop()
    time.sleep(0.1)

    px.set_dir_servo_angle(0)
    time.sleep(0.1)

    px.backward(spd(SPD_BACK_TO_LINE))
    time.sleep(0.6)
    px.stop()

    print("turn left done")
    just_turned_until = time.time() + 1.0  # ✅ 회전 직후 1초 쿨다운


# =========================
# Wait helper
# =========================
def wait(px):
    print("[wait]")
    px.stop()
    for i in range(4):
        time.sleep(1)
        print(f"wait {i+1}")


# =========================
# Server communication
# =========================
def request_sign(host=SERVER_HOST, port=SERVER_CMD_PORT, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.sendall(b"GET_SIGN\n")
            resp = sock.recv(128)
            if not resp:
                return None
            return resp.decode("utf-8", "ignore").strip()
    except Exception:
        return None


def reset_sign(host=SERVER_HOST, port=SERVER_CMD_PORT, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.sendall(b"RESET_SIGN\n")
            sock.recv(16)
    except Exception:
        pass
