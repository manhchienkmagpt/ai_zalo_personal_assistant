import re

RULES = [
    r"-----BEGIN [^-\n]*PRIVATE KEY-----[\s\S]*?(?:-----END [^-\n]*PRIVATE KEY-----|$)",
    r"\b(?:sk-|gh[pousr]_|github_pat_|AIza|AKIA|xox[baprs]-)[\w-]{8,}",
    r"\b\d{7,12}:[\w-]{28,}",
    r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)",
    r"\b(?:password|passwd|mật khẩu|otp|mã xác thực|api[_ -]?key|secret|token|bearer)\b[^\n,;]{0,500}",
    r"\b\d{4,8}(?= (?:là )?(?:mã )?otp\b)",
]
SECRET = re.compile("|".join(RULES), re.IGNORECASE)


def clean(value: str) -> str:
    return SECRET.sub("[đã che]", value.replace("\x00", "")).strip()
