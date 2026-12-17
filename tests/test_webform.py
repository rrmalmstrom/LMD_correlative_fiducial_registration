"""Tests for webform.py: reading what the browser sent, and deciding what to run.

Pure functions, no server and no engine run, so everything here is instant.
Outside input (file names, field text, sizes) is adversarial by default:
the browser is trusted no more than a typed command line.
"""

from __future__ import annotations

import pytest

from lmd_fiducial_matching.webform import (
    MAX_FILE_BYTES,
    MAX_UPLOAD_BYTES,
    FormProblem,
    RunPlan,
    UploadedFile,
    parse_multipart,
    plan_run,
    safe_local_name,
    mode_banner,
)

BOUNDARY = "XBOUNDARYX"
CONTENT_TYPE = f"multipart/form-data; boundary={BOUNDARY}"


def _body(fields: dict, files: dict | None = None) -> bytes:
    parts = []
    for name, value in fields.items():
        parts.append(
            f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        )
    for name, (filename, content) in (files or {}).items():
        parts.append(
            f"--{BOUNDARY}\r\n"
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            "Content-Type: text/plain\r\n\r\n"
        )
        parts.append(content if isinstance(content, str) else content.decode("latin-1"))
        parts.append("\r\n")
    parts.append(f"--{BOUNDARY}--\r\n")
    return "".join(parts).encode("utf-8", errors="surrogateescape")


# ---------------------------------------------------------------------------
# parse_multipart
# ---------------------------------------------------------------------------


def test_fields_and_files_are_separated():
    body = _body({"barcode": "S001"}, {"instrument": ("S001_scope.txt", "a,b\n1,2\n")})
    fields, files = parse_multipart(CONTENT_TYPE, body)
    assert fields == {"barcode": "S001"}
    assert files["instrument"].name == "S001_scope.txt"
    assert files["instrument"].content == b"a,b\n1,2\n"


def test_non_ascii_text_in_a_field_survives():
    body = _body({"output_dir": "/Users/Zoë/Résultats"})
    fields, _ = parse_multipart(CONTENT_TYPE, body)
    assert fields["output_dir"] == "/Users/Zoë/Résultats"


def test_a_file_with_no_name_chosen_is_treated_as_not_given():
    """A browser sends an empty filename when no file was picked."""
    body = _body({}, {"lmd_fiducials": ("", "")})
    _, files = parse_multipart(CONTENT_TYPE, body)
    assert "lmd_fiducials" not in files


def test_the_original_file_name_is_kept_untouched_for_display():
    body = _body({}, {"instrument": ("../../etc/passwd", "x")})
    _, files = parse_multipart(CONTENT_TYPE, body)
    # Kept exactly as sent (it is only ever shown and used for the barcode
    # check); it is never turned into a path (see safe_local_name).
    assert files["instrument"].name == "../../etc/passwd"


@pytest.mark.parametrize(
    "content_type",
    [
        "",
        "text/plain",
        "application/json",
        "multipart/form-data",  # no boundary
        "multipart/form-data; boundary=",
    ],
)
def test_wrong_or_missing_content_type_is_refused(content_type):
    with pytest.raises(FormProblem):
        parse_multipart(content_type, b"whatever")


def test_garbage_body_is_refused_cleanly_not_with_a_traceback():
    with pytest.raises(FormProblem):
        parse_multipart(CONTENT_TYPE, b"\x00\xff not multipart at all")


def test_an_empty_body_gives_no_fields_and_no_files_or_a_clean_refusal():
    try:
        fields, files = parse_multipart(CONTENT_TYPE, b"")
    except FormProblem:
        return
    assert fields == {} and files == {}


def test_a_file_over_the_size_limit_is_refused():
    big = "x" * (MAX_FILE_BYTES + 1)
    body = _body({}, {"instrument": ("a.txt", big)})
    with pytest.raises(FormProblem, match="too large|too big|larger"):
        parse_multipart(CONTENT_TYPE, body)


def test_a_whole_request_over_the_size_limit_is_refused_before_parsing():
    with pytest.raises(FormProblem):
        parse_multipart(CONTENT_TYPE, b"x" * (MAX_UPLOAD_BYTES + 1))


def test_the_limits_are_small_because_these_are_small_text_files():
    assert MAX_FILE_BYTES <= 5 * 1024 * 1024
    assert MAX_UPLOAD_BYTES <= 20 * 1024 * 1024


# ---------------------------------------------------------------------------
# safe_local_name: the tool's own made-up names for uploaded files
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("hostile", ["../../x", "/etc/passwd", "a/b", "a\\b", "..", ""])
def test_safe_local_names_never_contain_the_uploaded_name_or_a_separator(hostile):
    name = safe_local_name("instrument")
    assert "/" not in name and "\\" not in name and ".." not in name
    assert name == safe_local_name("instrument")  # same slot, same name
    assert hostile not in name or hostile == ""


def test_each_slot_gets_a_different_safe_name():
    names = {
        safe_local_name(slot)
        for slot in ("lmd_fiducials", "instrument", "intended_fiducials")
    }
    assert len(names) == 3


