import argparse
import base64
import os
import wave
from google import genai
from google.genai import types

DEFAULT_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_VOICE = "Orus"  # Giọng nam trầm, rõ ràng kiểu biên tập viên (hoặc: Charon, Fenrir, Kore)

SAMPLE_SCRIPT = (
    "Đọc bằng giọng nam biên tập viên thời sự tiếng Việt, dứt khoát, tự nhiên, tốc độ vừa phải:\n\n"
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


def save_pcm_to_wav(pcm_bytes: bytes, output_path: str, sample_rate: int = 24000):
    with wave.open(output_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


def synthesize_gemini(text: str, output_path: str, voice: str, model: str):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "Thiếu biến môi trường GEMINI_API_KEY. Hãy chạy: $env:GEMINI_API_KEY='KEY_CUA_BAN'; python generate_voice.py"
        )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=voice
                    )
                )
            ),
        ),
    )

    part = response.candidates[0].content.parts[0]
    raw_data = part.inline_data.data
    pcm_bytes = base64.b64decode(raw_data) if isinstance(raw_data, str) else raw_data
    save_pcm_to_wav(pcm_bytes, output_path)
    print(f"Đã tạo xong file giọng Gemini TTS: {output_path} (model={model}, voice={voice})")


def main():
    parser = argparse.ArgumentParser(description="Tạo giọng đọc AI tiếng Việt bằng Gemini TTS")
    parser.add_argument("--text", type=str, default=None, help="Nội dung cần đọc")
    parser.add_argument("--file", type=str, default=None, help="File .txt chứa kịch bản cần đọc")
    parser.add_argument("--out", type=str, default="voice_sample.wav", help="File .wav đầu ra")
    parser.add_argument("--voice", type=str, default=DEFAULT_VOICE, help="Giọng Gemini (Orus, Charon, Fenrir, Kore, Puck)")
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL, help="Model Gemini TTS")
    args = parser.parse_args()

    if args.file and os.path.exists(args.file):
        with open(args.file, "r", encoding="utf-8") as f:
            text = "Đọc bằng giọng nam biên tập viên thời sự tiếng Việt, dứt khoát, tự nhiên:\n\n" + f.read().strip()
    elif args.text:
        text = "Đọc bằng giọng nam biên tập viên thời sự tiếng Việt, dứt khoát, tự nhiên:\n\n" + args.text.strip()
    else:
        text = SAMPLE_SCRIPT

    synthesize_gemini(text, args.out, args.voice, args.model)


if __name__ == "__main__":
    main()
