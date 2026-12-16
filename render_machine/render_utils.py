import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Optional

if sys.platform == "linux":
    import fcntl

import file_utils
import git_utils
import plain_spec
from plain2code_console import MUTED_COLOR, RETRY_COLOR, SUCCESS_COLOR, console
from plain2code_exceptions import RenderCancelledError
from plain2code_utils import with_position

SCRIPT_EXECUTION_TIMEOUT = 120
TIMEOUT_ERROR_EXIT_CODE = 124
# Told to the fixers with a timed-out run: the run was stopped before it reported, so its output often shows no test
# result, and guessing at the implementation from it repeats the same timeout.
TIMEOUT_HINT = (
    " It was stopped, so the output may show no test result at all. A run that does not finish usually has a test"
    " that blocks: it waits for input that never comes (a prompt, a terminal, stdin), for a subprocess or server"
    " that does not exit, or on a lock or a network call. Find the test that blocks and why before changing anything"
    " else: a timeout on each blocking call in the tests turns the hang into a reported failure whose message shows"
    " what to fix."
)
POLL_INTERVAL_SECONDS = 0.2
SIGTERM_GRACE_PERIOD_SECONDS = 0.2
STDOUT_READ_TIMEOUT_SECONDS = 2
F_SETPIPE_SIZE = 1031  # Linux-only constant
PIPE_SIZE_KB = 1024  # 1MB


def revert_changes_for_frid(render_context):
    if render_context.is_regenerate:
        # The functionalities after the regenerated one stay implemented, so a reset to the previous
        # functionality would remove their code. Only the changes of this regeneration are removed.
        git_utils.revert_to_last_finished_commit(render_context.build_folder, render_context.module_name)
        return
    if render_context.frid_context.frid is not None:
        previous_frid = plain_spec.get_previous_frid(render_context.plain_source_tree, render_context.frid_context.frid)
        render_context.plain_module.revert_code_to_frid(previous_frid)


def print_inputs(render_context, existing_files_content, message):
    tmp_resources_list = []
    plain_spec.collect_linked_resources(
        render_context.plain_source_tree,
        tmp_resources_list,
        [
            plain_spec.DEFINITIONS,
            plain_spec.NON_FUNCTIONAL_REQUIREMENTS,
            plain_spec.FUNCTIONAL_REQUIREMENTS,
        ],
        False,
        render_context.frid_context.frid,
    )
    console.print_resources(tmp_resources_list, render_context.frid_context.linked_resources)

    console.print_files(
        message,
        render_context.build_folder,
        existing_files_content,
        style=console.INPUT_STYLE,
    )


def _kill_process(proc: subprocess.Popen) -> None:
    """Kill a process and its entire process group."""
    if sys.platform != "win32":
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except OSError:
            proc.terminate()
    else:
        proc.terminate()
    try:
        proc.wait(timeout=SIGTERM_GRACE_PERIOD_SECONDS)
    except subprocess.TimeoutExpired:
        if sys.platform != "win32":
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except OSError:
                proc.kill()
        else:
            proc.kill()


def _sanitize_script_output(script_output: str) -> str:
    # this function removes the escape codes that clear the console
    clear_console_escape_codes_pattern = r"(?:\033\[[^a-zA-Z]*[a-zA-Z])*\033\[2J(?:\033\[[^a-zA-Z]*[a-zA-Z])*"

    pattern = re.compile(clear_console_escape_codes_pattern)
    parts = pattern.split(script_output)

    # take only the part after the last clear console escape code
    return parts[-1] if len(parts) > 1 else script_output


