from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class Finding:
    place: str
    check_id: str
    severity: str
    message: str


@dataclass
class Report:
    file: str
    findings: List[Finding] = field(default_factory=list)
    stopped: bool = False

    def add(self, place: str, check_id: str, severity: str, message: str) -> None:
        self.findings.append(Finding(place, check_id, severity, message))

    def count(self, severity: str) -> int:
        return sum(f.severity == severity for f in self.findings)
