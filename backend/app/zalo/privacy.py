import ctypes
import hashlib
import json
import os
import re
import secrets
import unicodedata
from pathlib import Path

from app.config import settings
from app.memory.pii_guard import clean

_AES_PREFIX = b"AGCM1:"


# DPAPI is scoped to the interactive Windows user. On Linux/Docker (or when
# ZALO_VAULT_KEY is set), use AES-256-GCM. Never fall back to plaintext.
class Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _aes_key() -> bytes:
    configured = (
        os.environ.get("ZALO_VAULT_KEY", "").strip()
        or settings.zalo_vault_key.get_secret_value().strip()
    )
    if configured:
        return hashlib.sha256(b"tam-zalo-vault-v1:" + configured.encode("utf-8")).digest()
    key_path = Path(settings.data_dir) / "zalo" / "vault.key"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.exists():
        raw = key_path.read_bytes()
        if len(raw) == 32:
            return raw
        return hashlib.sha256(b"tam-zalo-vault-v1:" + raw).digest()
    raw = secrets.token_bytes(32)
    key_path.write_bytes(raw)
    if os.name != "nt":
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
    return raw


def _protect_aes(buf: bytes, decrypt: bool = False) -> bytes:
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RuntimeError("Cần cài gói cryptography để mã hóa kho Zalo trên Linux.") from exc
    aes = AESGCM(_aes_key())
    if not decrypt:
        nonce = os.urandom(12)
        return _AES_PREFIX + nonce + aes.encrypt(nonce, buf, None)
    if not buf.startswith(_AES_PREFIX) or len(buf) < len(_AES_PREFIX) + 12 + 16:
        raise RuntimeError("Không mở được kho Zalo. Kiểm tra ZALO_VAULT_KEY.")
    body = buf[len(_AES_PREFIX) :]
    try:
        return aes.decrypt(body[:12], body[12:], None)
    except InvalidTag as exc:
        raise RuntimeError("Không mở được kho Zalo. Kiểm tra ZALO_VAULT_KEY.") from exc


def protect(buf: bytes, decrypt=False):
    use_aes = (
        os.name != "nt"
        or bool(os.environ.get("ZALO_VAULT_KEY", "").strip())
        or bool(settings.zalo_vault_key.get_secret_value().strip())
        or (decrypt and buf.startswith(_AES_PREFIX))
    )
    if use_aes:
        return _protect_aes(buf, decrypt)
    src = ctypes.create_string_buffer(buf)
    data = Blob(len(buf), ctypes.cast(src, ctypes.c_void_p))
    out = Blob()
    lib = ctypes.windll.crypt32
    fn = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not fn(ctypes.byref(data), None, None, None, None, 1, ctypes.byref(out)):
        raise RuntimeError("Không mở được kho Zalo của tài khoản Windows này.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))


def seal(value):
    return protect(json.dumps(value, ensure_ascii=False).encode())


def unseal(value):
    return json.loads(protect(value, True))


def fold(value):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
        if not unicodedata.combining(c)
    )


def words(value):
    return re.findall(r"[a-z0-9]+", fold(value))


