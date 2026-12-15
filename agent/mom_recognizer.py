import base64
import dotenv
import os
import sys

from openai import OpenAI

from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent))


class MomRecognizer:
    """Transcribes a photo/scan of handwritten meeting minutes into plain text.

    The transcript is raw text, ready to be fed into MomParser.
    """

    # LiteLLM alias of a vision-capable model (see config/litellm-config.yaml).
    MODEL_NAME = "vision"

    SYSTEM_PROMPT = (
        "You are a precise transcriber of handwritten notes. "
        "You copy exactly what is written and never add, explain or summarize anything."
    )

    INSTRUCTIONS = """The image shows handwritten meeting minutes. Transcribe them into plain text.

- Copy the text exactly as written, word for word, including abbreviations, shorthand, numbers, dates and names.
- Keep the original line breaks, list structure and order. Keep markers such as "AI:", "TODO:", "->", arrows, bullets and checkboxes.
- Write arrows as "->". Write crossed-out text only if it is still readable, wrapped as ~~text~~.
- If a word is illegible, write your best guess followed by [?], or [illegible] if you cannot guess.
- Output only the transcript: no introduction, no comments, no Markdown code fences."""

    SUPPORTED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}

    def __init__(self):
        dotenv.load_dotenv()
        self.client = OpenAI(
                    base_url="http://localhost:4000",
                    api_key=os.getenv("LITELLM_MASTER_KEY"),
                    )

    def recognize(self, image: bytes, mime_type: str) -> str:
        if mime_type not in self.SUPPORTED_TYPES:
            raise ValueError(f"Unsupported image type: {mime_type}")
        data_url = f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}"
        messages = [
            {"role": "system", "content": self.SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": self.INSTRUCTIONS},
                {"type": "image_url", "image_url": {"url": data_url}},
            ]},
        ]
        resp = self.client.chat.completions.create(
            model=self.MODEL_NAME,
            messages=messages,
            temperature=0,
        )
        return self._clean(resp.choices[0].message.content or "")

    @staticmethod
    def _clean(text: str) -> str:
        text = text.strip()
        # Some models wrap the answer in a code fence despite the instructions.
        if text.startswith("```") and text.endswith("```"):
            text = text[3:-3]
            first_line, _, rest = text.partition("\n")
            if first_line.strip().isalpha():  # language tag, e.g. ```text
                text = rest
        return text.strip()


if __name__ == "__main__":
    import mimetypes

    if len(sys.argv) != 2:
        sys.exit(f"Usage: {sys.argv[0]} <image>")
    path = Path(sys.argv[1])
    mime, _ = mimetypes.guess_type(path.name)
    print(MomRecognizer().recognize(path.read_bytes(), mime or ""))
