import re
from fractions import Fraction
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET
from xml.parsers import expat

from .model import Report
from .times import COMMON_FRAME_DURATIONS, parse_time, two_decimals

SPINE_TAGS = frozenset(('asset-clip', 'audio', 'audition', 'clip', 'gap', 'mc-clip',
                        'ref-clip', 'sync-clip', 'title', 'transition', 'video'))
AUDITION_CHILD_TAGS = frozenset(('asset-clip', 'audio', 'clip', 'live-drawing', 'mc-clip',
                                 'ref-clip', 'sync-clip', 'title', 'video'))


class _EntityDeclared(Exception):
    pass


def _reject_entities(data: bytes) -> None:
    parser = expat.ParserCreate()
    def reject(*_args: object) -> None:
        raise _EntityDeclared()
    parser.EntityDeclHandler = reject
    parser.UnparsedEntityDeclHandler = reject
    parser.Parse(data, True)


def check_bytes(file: str, data: bytes) -> Report:
    report = Report(file)
    def stop(message: str) -> Report:
        report.add('-', 'layout', 'error', message)
        report.stopped = True
        return report
    try:
        _reject_entities(data)
        root = ET.fromstring(data)
    except _EntityDeclared:
        return stop('the file declares an entity; it was not parsed')
    except (ET.ParseError, expat.ExpatError, LookupError, ValueError):
        return stop('the file is not well-formed XML')
    if root.tag != 'fcpxml':
        return stop('the root element is not fcpxml')
    version = root.get('version')
    if version is None:
        report.add('-', 'layout', 'error', 'fcpxml has no version')
    elif not re.fullmatch(r'[0-9]{1,2}\.[0-9]{1,2}', version):
        report.add('-', 'layout', 'error', 'fcpxml version is not in the form N.N')
    else:
        report.add('-', 'version', 'info', 'fcpxml version ' + version)
    projects = list(root.iter('project'))
    formats: Dict[str, ET.Element] = {}
    for parent in [root] + projects:
        for resources in parent.findall('resources'):
            for fmt in resources.findall('format'):
                identifier = fmt.get('id')
                if identifier is not None:
                    if identifier in formats:
                        report.add('-', 'layout', 'error', 'a format id is defined more than once')
                    else:
                        formats[identifier] = fmt
    sequences = [sequence for project in projects for sequence in project.findall('sequence')]
    if not sequences:
        report.add('-', 'sequence', 'info', 'no sequence inside a project; no times checked')
        return report
    checked = off = 0
    for index, sequence in enumerate(sequences, 1):
        n, m = _sequence(report, sequence, formats, index)
        checked += n
        off += m
    report.add('-', 'grid', 'info', '{:,} time values checked in {} sequence(s), {:,} not on the frame grid'.format(checked, len(sequences), off))
    return report


