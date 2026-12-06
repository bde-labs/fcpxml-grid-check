import re
from fractions import Fraction
from typing import Optional

TIME_RE = r'(-?)([0-9]{1,100})(?:/([0-9]{1,100}))?s'
COMMON_FRAME_DURATIONS = (Fraction(1, 24), Fraction(1001, 24000), Fraction(1, 25),
                          Fraction(1, 30), Fraction(1001, 30000), Fraction(1, 50),
                          Fraction(1, 60), Fraction(1001, 60000))


def parse_time(text: str) -> Optional[Fraction]:
    match = re.fullmatch(TIME_RE, text)
    if not match:
        return None
    denominator = int(match.group(3)) if match.group(3) is not None else 1
    if denominator == 0:
        return None
    value = Fraction(int(match.group(2)), denominator)
    return -value if match.group(1) else value


def two_decimals(value: Fraction) -> str:
    amount = int((abs(value) * 100 + Fraction(1, 2)) // 1)
    return '{}{:,d}.{:02d}'.format('-' if value < 0 else '', amount // 100, amount % 100)
