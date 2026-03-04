class CheckBbox:
    def __init__(self):
        self.bbox_memory = {
            "Go Straight": 0,
            "Turn Left": 0,
            "Turn Right": 0,
            "Stop": 0
        }

        self.curr_bbox = {}
        self.second_bbox = {}

        # 조합용
        self.size_offset = 40000

        # 클래스별 임계값(Stop만 더 쉽게)
        self.min_size = {
            "Go Straight": 9000,
            "Turn Left": 9000,
            "Turn Right": 9000,
            "Stop": 6000,          # ✅ Stop만 낮게 (필요시 4000~8000 조절)
        }
        self.min_hits = {
            "Go Straight": 3,
            "Turn Left": 3,
            "Turn Right": 3,
            "Stop": 2,             # ✅ Stop만 2프레임만으로도 인정
        }

        # Stop "래치" (잠깐 유지)
        self.stop_hold_frames = 0
        self.stop_hold_max = 12     # ✅ Stop 한번 잡히면 약 12프레임 유지(서버 FPS에 따라 조절)

        # 방향 bbox 따로 저장
        self.dir_bbox = {}          # Turn Left/Right/Go Straight 중 가장 큰 것

    def check(self, pred_results):
        bbox_list = {}

        # 1) 프레임 내 클래스별 "가장 큰 bbox"만 남기기
        for box in pred_results[0].boxes:
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            bbox = {
                "conf": float(box.conf[0]),
                "cls_id": int(box.cls[0]),
                "cls_name": pred_results[0].names[int(box.cls[0])],
                "size": (x2 - x1) * (y2 - y1)
            }
            cls_name = bbox["cls_name"]
            if cls_name in bbox_list:
                if bbox["size"] > bbox_list[cls_name]["size"]:
                    bbox_list[cls_name] = bbox
            else:
                bbox_list[cls_name] = bbox

        # 2) 클래스별 메모리 카운트 업데이트
        for cls_name in ["Go Straight", "Turn Left", "Turn Right", "Stop"]:
            if cls_name in bbox_list and bbox_list[cls_name]["size"] > self.min_size[cls_name]:
                self.bbox_memory[cls_name] += 1
            else:
                self.bbox_memory[cls_name] = 0

        # 3) Stop 래치 갱신 (Stop은 방향보다 우선)
        if self.bbox_memory["Stop"] >= self.min_hits["Stop"]:
            self.stop_hold_frames = self.stop_hold_max
        else:
            if self.stop_hold_frames > 0:
                self.stop_hold_frames -= 1

        # 4) 방향(dir) 후보는 Turn Left/Right/Go Straight 중 가장 큰 것으로 갱신
        self.dir_bbox = {}
        for cls_name in ["Turn Left", "Turn Right", "Go Straight"]:
            if self.bbox_memory[cls_name] >= self.min_hits[cls_name]:
                if (not self.dir_bbox) or (bbox_list[cls_name]["size"] > self.dir_bbox.get("size", -1)):
                    self.dir_bbox = bbox_list[cls_name]

        # 5) 디버깅용 second는 생략해도 되지만, 기존 형태 유지하려면 비슷하게 저장
        self.curr_bbox = self.dir_bbox if self.dir_bbox else {}
        self.second_bbox = {}  # 필요하면 확장

        return self.get_curr_sign(), self.get_second_sign(), self.get_curr_size(), self.get_second_size()

    def get_curr_sign(self):
        # Stop이 "홀드" 중이면 Stop 우선
        stop_active = self.stop_hold_frames > 0

        # 방향이 없고 stop도 없으면 none
        if (not self.dir_bbox) and (not stop_active):
            return "none"

        # Stop + 방향 조합
        if stop_active and self.dir_bbox:
            if self.dir_bbox["cls_name"] == "Turn Right":
                return "stop_and_turn_right"
            elif self.dir_bbox["cls_name"] == "Turn Left":
                return "stop_and_turn_left"
            # stop + go straight면 그냥 stop으로 처리(원하면 stop_and_go_straight로 바꿔도 됨)
            return "Stop"

        # Stop만 있으면 Stop
        if stop_active and not self.dir_bbox:
            return "Stop"

        # Stop이 아니면 방향 반환
        return self.dir_bbox["cls_name"]

    def get_second_sign(self):
        return "none"

    def get_curr_size(self):
        # dir_bbox 기준 크기 반환
        if not self.dir_bbox:
            return -1
        return self.dir_bbox["size"]

    def get_second_size(self):
        return -1

    def reset_curr_sign(self):
        self.curr_bbox = {}
        self.second_bbox = {}
        self.dir_bbox = {}
        self.stop_hold_frames = 0
        for k in self.bbox_memory:
            self.bbox_memory[k] = 0
