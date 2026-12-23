"""Số tiền -> chữ tiếng Việt (đọc được bằng TTS)."""

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
SCALES = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ"]


def _u3(n, full=False):
    """đọc 0..999. full=True: thêm 'không trăm' / 'lẻ' cho đủ chữ khi đứng sau nhóm lớn."""
    out = []
    hund, rest = n // 100, n % 100
    if hund > 0:
        out += [DIGITS[hund], "trăm"]
    elif full and rest > 0:
        out += ["không", "trăm"]
    tens, unit = rest // 10, rest % 10
    if tens > 0:
        out.append("mười" if tens == 1 else DIGITS[tens] + " mươi")
        if unit > 0:
            if unit == 1 and tens >= 2:
                out.append("mốt")
            elif unit == 5:
                out.append("lăm")
            elif unit == 4 and tens >= 2:
                out.append("tư")
            else:
                out.append(DIGITS[unit])
    elif unit > 0:
        if hund > 0 or full:
            out.append("lẻ")
        out.append(DIGITS[unit])
    return out


def amount_to_words(amount):
    n = abs(int(amount))
    if n == 0:
        return "không"
    groups, i = [], 0
    while n > 0:
        groups.append((n % 1000, i))
        n //= 1000
        i += 1
    words = []
    hi = groups[-1][1]
    for val, idx in reversed(groups):
        if val == 0:
            continue
        scale = SCALES[idx] if idx < len(SCALES) else "tỷ"
        words += _u3(val, full=(idx != hi)) 
        if scale:
            words.append(scale)
    return " ".join(w for w in words if w)
