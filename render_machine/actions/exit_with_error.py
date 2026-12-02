from typing import Any

from plain2code_console import console
from render_machine.actions.base_action import BaseAction
from render_machine.render_context import RenderContext
from render_machine.render_types import RenderError


class ExitWithError(BaseAction):
    SUCCESSFUL_OUTCOME = "error_handled"

    def execute(self, render_context: RenderContext, previous_action_payload: Any | None):
        # The stop reason is the error payload of the failed action, or the message stored when the
        # error was dispatched from a state callback. The log and the TUI both show this text.
        error_message = RenderError.get_display_message(
            previous_action_payload, fallback_message=render_context.last_error_message
        )
        render_context.last_error_message = error_message
        console.error(error_message)

        # A render can fail before any functionality is started, for example when a regeneration is
        # not possible. There is then no functionality to report as failed.
        if render_context.frid_context is not None:
            render_context.codeplain_api.fail_functional_requirement(
                render_context.frid_context.frid,
                module_name=render_context.module_name,
                run_state=render_context.run_state,
            )
            console.info(
                f"To continue regeneration from the last successfully regenerated functionality, "
                f"provide the --render-from {render_context.frid_context.frid} flag."
            )

        if render_context.run_state.render_id is not None:
            console.info(f"Regeneration ID: {render_context.run_state.render_id}")

        return self.SUCCESSFUL_OUTCOME, RenderError.encode(message=error_message).to_payload()