SECRET = re.compile(
    r"(?i)\b(?:m[ậa]t kh[ẩa]u|m[ãa] (?:pin|x[áa]c th[ựu]c|đăng nhập|bảo mật|otp)|pin|otp|password|passcode|passwd|api[ _-]?key|khóa api|bí mật đăng nhập|secret|bearer|token|tài khoản đăng nhập|username)\b[^\n]*|\b\d{4,8}\s*(?:là\s*)?(?:mã\s*)?otp\b|(?:sk-|gh[pousr]_|github_pat_|AIza|AKIA|xox[baprs]-)[\w-]+"
)
FIELDS = {
    "EMAIL": r"[\w.+-]+@[\w.-]+\.\w+",
    "ĐỊA CHỈ": r"(?:địa chỉ(?: nhà)?|nơi ở|trú tại|nhà ở|số nhà)\s*[:\-]?\s*(?:là\s*)?[^\n;]+|\b\d{1,4}[a-z]?(?:/\d+)*\s+(?:đường|phố|ngõ|ngách|hẻm)\s+[^\n;]+",
    "TÀI KHOẢN": r"\b(?:số tài khoản|stk|cccd|cmnd|số thẻ|mã sinh viên|mssv|hộ chiếu)\s*[:#-]?\s*(?:là\s*)?[\w.-]+(?:[ -]\d+)*",
    "SỐ TIỀN": r"(?<!\w)(?:[$€£]\s*)?\d+(?:[., ]\d+)*\s*(?:triệu|tr|tỷ|nghìn|ngàn|k|đồng|đ|₫|vnd|vnđ|usd|eur)(?:\s*\d+\s*(?:nghìn|ngàn|k|đồng|đ)?)?(?!\w)|(?<=chuyển )\d[\d.,]*|(?<=học phí )\d[\d.,]*",
    "SĐT": r"(?<!\w)(?:(?:\+?84|0)[ .()-]*)?(?:\d[ .()-]*){8,14}\d(?!\w)",
}
PATTERNS = {k: re.compile(v, re.IGNORECASE) for k, v in FIELDS.items()}
LABELS = {
    "SỐ TIỀN": r"bao nhiêu tiền|số tiền|hết mấy tiền|giá bao nhiêu|mấy triệu|(?:trả|đóng|chi|chuyển|phí|hết|thanh toán|mua).{0,25}bao nhiêu",
    "SĐT": r"số điện thoại|sđt|số liên lạc",
    "EMAIL": r"email|e-mail|địa chỉ mail",
    "ĐỊA CHỈ": r"địa chỉ|nhà ở đâu",
}
URL = re.compile(r"(?i)(?:https?://|www\.)\S+|[a-z]:\\[^\s\n]+")
CAP = "".join(chr(i) for i in range(0x1EFA) if chr(i).isupper() and chr(i).isalpha())
_VN_SURNAMES = (
    "Nguyễn|Trần|Lê|Phạm|Hoàng|Huỳnh|Phan|Vũ|Võ|Đặng|Bùi|Đỗ|Hồ|Ngô|Dương|Lý|"
    "Đinh|Đào|Đoàn|Trịnh|Tạ|Mai|Trương|Lưu|Cao|Lương|Châu|Tô|Hà|Thái|Phùng|Quách|"
    "Vương|Tăng|Lâm|Nghiêm|Kiều|Triệu|Lại"
)
NAME = re.compile(
    rf"(?<![\w\[])(?:{_VN_SURNAMES})(?:\s+[{CAP}][^\W\d_]+){{1,3}}\b"
)
NUM = re.compile(r"(?<!\w)\d(?:[ .-]?\d){5,}(?!\w)")


def strip_secrets(text):
    return clean(SECRET.sub("[ĐÃ CHẶN]", unicodedata.normalize("NFC", text)))


def redact_sensitive(text):
    """Redact only secrets, links, and structured PII while keeping Vietnamese prose intact."""
    text = URL.sub("[LIÊN KẾT]", strip_secrets(text))
    for label, pattern in PATTERNS.items():
        text = pattern.sub("[" + label + "]", text)
    return NUM.sub("[SỐ]", text)


def redact_group(text):
    """Keep group/course names readable while removing secrets and PII."""
    return redact_sensitive(text or "")


def redact(text, names=None, mask_names=False):
    text = redact_sensitive(text)
    if not mask_names:
        return text
    for name, alias in sorted((names or {}).items(), key=lambda p: -len(p[0])):
        if name:
            text = re.sub(
                r"(?<!\w)" + re.escape(name) + r"(?!\w)",
                lambda _, a=alias: a,
                text,
                flags=re.IGNORECASE,
            )
    return NAME.sub("[TÊN]", text)


