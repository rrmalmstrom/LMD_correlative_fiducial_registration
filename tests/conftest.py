"""Shared test setup: make the suite fast.

Almost every end-to-end test runs a whole registration, and each run drew the
three-page QC plots PDF with matplotlib (about 0.85 s each). Those tests are
about the registration's decisions, files and messages, not about what the
plots look like.

So by default `save_qc_plots_pdf` is replaced by an instant stand-in that
writes a tiny placeholder file at the same path (so "the plots file exists" and
"the plots file was deleted/overwritten" checks still work). The REAL drawing
is still tested, where it belongs:

- tests/test_plotting.py (every plot function, and the page counts 3 and 2
  through pypdf), and
- any test marked  @pytest.mark.real_plots  (two end-to-end tests in
  tests/test_cli.py keep the real PDF in the loop through the command line).
"""

from __future__ import annotations

from pathlib import Path

import pytest

import lmd_fiducial_matching.cli as cli_module
import lmd_fiducial_matching.plotting as plotting_module


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "real_plots: draw the real QC plots PDF instead of the instant stand-in",
    )


def _instant_pdf(*args, **kwargs):
    """Stand-in for plotting.save_qc_plots_pdf: same arguments, writes a small
    placeholder. `output_path` is the last positional or a keyword argument."""
    output_path = kwargs.get("output_path", args[-1] if args else None)
    Path(output_path).write_bytes(
        b"%PDF-1.4\n% placeholder written by the test suite\n"
    )


@pytest.fixture(autouse=True)
def fast_plots(request, monkeypatch):
    if request.node.get_closest_marker("real_plots") is not None:
        return
    if request.module.__name__.endswith("test_plotting"):
        return
    monkeypatch.setattr(cli_module, "save_qc_plots_pdf", _instant_pdf)
    monkeypatch.setattr(plotting_module, "save_qc_plots_pdf", _instant_pdf)
