"""Pure-stdlib Telegram Bot API client (send text/files, video faststart, download)."""
from __future__ import annotations

import json
import mimetypes
import pathlib
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid

from . import fmt

MAX_BYTES = 50 * 1024 * 1024
_KIND = {
    ".jpg": "photo",
    ".jpeg": "photo",
    ".png": "photo",
    ".gif": "animation",
    ".mp4": "video",
    ".mov": "video",
    ".m4v": "video",
    ".m4a": "audio",
    ".mp3": "audio",
    ".ogg": "voice",
    ".opus": "voice",
}
_FIELD = {
    "photo": "photo",
    "animation": "animation",
    "video": "video",
    "audio": "audio",
    "voice": "voice",
    "document": "document",
}


class TelegramClient:
    def __init__(self, token: str, chat_id: str) -> None:
        self.token = token
        self.chat_id = chat_id

    def api(self, method: str, data: dict, timeout: int = 60) -> dict:
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=json.dumps(data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            return {"ok": False, "error_code": e.code}
        except Exception as e:
            return {"ok": False, "error": type(e).__name__}

    def send_text(self, text: str, markdown: bool = True) -> bool:
        ok = True
        chunks = fmt.segments(text) if markdown else fmt.plain_segments(text)
        for chunk, ents in chunks:
            payload = {"chat_id": self.chat_id, "text": chunk}
            if ents:
                payload["entities"] = ents
            r = self.api("sendMessage", payload)
            if not r.get("ok") and ents:
                r = self.api("sendMessage", {"chat_id": self.chat_id, "text": chunk})
            ok &= bool(r.get("ok"))
        return ok

    def delete_message(self, message_id: int | None) -> bool:
        if not message_id:
            return False
        return bool(self.api("deleteMessage", {"chat_id": self.chat_id, "message_id": int(message_id)}).get("ok"))

    def _upload(
        self,
        method: str,
        fields: dict[str, str],
        field: str,
        path: pathlib.Path,
        extra: dict[str, pathlib.Path] | None = None,
    ) -> bool:
        boundary = uuid.uuid4().hex
        body = b"".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
            for k, v in fields.items()
        )
        for name, fp in (extra or {}).items():
            ct_e = mimetypes.guess_type(fp.name)[0] or "application/octet-stream"
            body += (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{fp.name}"\r\n'
                f"Content-Type: {ct_e}\r\n\r\n"
            ).encode("utf-8") + fp.read_bytes() + b"\r\n"
        ct = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body += (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
            f"Content-Type: {ct}\r\n\r\n"
        ).encode("utf-8") + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return bool(json.load(r).get("ok"))
        except Exception:
            return False

    def send_file(self, path: pathlib.Path | str, caption: str = "") -> bool:
        p = pathlib.Path(path).expanduser()
        if not p.is_file() or p.stat().st_size > MAX_BYTES:
            return False
        kind = _KIND.get(p.suffix.lower(), "document")
        if kind == "photo" and p.stat().st_size > 10 * 1024 * 1024:
            kind = "document"
        cap = {"caption": caption[:1024]} if caption else {}
        if kind == "video":
            with tempfile.TemporaryDirectory(prefix="tgvid_") as work:
                vp, vf, thumb = prepare_video(p, pathlib.Path(work))
                if self._upload(
                    "sendVideo",
                    {"chat_id": self.chat_id, **cap, **vf},
                    "video",
                    vp,
                    {"thumbnail": thumb} if thumb else None,
                ):
                    return True
            return self._upload("sendDocument", {"chat_id": self.chat_id, **cap}, "document", p)
        if self._upload("send" + kind.capitalize(), {"chat_id": self.chat_id, **cap}, _FIELD[kind], p):
            return True
        return kind != "document" and self._upload("sendDocument", {"chat_id": self.chat_id, **cap}, "document", p)

    def download(self, file_id: str, dest: pathlib.Path) -> bool:
        r = self.api("getFile", {"file_id": file_id})
        if not r.get("ok"):
            return False
        try:
            url = f"https://api.telegram.org/file/bot{self.token}/{r['result']['file_path']}"
            with urllib.request.urlopen(url, timeout=120) as resp:
                dest.write_bytes(resp.read())
            return True
        except Exception:
            return False


def _moov_first(p: pathlib.Path) -> bool:
    try:
        with open(p, "rb") as f:
            pos, end = 0, p.stat().st_size
            while pos + 8 <= end:
                f.seek(pos)
                hdr = f.read(16)
                size, kind = int.from_bytes(hdr[:4], "big"), hdr[4:8]
                if kind == b"moov":
                    return True
                if kind == b"mdat":
                    return False
                if size == 1:
                    size = int.from_bytes(hdr[8:16], "big")
                if size < 8:
                    return False
                pos += size
    except OSError:
        pass
    return False


def prepare_video(p: pathlib.Path, work: pathlib.Path) -> tuple[pathlib.Path, dict[str, str], pathlib.Path | None]:
    fields: dict[str, str] = {"supports_streaming": "true"}
    thumb: pathlib.Path | None = None
    out = p
    try:
        info = json.loads(
            subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height:stream_side_data=rotation:format=duration",
                    "-of",
                    "json",
                    str(p),
                ],
                capture_output=True,
                text=True,
                timeout=30,
            ).stdout
        )
        st = info["streams"][0]
        w, h = int(st["width"]), int(st["height"])
        rot = abs(int((st.get("side_data_list") or [{}])[0].get("rotation", 0))) % 180
        if rot == 90:
            w, h = h, w
        fields.update(width=str(w), height=str(h), duration=str(int(round(float(info["format"]["duration"])))))
    except Exception:
        pass
    if p.suffix.lower() in (".mp4", ".m4v", ".mov") and not (p.suffix.lower() != ".mov" and _moov_first(p)):
        dst = work / (p.stem + "_fs.mp4")
        try:
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(p), "-c", "copy", "-movflags", "+faststart", str(dst)],
                capture_output=True,
                timeout=600,
            )
            if r.returncode == 0 and dst.exists() and dst.stat().st_size <= MAX_BYTES:
                out = dst
        except Exception:
            pass
    t = work / "thumb.jpg"
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", str(out), "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "5", str(t)],
            capture_output=True,
            timeout=60,
        )
        if r.returncode == 0 and t.exists() and 0 < t.stat().st_size < 200_000:
            thumb = t
    except Exception:
        pass
    return out, fields, thumb
