"""Render completion summary display."""

from typing import Optional

from plain2code_console import console
from plain2code_state import RunState
from usage_summary import format_usage_summary


def print_exit_summary(
    run_state: RunState,
    spec_filename: str,
    error_message: Optional[str] = None,
) -> None:
    """Print render outcome after the TUI exits (terminal restored)."""
    console.quiet = False

    if run_state.render_succeeded:
        msg = "\n[#79FC96]✓ regeneration completed\n\n"
    elif run_state.render_cancelled:
        msg = "\n[#FFFFFF]— regeneration canceled\n\n"
    else:
        msg = "\n[#FF6B6B]✗ regeneration failed\n\n"
    msg += f"  [#8E8F91]regeneration id:\t\t[#FFFFFF]{run_state.render_id}\n"
    msg += f"  [#8E8F91]input file:\t\t\t[#FFFFFF]{spec_filename}\n"
    msg += f"  [#8E8F91]generated code folder:\t[#FFFFFF]{run_state.render_generated_code_path or '-'}\n\n"
    msg += format_usage_summary(run_state.rendered_functionalities, run_state.render_time_accumulated) + "\n"
    console.print(msg)

    if not run_state.render_succeeded and error_message:
        console.error(error_message)
    console.quiet = True
