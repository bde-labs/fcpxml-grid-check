"""Offline tests for fcpxml-grid-check. Every file is a made-up string in memory."""
import io
import json
import unittest
from typing import Dict, List, Tuple

from fcpxml_grid_check.cli import FOOTER, USAGE, InputError, main

BASE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.10">
<resources>
<format id="r1" frameDuration="1/30s" width="1920" height="1080"/>
<asset id="r2" name="EXAMPLE CLIP" start="0s" duration="60s"/>
</resources>
<library><event name="EXAMPLE EVENT"><project name="EXAMPLE PROJECT">
<sequence format="r1" tcStart="0s" duration="10s">
<spine>
<asset-clip ref="r2" offset="0s" start="0s" duration="3s"/>
<transition offset="5/2s" duration="1s"/>
<gap offset="3s" duration="2s"/>
<asset-clip ref="r2" offset="5s" start="10s" duration="5s"/>
</spine>
</sequence>
</project></event></library>
</fcpxml>
"""

CLEAN = [
    "a.fcpxml - version info: fcpxml version 1.10",
    "a.fcpxml sequence[1] frame-rate info: 30.00 frames per second (frameDuration 1/30s)",
    "a.fcpxml - grid info: 10 time values checked in 1 sequence(s), 0 not on the frame grid",
]


def make(*pairs: Tuple[str, str]) -> str:
    text = BASE
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def run(files: Dict[str, str], *flags: str, missing: bool = False) -> Tuple[int, List[str], str]:
    def reader(path: str) -> bytes:
        if path not in files:
            raise InputError("cannot read the file")
        return files[path].encode("utf-8")

    stdout = io.StringIO()
    stderr = io.StringIO()
    argv = list(flags) + list(files) + (["missing.fcpxml"] if missing else [])
    code = main(argv, stdout, stderr, reader)
    return code, stdout.getvalue().splitlines(), stderr.getvalue()


def findings(lines: List[str]) -> List[str]:
    return [line for line in lines if not line.startswith("result ") and line != FOOTER]


class LayoutTests(unittest.TestCase):
    def test_clean_file_only_info(self) -> None:
        code, lines, err = run({"a.fcpxml": BASE})
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(lines, CLEAN + ["result files=1 errors=0 warnings=0 infos=3", FOOTER])

    def test_entity_not_parsed(self) -> None:
        text = BASE.replace("<!DOCTYPE fcpxml>", '<!DOCTYPE fcpxml [<!ENTITY x "1s">]>').replace(
            'duration="1s"', 'duration="&x;"', 1)
        code, lines, _ = run({"a.fcpxml": text})
        self.assertEqual(code, 2)
        self.assertEqual(findings(lines), [
            "a.fcpxml - layout error: the file declares an entity; it was not parsed"])

        utf16_text = text.replace('encoding="UTF-8"', 'encoding="UTF-16"')
        for enc in ("utf-16", "utf-16-le", "utf-16-be"):
            with self.subTest(encoding=enc):
                stdout = io.StringIO()
                stderr = io.StringIO()
                raw = utf16_text.encode(enc)
                code = main(["a.fcpxml"], stdout, stderr, lambda _p, b=raw: b)
                self.assertEqual(code, 2)
                self.assertEqual(findings(stdout.getvalue().splitlines()), [
                    "a.fcpxml - layout error: the file declares an entity; it was not parsed"])

        clean_utf16 = BASE.replace('encoding="UTF-8"', 'encoding="UTF-16"').encode("utf-16")
        stdout = io.StringIO()
        stderr = io.StringIO()
        self.assertEqual(main(["a.fcpxml"], stdout, stderr, lambda _p: clean_utf16), 0)
        self.assertEqual(findings(stdout.getvalue().splitlines()), CLEAN)

    def test_not_xml_and_wrong_root(self) -> None:
        code, lines, _ = run({"a.fcpxml": BASE.replace("</fcpxml>", ""),
                              "b.fcpxml": '<?xml version="1.0"?><FCPXML version="1.10"/>',
                              "c.fcpxml": BASE.replace('encoding="UTF-8"', 'encoding="X-NONE"')})
        self.assertEqual(code, 2)
        self.assertEqual(findings(lines), [
            "a.fcpxml - layout error: the file is not well-formed XML",
            "b.fcpxml - layout error: the root element is not fcpxml",
            "c.fcpxml - layout error: the file is not well-formed XML"])
        self.assertEqual(lines[-2], "result files=3 errors=3 warnings=0 infos=0")

    def test_version_problems(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(('<fcpxml version="1.10">', "<fcpxml>")),
                              "b.fcpxml": make(('version="1.10"', 'version="v1"'))})
        self.assertEqual(code, 1)
        self.assertEqual(findings(lines)[0], "a.fcpxml - layout error: fcpxml has no version")
        self.assertEqual(findings(lines)[3], "b.fcpxml - layout error: fcpxml version is not in the form N.N")

    def test_bad_time_values(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(
            ('<gap offset="3s" duration="2s"/>', '<gap offset="3s" duration="1.5s"/>'),
            ('offset="5s" start="10s" duration="5s"', 'start="{{start}}" duration="5s"'),
            ('<sequence format="r1" tcStart="0s" duration="10s">',
             '<sequence format="r1" tcStart="' + "9" * 101 + 's" duration="-1/30s">'),
            ('<transition offset="5/2s" duration="1s"/>', '<transition offset="5/2s" duration="1/0s"/>'))})
        self.assertEqual(code, 1)
        self.assertEqual(findings(lines), [
            "a.fcpxml - version info: fcpxml version 1.10",
            "a.fcpxml sequence[1] frame-rate info: 30.00 frames per second (frameDuration 1/30s)",
            "a.fcpxml sequence[1] layout error: sequence tcStart is not N/Ds or Ns",
            "a.fcpxml sequence[1] layout error: sequence duration is negative",
            "a.fcpxml sequence[1]/spine/transition[1] layout error: transition duration is not N/Ds or Ns",
            "a.fcpxml sequence[1]/spine/gap[1] layout error: gap duration is not N/Ds or Ns",
            "a.fcpxml sequence[1]/spine/asset-clip[2] layout warning: asset-clip has no offset; spine checks skipped",
            "a.fcpxml sequence[1]/spine/asset-clip[2] layout error: asset-clip start is not N/Ds or Ns",
            "a.fcpxml - grid info: 5 time values checked in 1 sequence(s), 0 not on the frame grid"])
        code, lines, _ = run({"b.fcpxml": make(
            (' duration="10s">', ">"), ('<gap offset="3s" duration="2s"/>', '<gap offset="3s"/>'),
            ('offset="0s" start="0s" duration="3s"', 'offset="0s" start="0s" duration="-3s"'))})
        self.assertEqual(code, 1)
        self.assertEqual(findings(lines)[2:], [
            "b.fcpxml sequence[1] layout warning: sequence has no duration; spine checks skipped",
            "b.fcpxml sequence[1]/spine/asset-clip[1] layout error: asset-clip duration is negative",
            "b.fcpxml sequence[1]/spine/gap[1] layout warning: gap has no duration; spine checks skipped",
            "b.fcpxml - grid info: 7 time values checked in 1 sequence(s), 0 not on the frame grid"])

    def test_spine_shape(self) -> None:
        code, lines, _ = run({
            "a.fcpxml": make(("<spine>", "<spine/><spine>")),
            "b.fcpxml": make(("<spine>", "<notspine>"), ("</spine>", "</notspine>")),
            "c.fcpxml": make(('<gap offset="3s" duration="2s"/>', '<marker start="3s" duration="1/30s"/>'))})
        self.assertEqual(code, 1)
        self.assertIn("a.fcpxml sequence[1] layout error: sequence has more than one spine", lines)
        self.assertIn("b.fcpxml sequence[1] layout error: sequence has no spine", lines)
        self.assertIn("c.fcpxml sequence[1]/spine/*[3] layout error: spine child is not a known clip element", lines)
        self.assertEqual([line for line in lines if " spine-" in line], [])
        self.assertIn("b.fcpxml - grid info: 2 time values checked in 1 sequence(s), 0 not on the frame grid", lines)

    def test_duplicate_format_and_no_sequence(self) -> None:
        code, lines, _ = run({
            "a.fcpxml": make(('<asset id="r2"', '<format id="r1" frameDuration="1/25s"/>\n'
                                               '<format frameDuration="1/25s"/>\n<asset id="r2"')),
            "b.fcpxml": make(('<project name="EXAMPLE PROJECT">', '<project name="EXAMPLE PROJECT"><nothing/>'),
                             ("<sequence ", "<compound "), ("</sequence>", "</compound>"))})
        self.assertEqual(code, 1)
        self.assertEqual(findings(lines), [
            "a.fcpxml - version info: fcpxml version 1.10",
            "a.fcpxml - layout error: a format id is defined more than once",
            CLEAN[1],
            CLEAN[2],
            "b.fcpxml - version info: fcpxml version 1.10",
            "b.fcpxml - sequence info: no sequence inside a project; no times checked"])


class FormatTests(unittest.TestCase):
    def test_project_resources_version_1_2(self) -> None:
        text = make(('<fcpxml version="1.10">\n<resources>', '<fcpxml version="1.2">\n<project>\n<resources>'),
                    ('<library><event name="EXAMPLE EVENT"><project name="EXAMPLE PROJECT">\n', ""),
                    ("</project></event></library>", "</project>"))
        code, lines, _ = run({"a.fcpxml": text})
        self.assertEqual(code, 0)
        self.assertEqual(findings(lines), [line.replace("1.10", "1.2") for line in CLEAN])

    def test_format_ref_problems(self) -> None:
        cases = [
            (('<sequence format="r1"', "<sequence"), "the sequence has no format attribute"),
            (('<sequence format="r1"', '<sequence format="r9"'),
             "the sequence format does not name a format in resources"),
            ((' frameDuration="1/30s"', ""), "the sequence format has no frameDuration"),
            (('frameDuration="1/30s"', 'frameDuration="0.0333s"'),
             "the sequence format frameDuration is not N/Ds or Ns"),
            (('frameDuration="1/30s"', 'frameDuration="0/30s"'),
             "the sequence format frameDuration is not positive"),
            (('frameDuration="1/30s"', 'frameDuration="-1/30s"'),
             "the sequence format frameDuration is not positive"),
        ]
        for pair, message in cases:
            with self.subTest(message=message):
                code, lines, _ = run({"a.fcpxml": make(pair)})
                self.assertEqual(code, 1)
                self.assertEqual(findings(lines), [
                    CLEAN[0], "a.fcpxml sequence[1] format-ref error: " + message,
                    "a.fcpxml - grid info: 0 time values checked in 1 sequence(s), 0 not on the frame grid"])

    def test_frame_duration_warning(self) -> None:
        code, lines, _ = run({
            "a.fcpxml": make(('frameDuration="1/30s"', 'frameDuration="15599/465000s"'),
                             ('<sequence format="r1" tcStart="0s" duration="10s">',
                              '<sequence format="r1" tcStart="0s" duration="10s"><!-- x -->')),
            "b.fcpxml": make(('frameDuration="1/30s"', 'frameDuration="100/3000s"')),
            "c.fcpxml": make(('frameDuration="1/30s"', 'frameDuration="1001/60000s"'),
                             ('tcStart="0s" duration="10s"', 'tcStart="0s" duration="1001/100s"'))})
        self.assertEqual(lines[1], "a.fcpxml sequence[1] frame-rate info: "
                                   "29.81 frames per second (frameDuration 15599/465000s)")
        self.assertEqual(lines[2], "a.fcpxml sequence[1] frame-duration warning: "
                                   "frameDuration 15599/465000s is not one of the 8 common frame durations")
        self.assertIn("b.fcpxml sequence[1] frame-rate info: 30.00 frames per second (frameDuration 100/3000s)", lines)
        self.assertIn("c.fcpxml sequence[1] frame-rate info: 59.94 frames per second (frameDuration 1001/60000s)", lines)
        self.assertEqual([line for line in lines if line[0] in "bc" and "frame-duration" in line], [])
        self.assertEqual(code, 1)


class GridTests(unittest.TestCase):
    def test_offset_off_grid(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(
            ('<asset-clip ref="r2" offset="5s" start="10s" duration="5s"/>',
             '<asset-clip ref="r2" offset="2071/900s" start="10s" duration="5s"/>'))})
        self.assertEqual(code, 1)
        self.assertIn("a.fcpxml sequence[1]/spine/asset-clip[2] grid error: asset-clip offset 2071/900s "
                      "is 69.03 frames at 1/30s (between frames 69 and 70)", lines)
        self.assertIn("a.fcpxml - grid info: 10 time values checked in 1 sequence(s), 1 not on the frame grid", lines)

    def test_ntsc_sequence_times(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(
            ('frameDuration="1/30s"', 'frameDuration="1001/30000s"'),
            ('tcStart="0s" duration="10s"', 'tcStart="3600s" duration="73/10s"'))})
        self.assertEqual(code, 1)
        self.assertEqual(lines[2:4], [
            "a.fcpxml sequence[1] grid error: sequence tcStart 3600s is 107,892.11 frames at 1001/30000s "
            "(between frames 107,892 and 107,893)",
            "a.fcpxml sequence[1] grid error: sequence duration 73/10s is 218.78 frames at 1001/30000s "
            "(between frames 218 and 219)"])
        self.assertIn("a.fcpxml - grid info: 10 time values checked in 1 sequence(s), 9 not on the frame grid", lines)

    def test_transition_grid_only(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(
            ('<transition offset="5/2s" duration="1s"/>', '<transition offset="-1/60s" duration="1s"/>'))})
        self.assertEqual(code, 1)
        only = BASE[:BASE.index("<spine>")] + '<spine>\n<transition offset="0s" duration="1s"/>\n' + BASE[BASE.index("</spine>"):]
        code_only, lines_only, _ = run({"b.fcpxml": only})
        self.assertEqual(code_only, 0)
        self.assertEqual([line for line in lines_only if " spine-" in line], [])
        self.assertIn("b.fcpxml - grid info: 4 time values checked in 1 sequence(s), 0 not on the frame grid", lines_only)
        self.assertEqual(findings(lines)[2:], [
            "a.fcpxml sequence[1]/spine/transition[1] grid error: transition offset -1/60s is -0.50 frames "
            "at 1/30s (between frames -1 and 0)",
            "a.fcpxml - grid info: 10 time values checked in 1 sequence(s), 1 not on the frame grid"])

    def test_audition_uses_active_child_duration(self) -> None:
        # Active child on-grid (inactive second child off-grid) passes cleanly and preserves spine continuity.
        on_grid = make((
            '<gap offset="3s" duration="2s"/>',
            '<audition offset="3s">'
            '<asset-clip ref="r2" start="0s" duration="2s"/>'
            '<asset-clip ref="r2" start="0s" duration="1/60s"/>'
            '</audition>',
        ))
        code, lines, _ = run({"a.fcpxml": on_grid})
        self.assertEqual(code, 0)
        self.assertEqual(findings(lines), CLEAN)

        # Active child off-grid is detected as a grid error and continuity checks still run.
        off_grid = make((
            '<asset-clip ref="r2" offset="0s" start="0s" duration="3s"/>',
            '<audition offset="0s">'
            '<asset-clip ref="r2" start="0s" duration="1/60s"/>'
            '<asset-clip ref="r2" start="0s" duration="3s"/>'
            '</audition>',
        ))
        code, lines, _ = run({"a.fcpxml": off_grid})
        self.assertEqual(code, 1)
        self.assertIn(
            "a.fcpxml sequence[1]/spine/audition[1] grid error: audition duration 1/60s "
            "is 0.50 frames at 1/30s (between frames 0 and 1)",
            lines,
        )
        self.assertIn(
            "a.fcpxml sequence[1]/spine/gap[1] spine-gap warning: "
            "starts 89.50 frames after the previous clip ends (a gap)",
            lines,
        )
        self.assertIn("a.fcpxml - grid info: 10 time values checked in 1 sequence(s), 1 not on the frame grid", lines)

        # Unknown active child in audition produces a layout error and skips spine continuity checks.
        bad_child = make((
            '<gap offset="3s" duration="2s"/>',
            '<audition offset="3s"><marker start="0s" duration="1/30s"/></audition>',
        ))
        code, lines, _ = run({"a.fcpxml": bad_child})
        self.assertEqual(code, 1)
        self.assertIn(
            "a.fcpxml sequence[1]/spine/audition[1] layout error: audition active child is not a known clip element",
            lines,
        )
        self.assertEqual([line for line in lines if " spine-" in line], [])

        # Empty audition with no duration warns and skips spine continuity checks.
        empty_audition = make(('<gap offset="3s" duration="2s"/>', '<audition offset="3s"/>'))
        code, lines, _ = run({"a.fcpxml": empty_audition})
        self.assertEqual(code, 0)
        self.assertIn(
            "a.fcpxml sequence[1]/spine/audition[1] layout warning: audition has no duration; spine checks skipped",
            lines,
        )
        self.assertEqual([line for line in lines if " spine-" in line], [])


class SpineTests(unittest.TestCase):
    def test_spine_start(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(('tcStart="0s"', 'tcStart="1/10s"')),
                              "b.fcpxml": make(('tcStart="0s"', 'tcStart="-1/10s"')),
                              "c.fcpxml": make((' tcStart="0s"', ""))})
        self.assertEqual(code, 0)
        self.assertEqual([line for line in lines if "spine-start" in line], [
            "a.fcpxml sequence[1]/spine/asset-clip[1] spine-start warning: "
            "the first clip starts 3.00 frames before the sequence tcStart",
            "b.fcpxml sequence[1]/spine/asset-clip[1] spine-start warning: "
            "the first clip starts 3.00 frames after the sequence tcStart"])
        self.assertEqual([line for line in lines if line.startswith("c.") and "warning" in line], [])
        self.assertIn("c.fcpxml - grid info: 9 time values checked in 1 sequence(s), 0 not on the frame grid", lines)

    def test_spine_gap_and_overlap(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(
            ('<gap offset="3s" duration="2s"/>', '<gap offset="91/30s" duration="59/30s"/>'),
            ('offset="5s" start="10s" duration="5s"', 'offset="149/30s" start="10s" duration="151/30s"'))})
        self.assertEqual(code, 0)
        self.assertEqual([line for line in lines if "spine-" in line], [
            "a.fcpxml sequence[1]/spine/gap[1] spine-gap warning: "
            "starts 1.00 frames after the previous clip ends (a gap)",
            "a.fcpxml sequence[1]/spine/asset-clip[2] spine-gap warning: "
            "starts 1.00 frames before the previous clip ends (an overlap)"])

    def test_spine_end(self) -> None:
        code, lines, _ = run({"a.fcpxml": make(('duration="10s">', 'duration="301/30s">')),
                              "b.fcpxml": make(('duration="10s">', 'duration="299/30s">'))})
        self.assertEqual(code, 0)
        self.assertEqual([line for line in lines if "spine-" in line], [
            "a.fcpxml sequence[1] spine-end warning: the sequence ends 1.00 frames after the last clip ends",
            "b.fcpxml sequence[1] spine-end warning: the sequence ends 1.00 frames before the last clip ends"])


class CliTests(unittest.TestCase):
    def test_usage_errors(self) -> None:
        for argv, problem in (([], "at least one FILE is required"),
                              (["--json", "--json", "a.fcpxml"], "--json given twice"),
                              (["-x", "a.fcpxml"], 'unexpected option "-x"')):
            with self.subTest(problem=problem):
                stdout = io.StringIO()
                stderr = io.StringIO()
                self.assertEqual(main(argv, stdout, stderr, lambda path: b""), 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertEqual(stderr.getvalue(), "error: {}\n{}\n".format(problem, USAGE))

    def test_input_error_other_files_checked(self) -> None:
        code, lines, err = run({"a.fcpxml": BASE}, missing=True)
        self.assertEqual(code, 2)
        self.assertEqual(err, "missing.fcpxml: input error: cannot read the file\n")
        self.assertEqual(lines, CLEAN + ["result files=2 errors=0 warnings=0 infos=3", FOOTER])

    def test_json_output(self) -> None:
        code, lines, err = run({"a.fcpxml": make(('tcStart="0s"', 'tcStart="1/60s"'))}, "--json", missing=True)
        self.assertEqual(code, 2)
        self.assertEqual(err, "missing.fcpxml: input error: cannot read the file\n")
        data = json.loads("\n".join(lines))
        self.assertEqual(sorted(data), ["errors", "files", "infos", "not_checked", "warnings"])
        self.assertEqual((data["errors"], data["warnings"], data["infos"]), (1, 2, 3))
        self.assertEqual(data["not_checked"], FOOTER)
        self.assertEqual(data["files"][0]["file"], "a.fcpxml")
        self.assertIsNone(data["files"][0]["input_error"])
        self.assertEqual(data["files"][1], {"file": "missing.fcpxml", "input_error": "cannot read the file",
                                            "findings": []})
        self.assertEqual(data["files"][0]["findings"][2], {
            "place": "sequence[1]", "check": "grid", "severity": "error",
            "message": "sequence tcStart 1/60s is 0.50 frames at 1/30s (between frames 0 and 1)"})


if __name__ == "__main__":
    unittest.main()