def _sequence(report: Report, sequence: ET.Element, formats: Dict[str, ET.Element], index: int) -> Tuple[int, int]:
    place = 'sequence[{}]'.format(index)
    ref = sequence.get('format')
    fd_text = None
    fd = None
    if ref is None:
        problem = 'the sequence has no format attribute'
    elif ref not in formats:
        problem = 'the sequence format does not name a format in resources'
    else:
        fd_text = formats[ref].get('frameDuration')
        if fd_text is None:
            problem = 'the sequence format has no frameDuration'
        else:
            fd = parse_time(fd_text)
            if fd is None:
                problem = 'the sequence format frameDuration is not N/Ds or Ns'
            elif fd <= 0:
                problem = 'the sequence format frameDuration is not positive'
                fd = None
            else:
                problem = None
    if problem:
        report.add(place, 'format-ref', 'error', problem)
    else:
        report.add(place, 'frame-rate', 'info', '{} frames per second (frameDuration {})'.format(two_decimals(1 / fd), fd_text))
        if fd not in COMMON_FRAME_DURATIONS:
            report.add(place, 'frame-duration', 'warning', 'frameDuration {} is not one of the 8 common frame durations'.format(fd_text))

    layout_problem = False
    values: List[Tuple[str, str, str, str, Fraction]] = []
    def time(element: ET.Element, tag: str, location: str, attr: str, required: bool, grid: bool) -> Optional[Fraction]:
        nonlocal layout_problem
        raw = element.get(attr)
        if raw is None:
            if required:
                report.add(location, 'layout', 'warning', '{} has no {}; spine checks skipped'.format(tag, attr))
                layout_problem = True
            return None
        value = parse_time(raw)
        if value is None:
            report.add(location, 'layout', 'error', '{} {} is not N/Ds or Ns'.format(tag, attr))
            layout_problem = True
            return None
        if attr == 'duration' and value < 0:
            report.add(location, 'layout', 'error', '{} duration is negative'.format(tag))
            layout_problem = True
            return None
        if grid:
            values.append((location, tag, attr, raw, value))
        return value
    start = time(sequence, 'sequence', place, 'tcStart', False, True)
    duration = time(sequence, 'sequence', place, 'duration', True, True)
    spines = sequence.findall('spine')
    chain: List[Tuple[str, Fraction, Fraction]] = []
    if len(spines) != 1:
        report.add(place, 'layout', 'error', 'sequence has {} spine'.format('no' if not spines else 'more than one'))
        layout_problem = True
    else:
        counts: Dict[str, int] = {}
        for position, child in enumerate(spines[0], 1):
            tag = child.tag
            if tag not in SPINE_TAGS:
                report.add('{}/spine/*[{}]'.format(place, position), 'layout', 'error', 'spine child is not a known clip element')
                layout_problem = True
                continue
            counts[tag] = counts.get(tag, 0) + 1
            loc = '{}/spine/{}[{}]'.format(place, tag, counts[tag])
            offset = time(child, tag, loc, 'offset', True, True)
            if tag == 'audition' and len(child) > 0:
                active = child[0]
                if active.tag not in AUDITION_CHILD_TAGS:
                    report.add(loc, 'layout', 'error', 'audition active child is not a known clip element')
                    layout_problem = True
                    length = None
                else:
                    length = time(active, tag, loc, 'duration', True, True)
                    time(active, tag, loc, 'start', False, False)
            else:
                length = time(child, tag, loc, 'duration', True, True)
                time(child, tag, loc, 'start', False, False)
            if tag != 'transition' and offset is not None and length is not None:
                chain.append((loc, offset, offset + length))
    if fd is None:
        return 0, 0
    off = 0
    for loc, tag, attr, raw, value in values:
        frames = value / fd
        if frames.denominator != 1:
            off += 1
            floor = frames.numerator // frames.denominator
            report.add(loc, 'grid', 'error', '{} {} {} is {} frames at {} (between frames {:,} and {:,})'.format(tag, attr, raw, two_decimals(frames), fd_text, floor, floor + 1))
    if not layout_problem and chain and duration is not None:
        seq_start = start if start is not None else Fraction(0)
        loc, first, end = chain[0]
        diff = first - seq_start
        if diff:
            report.add(loc, 'spine-start', 'warning', 'the first clip starts {} frames {} the sequence tcStart'.format(two_decimals(abs(diff) / fd), 'after' if diff > 0 else 'before'))
        for loc, offset, next_end in chain[1:]:
            diff = offset - end
            if diff:
                relation = 'after the previous clip ends (a gap)' if diff > 0 else 'before the previous clip ends (an overlap)'
                report.add(loc, 'spine-gap', 'warning', 'starts {} frames {}'.format(two_decimals(abs(diff) / fd), relation))
            end = next_end
        diff = seq_start + duration - end
        if diff:
            report.add(place, 'spine-end', 'warning', 'the sequence ends {} frames {} the last clip ends'.format(two_decimals(abs(diff) / fd), 'after' if diff > 0 else 'before'))
    return len(values), off