# A closed vocabulary keeps unknown free-form strings (including identifiers,
# filenames and names absent from the address book) out of external prompts.
SAFE = {
    "ai",
    "nào",
    "ngày",
    "hôm",
    "nay",
    "mai",
    "qua",
    "sau",
    "trước",
    "tới",
    "lúc",
    "giờ",
    "phút",
    "sáng",
    "trưa",
    "chiều",
    "tối",
    "thứ",
    "hai",
    "ba",
    "tư",
    "năm",
    "sáu",
    "bảy",
    "chủ",
    "nhật",
    "tháng",
    "tuần",
    "cuối",
    "đầu",
    "hạn",
    "nộp",
    "chót",
    "lịch",
    "thời",
    "gian",
    "bắt",
    "kết",
    "thúc",
    "họp",
    "học",
    "thi",
    "bài",
    "tập",
    "đồ",
    "án",
    "báo",
    "cáo",
    "tài",
    "liệu",
    "môn",
    "thuyết",
    "trình",
    "phòng",
    "nhóm",
    "lớp",
    "ở",
    "tại",
    "trên",
    "dưới",
    "thư",
    "viện",
    "trực",
    "tuyến",
    "online",
    "offline",
    "đổi",
    "chuyển",
    "sang",
    "dời",
    "thay",
    "hủy",
    "lại",
    "mới",
    "nhất",
    "cũ",
    "đã",
    "chưa",
    "có",
    "cần",
    "phải",
    "chuẩn",
    "bị",
    "mang",
    "theo",
    "gửi",
    "nhận",
    "tên",
    "tệp",
    "file",
    "pdf",
    "zip",
    "docx",
    "pptx",
    "xlsx",
    "và",
    "hay",
    "hoặc",
    "là",
    "gì",
    "làm",
    "khi",
    "đâu",
    "mấy",
    "bao",
    "nhiêu",
    "từ",
    "đến",
    "khoảng",
    "còn",
    "được",
    "không",
    "cho",
    "tớ",
    "cậu",
    "mình",
    "tôi",
    "bạn",
    "của",
    "với",
    "các",
    "một",
    "những",
    "trong",
    "yêu",
    "cầu",
    "lưu",
    "ý",
    "giúp",
    "tìm",
    "biết",
    "về",
    "tóm",
    "tắt",
    "nội",
    "dung",
    "hoàn",
    "thành",
    "đăng",
    "ký",
    "nhập",
    "đóng",
    "phí",
    "tiền",
    "thanh",
    "toán",
    "số",
    "liên",
    "lạc",
    "địa",
    "chỉ",
    "điện",
    "thoại",
    "email",
    "giao",
    "dịch",
    "mua",
    "bán",
    "đặt",
    "hàng",
    "chương",
    "kiểm",
    "tra",
    "thực",
    "hành",
    "ôn",
    "mã",
    "nguồn",
    "dự",
    "kế",
    "hoạch",
    "thông",
    "nhắc",
    "cuộc",
    "gặp",
    "tiếp",
    "công",
    "việc",
    "trang",
    "web",
    "thầy",
    "cô",
    "hoãn",
    "nghỉ",
    "đi",
    "nhé",
    "nha",
    "thì",
    "sao",
    "đúng",
    "chốt",
}
PLACEHOLDERS = list(FIELDS) + ["TÊN", "SỐ", "LIÊN KẾT", "ĐÃ CHẶN", "đã che"]
ITEMS = re.compile(
    r"\[(?:"
    + "|".join(PLACEHOLDERS)
    + r")\]|PERSON_[a-f0-9]{12}\b|\b(?:[01]?\d|2[0-3])(?:[:h][0-5]\d|h)\b|\b(?:[1-9]|[12]\d|3[01])/[01]?\d\b|\w+|[?.!,]"
)


def outbound(text, mask_names=False):
    """Prepare sanitized text for LLM: preserve Vietnamese meaning while keeping secrets & PII out."""
    text = redact(text, mask_names=mask_names)
    text = re.sub(r"\b([01]?\d|2[0-3])\s+giờ\b", r"\1h", text, flags=re.IGNORECASE)
    return re.sub(r"[ \t]+", " ", text).strip()


def single_value(field, text):
    # Never reveal other fields on the same line (e.g. a phone after an address).
    text = URL.sub(";", text)
    text = PATTERNS["TÀI KHOẢN"].sub(";", text)
    if field == "SĐT":
        text = PATTERNS["SỐ TIỀN"].sub(";", text)
    if field == "ĐỊA CHỈ":
        for label, pattern in PATTERNS.items():
            if label != field:
                text = pattern.sub(";", text)
    fields = list(PATTERNS[field].finditer(text))
    if len(fields) != 1:
        return None
    value = fields[0].group().strip().rstrip(",.")
    if field == "SĐT" and not re.fullmatch(
        r"(?:0\d{9,10}|\+?84\d{9,10})", re.sub(r"[ .()-]", "", value)
    ):
        return None
    if field == "ĐỊA CHỈ" and (
        len(value) > 160 or URL.search(value) or re.search(r"\d{5,}|\[", value)
    ):
        return None
    return value


def field_requested(question):
    q = question.lower()
    if re.search(
        r"\b(?:otp|mật khẩu|token|khóa api|api key|đăng nhập|mã xác thực|đừng|không cần|che đi|ẩn đi|liệt kê tất cả)\b",
        q,
    ):
        return None
    return next((k for k, v in LABELS.items() if re.search(v, q)), None)