def test_an_unknown_slot_is_refused():
    with pytest.raises(FormProblem):
        safe_local_name("../../evil")


# ---------------------------------------------------------------------------
# plan_run: Register or Preview, and the plain-word problems
# ---------------------------------------------------------------------------


def _file(name="S001_x.txt", content=b"x"):
    return UploadedFile(name=name, content=content)


def _good_fields(**changes):
    fields = {
        "instrument_type": "palmrobo",
        "target_radius": "15",
        "barcode": "S001",
        "ignore_barcode": "",
        "output_dir": "/tmp/out",
    }
    fields.update(changes)
    return fields


def _good_files(with_lmd=True):
    files = {
        "instrument": _file("S001_scope.txt"),
        "intended_fiducials": _file("intended.txt"),
    }
    if with_lmd:
        files["lmd_fiducials"] = _file("S001_lmd.txt")
    return files


def test_with_the_lmd_file_the_plan_is_register():
    plan = plan_run(_good_fields(), _good_files(with_lmd=True))
    assert isinstance(plan, RunPlan)
    assert plan.mode == "register"
    assert plan.barcode == "S001"
    assert plan.ignore_barcode is False
    assert plan.target_radius == 15
    assert plan.output_dir == "/tmp/out"
    assert plan.instrument_type == "palmrobo"


def test_without_the_lmd_file_the_plan_is_preview():
    plan = plan_run(_good_fields(), _good_files(with_lmd=False))
    assert plan.mode == "preview"


def test_ignore_tick_with_empty_barcode_means_ignore():
    plan = plan_run(
        _good_fields(barcode="", ignore_barcode="on"), _good_files(with_lmd=True)
    )
    assert plan.ignore_barcode is True
    assert plan.barcode is None


def test_ignore_tick_together_with_a_barcode_is_a_problem_not_a_silent_choice():
    with pytest.raises(FormProblem, match="barcode"):
        plan_run(
            _good_fields(barcode="S001", ignore_barcode="on"),
            _good_files(),
        )


def test_register_needs_a_barcode_or_the_ignore_tick():
    with pytest.raises(FormProblem, match="[Bb]arcode"):
        plan_run(_good_fields(barcode="", ignore_barcode=""), _good_files())


def test_preview_may_leave_the_barcode_empty():
    plan = plan_run(
        _good_fields(barcode="", ignore_barcode=""), _good_files(with_lmd=False)
    )
    assert plan.mode == "preview"
    assert plan.barcode is None and plan.ignore_barcode is False


def test_blank_barcode_with_spaces_counts_as_empty():
    with pytest.raises(FormProblem, match="[Bb]arcode"):
        plan_run(_good_fields(barcode="   ", ignore_barcode=""), _good_files())


@pytest.mark.parametrize("missing", ["instrument", "intended_fiducials"])
def test_a_missing_required_file_is_named_in_plain_words(missing):
    files = _good_files()
    del files[missing]
    with pytest.raises(FormProblem) as caught:
        plan_run(_good_fields(), files)
    assert "file" in str(caught.value).lower()


def test_every_problem_is_reported_at_once_not_one_per_try():
    files = {}
    with pytest.raises(FormProblem) as caught:
        plan_run(_good_fields(output_dir="", target_radius="x"), files)
    message = str(caught.value)
    assert "instrument" in message.lower()
    assert "intended" in message.lower()
    assert "output" in message.lower()
    assert "radius" in message.lower()


@pytest.mark.parametrize("radius", ["", "abc", "0", "-5", "nan", "inf", "1e999"])
def test_bad_target_radius_is_refused(radius):
    with pytest.raises(FormProblem, match="radius"):
        plan_run(_good_fields(target_radius=radius), _good_files())


def test_decimal_radius_is_accepted():
    assert (
        plan_run(_good_fields(target_radius="12.5"), _good_files()).target_radius
        == 12.5
    )


def test_blank_output_folder_is_refused():
    with pytest.raises(FormProblem, match="[Oo]utput folder"):
        plan_run(_good_fields(output_dir="   "), _good_files())


def test_unknown_instrument_type_is_refused():
    with pytest.raises(FormProblem, match="[Ii]nstrument type"):
        plan_run(_good_fields(instrument_type="../../evil"), _good_files())


def test_missing_instrument_type_is_refused():
    fields = _good_fields()
    del fields["instrument_type"]
    with pytest.raises(FormProblem, match="[Ii]nstrument type"):
        plan_run(fields, _good_files())


def test_an_over_long_field_is_refused():
    with pytest.raises(FormProblem):
        plan_run(_good_fields(barcode="x" * 100000), _good_files())


# ---------------------------------------------------------------------------
# mode_banner: the words that state what the run will do
# ---------------------------------------------------------------------------


def test_banner_for_register_says_it_writes_an_lmd_file():
    text = mode_banner(has_lmd_fiducials=True)
    assert "Register" in text and "LMD file" in text


def test_banner_for_preview_says_no_lmd_file_is_written():
    text = mode_banner(has_lmd_fiducials=False)
    assert "Preview" in text and "no lmd file" in text.lower()
