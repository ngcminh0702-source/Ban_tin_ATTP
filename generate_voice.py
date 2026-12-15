import argparse
import asyncio
import os
import edge_tts

DEFAULT_VOICE = "vi-VN-NamMinhNeural"
DEFAULT_RATE = "+4%"

SAMPLE_SCRIPT = (
    "Nhiều quán ăn bị phạt tới 85 triệu khi xảy ra sự cố ngộ độc, "
    "không chỉ vì đồ ăn mà vì thiếu đúng 2 hồ sơ này khi đoàn kiểm tra bước vào. "
    "Thứ nhất là Sổ kiểm thực 3 bước: kiểm trước khi chế biến, trong khi chế biến và trước khi ăn, "
    "đi kèm hóa đơn chứng minh nguồn gốc nguyên liệu đầu vào. "
    "Thứ hai là lưu mẫu thức ăn tối thiểu 24 giờ theo đúng Quyết định 1246 của Bộ Y tế. "
    "Thiếu mẫu lưu, quán gần như mất bằng chứng tự bảo vệ mình khi có sự cố. "
    "Rất nhiều chủ quán nấu sạch nhưng khi đoàn kiểm tra hỏi hóa đơn đầu vào và sổ ghi chép hằng ngày lại không có, "
    "dẫn đến mức phạt rất nặng. "
    "Mình có để sẵn 3 bộ Checklist tự kiểm tra hồ sơ an toàn thực phẩm miễn phí ở link trang cá nhân và bình luận đầu tiên, "
    "ai cần cứ mở kiểm tra ngay nhé."
)


async def synthesize(text: str, output_path: str, voice: str, rate: str):
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(output_path)
    print(f"Đã tạo xong file giọng đọc: {output_path} ({voice}, tốc độ {rate})")


def main():
    parser = argparse.ArgumentParser(description="Tạo giọng đọc AI tiếng Việt bằng Microsoft Neural TTS (edge-tts)")
    parser.add_argument("--text", type=str, default=None, help="Nội dung cần đọc")
    parser.add_argument("--file", type=str, default=None, help="File .txt chứa kịch bản cần đọc")
    parser.add_argument("--out", type=str, default="voice_sample.mp3", help="File .mp3 đầu ra")
    parser.add_argument("--voice", type=str, default=DEFAULT_VOICE, help="Giọng đọc (vi-VN-NamMinhNeural hoặc vi-VN-HoaiMyNeural)")
    parser.add_argument("--rate", type=str, default=DEFAULT_RATE, help="Tốc độ đọc (VD: +0%%, +4%%, +8%%)")
    args = parser.parse_args()

    if args.file and os.path.exists(args.file):
        with open(args.file, "r", encoding="utf-8") as f:
            text = f.read().strip()
    elif args.text:
        text = args.text.strip()
    else:
        text = SAMPLE_SCRIPT

    asyncio.run(synthesize(text, args.out, args.voice, args.rate))


if __name__ == "__main__":
    main()
