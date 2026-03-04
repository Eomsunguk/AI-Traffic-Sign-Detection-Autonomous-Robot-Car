from ultralytics import YOLO
from pathlib import Path


def pick_device():
    # 이 PC는 CPU만 사용
    return "cpu"


def main():
    device = pick_device()
    print(f"[TRAIN] Using device: {device}")

    # train.py가 있는 폴더 기준 (robot-car-x_and_object-detection)
    BASE_DIR = Path(__file__).resolve().parent

    # 1) 기본(pretrained) 모델 경로
    #   로컬에 없어도 "yolo11s.pt"라고만 쓰면 자동 다운로드됨
    model_path = "yolo11s.pt"
    print(f"[TRAIN] Loading base model: {model_path}")

    model = YOLO(model_path)

    # 2) 데이터셋(yaml) 경로  ← 여기만 현재 구조에 맞게 수정!
    ROOT = BASE_DIR / "dataset"
    yaml_path = ROOT / "traffic4.yaml"
    print(f"[TRAIN] Using dataset yaml: {yaml_path}")

    # 3) 학습
    results = model.train(
        data=str(yaml_path),   # yaml 경로
        device=device,         # cpu
        epochs=50,
        imgsz=640,
        batch=4,               # CPU라 작게
        patience=10,
        verbose=True,
    )

    # 4) best.pt 위치 안내
    save_dir = Path(results.save_dir)  # runs/detect/train 같은 폴더
    best_weight = save_dir / "weights" / "best.pt"
    print(f"[TRAIN] Best weights saved at: {best_weight}")
    print("[TRAIN] 학습이 끝나면 이 파일을 models/best_s_adv.pt 로 복사해서 쓰면 돼요.")


if __name__ == "__main__":
    main()
