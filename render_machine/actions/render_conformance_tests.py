import os
from typing import Any

import file_utils
import plain_spec
from memory_management import MemoryManager
from plain2code_console import console
from render_machine.actions import prepare_testing_environment
from render_machine.actions.base_action import BaseAction
from render_machine.implementation_code_helpers import ImplementationCodeHelpers
from render_machine.render_context import RenderContext
from render_machine.render_types import AcceptanceTestPhase, TestExecutionPhase


class RenderConformanceTests(BaseAction):
    SUCCESSFUL_OUTCOME = "conformance_test_rendered"

    def execute(self, render_context: RenderContext, _previous_action_payload: Any | None):
        prepare_testing_environment.start_in_background(render_context)
        if self._should_render_conformance_tests(render_context):
            return self._render_conformance_tests(render_context)
        else:
            return self._render_acceptance_test(render_context)

    def _should_render_conformance_tests(self, render_context: RenderContext) -> bool:
        """Check if we should render full conformance tests (first time) vs just acceptance tests (incremental)."""

        ctx = render_context.conformance_tests_running_context

        # If we're in regression phase, tests already exist - don't render anything new
        if ctx.execution_phase == TestExecutionPhase.RUNNING_REGRESSION:
            return True  # Return True to skip rendering (conformance tests already exist)

        # Render full conformance tests when:
        # 1. NOT_STARTED: First render, before acceptance tests begin
        if ctx.acceptance_test_phase == AcceptanceTestPhase.NOT_STARTED:
            return True

        # 2. NOT_APPLICABLE: No acceptance tests defined, always use full conformance test path
        if ctx.acceptance_test_phase == AcceptanceTestPhase.NOT_APPLICABLE:
            # Return True so _render_conformance_tests() is called, which will skip if tests already exist
            return True

        # 3. All other cases (IN_PROGRESS, COMPLETED): Render acceptance tests incrementally
        return False

    def _render_conformance_tests(self, render_context: RenderContext):
        # Check if tests already exist (e.g., during regression) - if so, skip rendering
        if not render_context.conformance_tests_running_context.current_conformance_tests_exist():
            console.info("Implementing test requirements:")
            console.print_list(
                render_context.conformance_tests_running_context.current_testing_frid_specifications[
                    plain_spec.TEST_REQUIREMENTS
                ],
                style=console.INFO_STYLE,
            )
            # frid and module_name identify the functionality being rendered, which is what the API
            # reserved credits for. The functionality under test is carried by functional_requirement
            # and existing_folder_names, and may be an earlier one during regression.
            fr_subfolder_name = render_context.codeplain_api.generate_folder_name_from_functional_requirement(
                frid=render_context.frid_context.frid,
                module_name=render_context.module_name,
                functional_requirement=render_context.conformance_tests_running_context.current_testing_frid_specifications[
                    plain_spec.FUNCTIONAL_REQUIREMENTS
                ][
                    -1
                ],
                existing_folder_names=render_context.conformance_tests.fetch_existing_conformance_test_folder_names(
                    render_context.conformance_tests_running_context.current_testing_module_name
                ),
                run_state=render_context.run_state,
            )

            conformance_tests_folder_name = os.path.join(
                render_context.conformance_tests.get_module_conformance_tests_folder(render_context.module_name),
                fr_subfolder_name,
            )

            console.debug(f"Storing conformance test files in subfolder {conformance_tests_folder_name}/")

            conformance_tests_json = render_context.conformance_tests_running_context.get_conformance_tests_json(
                render_context.conformance_tests_running_context.current_testing_module_name
            )
            conformance_tests_json[render_context.conformance_tests_running_context.current_testing_frid] = {
                "folder_name": conformance_tests_folder_name,
                "functional_requirement": render_context.frid_context.specifications[
                    plain_spec.FUNCTIONAL_REQUIREMENTS
                ][-1],
            }
            RenderConformanceTests._keep_specification_order(
                conformance_tests_json, list(plain_spec.get_frids(render_context.plain_source_tree))
            )
        else:
            conformance_tests_folder_name = (
                render_context.conformance_tests_running_context.get_current_conformance_test_folder_name()
            )

        _, existing_files_content = ImplementationCodeHelpers.fetch_existing_files(render_context.build_folder)
        _, memory_files_content = MemoryManager.fetch_memory_files(render_context.memory_manager.memory_folder)
        tmp_resources_list = []
        plain_spec.collect_linked_resources(
            render_context.plain_source_tree,
            tmp_resources_list,
            [
                plain_spec.DEFINITIONS,
                plain_spec.TEST_REQUIREMENTS,
                plain_spec.FUNCTIONAL_REQUIREMENTS,
            ],
            False,
            render_context.frid_context.frid,
        )
        console.print_resources(tmp_resources_list, render_context.frid_context.linked_resources)

        console.print_files(
            "Files sent as input for generating conformance tests:",
            render_context.build_folder,
            existing_files_content,
            style=console.INPUT_STYLE,
        )

        response_files, traceability = render_context.codeplain_api.render_conformance_tests(
            render_context.frid_context.frid,
            render_context.conformance_tests_running_context.current_testing_frid,
            render_context.plain_source_tree,
            render_context.frid_context.linked_resources,
            existing_files_content,
            memory_files_content,
            render_context.module_name,
            render_context.get_required_modules_functionalities(),
            conformance_tests_folder_name,
            render_context.conformance_tests_running_context.get_conformance_tests_json(
                render_context.conformance_tests_running_context.current_testing_module_name
            ),
            run_state=render_context.run_state,
            is_regeneration=render_context.is_regenerate,
        )

        self._warn_about_untraced_scenarios(render_context, traceability)

        file_utils.store_response_files(conformance_tests_folder_name, response_files, [])

        console.print_files(
            "Conformance test files generated:",
            conformance_tests_folder_name,
            response_files,
            style=console.OUTPUT_STYLE,
        )

        return self.SUCCESSFUL_OUTCOME, None

    @staticmethod
    def _keep_specification_order(conformance_tests_json: dict, frids: list[str]) -> None:
        """Put the entries back in the order of the functionalities in the specification.

        A regeneration, or conformance tests written again, removes the entry and adds it at the end.
        A module that requires this one runs these tests in the order of the entries.
        """
        ordered = sorted(
            conformance_tests_json.items(), key=lambda item: frids.index(item[0]) if item[0] in frids else len(frids)
        )
        conformance_tests_json.clear()
        conformance_tests_json.update(ordered)

    @staticmethod
    def _warn_about_untraced_scenarios(render_context: RenderContext, traceability: dict) -> None:
        """Warn about a scenario with no test, a test that implements no scenario, and a scenario
        with more than one test.

        Both test renders report the same traceability, so both are checked the same way. A render
        that writes a test the specification did not ask for, or leaves one it did ask for unwritten,
        must say so instead of reporting success.
        """
        frid = render_context.testing_functionality_label()

        missing = traceability.get("missing") or []
        if missing:
            console.warning(f"No conformance test was generated for {frid} scenarios: {', '.join(missing)}.")

        extra = traceability.get("extra") or []
        if extra:
            console.warning(f"Conformance tests of {frid} that implement no scenario: {', '.join(extra)}.")

        duplicated = traceability.get("duplicated") or []
        if duplicated:
            console.warning(
                f"More than one conformance test of {frid} implements the scenarios: {', '.join(duplicated)}."
            )

    def _render_acceptance_test(self, render_context: RenderContext):
        if plain_spec.ACCEPTANCE_TESTS not in render_context.frid_context.specifications:
            # If there are no acceptance tests defined, continue.
            return self.SUCCESSFUL_OUTCOME, None

        ctx = render_context.conformance_tests_running_context

        # Get the current acceptance scenario being rendered (completed count is 1-based)
        scenario = render_context.frid_context.specifications[plain_spec.ACCEPTANCE_TESTS][
            ctx.acceptance_tests_completed - 1
        ]

        # This action is entered through more than one path, and the counter above belongs to the
        # state machine, not to the action. A path that enters it again without the counter moving
        # asks for a scenario that already has a test. Rendering it again costs a call and lets the
        # render write a second test for the one scenario.
        if scenario["id"] in ctx.rendered_acceptance_scenarios:
            console.warning(
                f"The acceptance scenario {scenario['id']} already has a test. It is not regenerated again."
            )
            return self.SUCCESSFUL_OUTCOME, None

        _, existing_files_content = ImplementationCodeHelpers.fetch_existing_files(render_context.build_folder)
        _, memory_files_content = MemoryManager.fetch_memory_files(render_context.memory_manager.memory_folder)
        (
            conformance_tests_files,
            conformance_tests_files_content,
        ) = render_context.conformance_tests.fetch_existing_conformance_test_files(
            render_context.module_name,
            render_context.required_modules,
            ctx.current_testing_module_name,
            ctx.get_current_conformance_test_folder_name(),
        )

        console.info(f"Generating acceptance test for scenario {scenario['id']}.")

        response_files, traceability = render_context.codeplain_api.render_acceptance_tests(
            render_context.frid_context.frid,
            render_context.plain_source_tree,
            render_context.frid_context.linked_resources,
            existing_files_content,
            memory_files_content,
            conformance_tests_files_content,
            render_context.module_name,
            render_context.get_required_modules_functionalities(),
            scenario["id"],
            run_state=render_context.run_state,
        )

        self._warn_about_untraced_scenarios(render_context, traceability)
        ctx.rendered_acceptance_scenarios.append(scenario["id"])

        conformance_tests_folder_name = ctx.get_current_conformance_test_folder_name()

        file_utils.store_response_files(conformance_tests_folder_name, response_files, conformance_tests_files)
        console.print_files(
            f"Conformance test files in folder {conformance_tests_folder_name} updated:",
            conformance_tests_folder_name,
            response_files,
            style=console.OUTPUT_STYLE,
        )
        return self.SUCCESSFUL_OUTCOME, None