def execute_script(  # noqa: C901
    script: str,
    scripts_args: list[str],
    script_type: str,
    frid: Optional[str] = None,
    module: Optional[str] = None,
    frid_position: Optional[str] = None,
    timeout: Optional[int] = None,
    stop_event: Optional[threading.Event] = None,
) -> tuple[int, str, Optional[str]]:
    temp_file_path = None
    script_timeout = timeout if timeout is not None else SCRIPT_EXECUTION_TIMEOUT

    script_path = file_utils.add_current_path_if_no_path(script)
    if sys.platform == "win32":
        if not script_path.lower().endswith(".ps1"):
            raise ValueError(f"On Windows, only PowerShell (.ps1) scripts are supported, but got: {script_path}")
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script_path] + scripts_args
    else:
        cmd = [script_path] + scripts_args

    start_time = time.time()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=(sys.platform != "win32"),
    )

    if sys.platform == "linux":
        # Set the pipe size to 1MB to avoid buffer overflows
        fcntl.fcntl(proc.stdout.fileno(), F_SETPIPE_SIZE, PIPE_SIZE_KB * 1024)  # 1MB

    # Drain stdout in a background thread to prevent pipe buffer deadlock.
    # macOS has a 64KB pipe buffer; without continuous draining, scripts that produce
    # more output than that block on write and never exit, causing spurious timeouts.
    output_chunks: list[str] = []

    def _drain_stdout() -> None:
        try:
            for chunk in iter(lambda: proc.stdout.read(8192), ""):
                output_chunks.append(chunk)
        except (OSError, ValueError):
            pass

    reader = threading.Thread(target=_drain_stdout, daemon=True)
    reader.start()

    try:
        while proc.poll() is None:
            if time.time() - start_time >= script_timeout:
                _kill_process(proc)
                reader.join(timeout=2)
                partial_stdout = "".join(output_chunks)
                exc = subprocess.TimeoutExpired(cmd, script_timeout)
                exc.stdout = partial_stdout
                raise exc
            if stop_event is not None:
                stop_event.wait(timeout=POLL_INTERVAL_SECONDS)
                if stop_event.is_set():
                    _kill_process(proc)
                    raise RenderCancelledError()
            else:
                time.sleep(POLL_INTERVAL_SECONDS)

        # Wait for the reader to finish draining remaining output.
        # Close stdout if child processes keep the pipe open beyond the grace period.
        reader.join(timeout=STDOUT_READ_TIMEOUT_SECONDS)
        if reader.is_alive():
            proc.stdout.close()
            reader.join(timeout=1)
        stdout = "".join(output_chunks)
        elapsed_time = time.time() - start_time

        sanitized_script_output = _sanitize_script_output(stdout)

        with tempfile.NamedTemporaryFile(
            mode="w+", encoding="utf-8", delete=False, suffix=".script_output"
        ) as temp_file:
            temp_file.write(f"\n═════════════════════════ {script_type} Script Output ═════════════════════════\n")
            temp_file.write(sanitized_script_output)
            temp_file.write("\n══════════════════════════════════════════════════════════════════════\n")
            temp_file_path = temp_file.name
            if proc.returncode != 0:
                temp_file.write(f"{script_type} script {script} failed with exit code {proc.returncode}.\n")
            else:
                temp_file.write(f"{script_type} script {script} successfully passed.\n")
            temp_file.write(f"{script_type} script execution time: {elapsed_time:.2f} seconds.\n")

        console.debug(f"{script_type} script output stored in: {temp_file_path.strip()}", color=MUTED_COLOR)

        frid_label = with_position(frid, frid_position)
        if proc.returncode != 0:
            if frid is not None:
                console.info(
                    f"↻ The {script_type} script for functionality ID {frid_label} of module {module} has failed. "
                    f"Initiating the patching mode to automatically correct the discrepancies.",
                    color=RETRY_COLOR,
                )
            else:
                console.info(
                    f"↻ The {script_type} script has failed. "
                    f"Initiating the patching mode to automatically correct the discrepancies.",
                    color=RETRY_COLOR,
                )
        else:
            if frid is not None:
                console.info(
                    f"✓ The {script_type} script for functionality ID {frid_label} of module {module} "
                    f"has passed successfully.",
                    color=SUCCESS_COLOR,
                )
            else:
                console.info(f"✓ All {script_type} scripts have passed successfully.", color=SUCCESS_COLOR)

        return proc.returncode, sanitized_script_output, temp_file_path

    except RenderCancelledError:
        raise
    except subprocess.TimeoutExpired as e:
        with tempfile.NamedTemporaryFile(
            mode="w+", encoding="utf-8", delete=False, suffix=".script_timeout"
        ) as temp_file:
            temp_file.write(f"{script_type} script {script} timed out after {script_timeout} seconds.")
            if e.stdout:
                decoded_output = e.stdout.decode("utf-8") if isinstance(e.stdout, bytes) else e.stdout
                temp_file.write(f"{script_type} script partial output before the timeout:\n{decoded_output}")
            else:
                temp_file.write(f"{script_type} script did not produce any output before the timeout.")
            temp_file_path = temp_file.name
        console.warning(
            f"The {script_type} script timed out after {script_timeout} seconds. {script_type} script output stored in: {temp_file_path}"
        )

        partial_output = ""
        if e.stdout:
            decoded = e.stdout.decode("utf-8") if isinstance(e.stdout, bytes) else e.stdout
            sanitized = _sanitize_script_output(decoded)
            if sanitized:
                partial_output = f"\nPartial test script output:\n{sanitized}"
        return (
            TIMEOUT_ERROR_EXIT_CODE,
            f"{script_type} script did not finish in {script_timeout} seconds.{TIMEOUT_HINT}{partial_output}",
            temp_file_path,
        )
