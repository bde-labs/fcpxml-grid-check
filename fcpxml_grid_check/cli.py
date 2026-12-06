import json
import sys
from typing import Any, Callable, Dict, List, TextIO, Tuple, Union

from .checks import check_bytes

USAGE = 'usage: python3 -B -m fcpxml_grid_check [--json] FILE.fcpxml...'
FOOTER = 'not checked: whether Final Cut Pro imports the file, connected clips, nested spines, clip start and media times, timeMap retiming, compound clips in resources'


def parse_args(argv: List[str]) -> Union[str, Tuple[bool, List[str]]]:
    as_json = False
    files: List[str] = []
    for arg in argv:
        if arg == '--json':
            if as_json:
                return '--json given twice'
            as_json = True
        elif arg.startswith('-'):
            return 'unexpected option "{}"'.format(arg)
        else:
            files.append(arg)
    if not files:
        return 'at least one FILE is required'
    return as_json, files


class InputError(Exception):
    pass


def read_file(path: str) -> bytes:
    try:
        with open(path, 'rb') as source:
            return source.read()
    except OSError:
        raise InputError('cannot read the file') from None


def main(argv: List[str], stdout: TextIO, stderr: TextIO, reader: Callable[[str], bytes] = read_file) -> int:
    args = parse_args(argv)
    if isinstance(args, str):
        stderr.write('error: {}\n{}\n'.format(args, USAGE))
        return 2
    as_json, files = args
    entries: List[Dict[str, Any]] = []
    totals = {'errors': 0, 'warnings': 0, 'infos': 0}
    stopped = False
    for path in files:
        try:
            data = reader(path)
        except InputError as exc:
            message = str(exc)
            stderr.write('{}: input error: {}\n'.format(path, message))
            entries.append({'file': path, 'input_error': message, 'findings': []})
            stopped = True
            continue
        report = check_bytes(path, data)
        stopped = stopped or report.stopped
        findings = []
        for finding in report.findings:
            findings.append({'place': finding.place, 'check': finding.check_id, 'severity': finding.severity, 'message': finding.message})
            if not as_json:
                stdout.write('{} {} {} {}: {}\n'.format(path, finding.place, finding.check_id, finding.severity, finding.message))
        for severity, key in (('error', 'errors'), ('warning', 'warnings'), ('info', 'infos')):
            totals[key] += report.count(severity)
        entries.append({'file': path, 'input_error': None, 'findings': findings})
    if as_json:
        result: Dict[str, Any] = dict(totals)
        result.update({'files': entries, 'not_checked': FOOTER})
        json.dump(result, stdout, indent=2, sort_keys=True)
        stdout.write('\n')
    else:
        stdout.write('result files={} errors={} warnings={} infos={}\n{}\n'.format(len(files), totals['errors'], totals['warnings'], totals['infos'], FOOTER))
    return 2 if stopped else (1 if totals['errors'] else 0)


def main_cli() -> int:
    return main(sys.argv[1:], sys.stdout, sys.stderr)
