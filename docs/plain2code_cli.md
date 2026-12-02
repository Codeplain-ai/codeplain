# Plain2Code CLI Reference

```text
usage: generate_cli.py [-h] [--verbose] [--base-folder BASE_FOLDER]
                       [--build-folder BUILD_FOLDER]
                       [--log-to-file | --no-log-to-file]
                       [--log-file-name LOG_FILE_NAME]
                       [--config-name CONFIG_NAME]
                       [--render-range RENDER_RANGE | --render-from RENDER_FROM | --regenerate REGENERATE]
                       [--force-render] [--unittests-script UNITTESTS_SCRIPT]
                       [--conformance-tests-script CONFORMANCE_TESTS_SCRIPT]
                       [--prepare-environment-script PREPARE_ENVIRONMENT_SCRIPT]
                       [--test-script-timeout TEST_SCRIPT_TIMEOUT]
                       [--api [API]] [--api-key API_KEY] [--full-plain]
                       [--dry-run] [--replay-with REPLAY_WITH]
                       [--job-tag JOB_TAG] [--template-dir TEMPLATE_DIR]
                       [--tests-folder TESTS_FOLDER] [--copy-build]
                       [--build-dest BUILD_DEST] [--copy-conformance-tests]
                       [--conformance-tests-dest CONFORMANCE_TESTS_DEST]
                       [--render-machine-graph]
                       [--logging-config-path LOGGING_CONFIG_PATH]
                       [--headless] [--exit-when-done | --no-exit-when-done]
                       [--status] [--version]
                       [filename]

Regenerate target code from plain code. Path arguments resolve based on where
they were written: values given on the command line are resolved against the
current working directory, values read from config.yaml are resolved against
the config file's directory, and defaults are resolved against the directory
containing the plain file. Absolute paths (and paths starting with '~') are
used as-is.

positional arguments:
  filename              Path to the plain file to regenerate code from. The
                        directory containing this file has highest precedence
                        for template loading, so you can place custom
                        templates here to override the defaults. See
                        --template-dir for more details about template
                        loading.

options:
  -h, --help            show this help message and exit
  --verbose, -v         Set default log level to DEBUG for TUI and file logs
  --base-folder BASE_FOLDER
                        Base folder for the build files
  --build-folder BUILD_FOLDER
                        Folder for build files
  --log-to-file, --no-log-to-file
                        Enable logging to a file. Defaults to True. Set to
                        False to disable.
  --log-file-name LOG_FILE_NAME
                        Name of the log file. Defaults to 'codeplain.log'. If
                        a file already exists at the resolved path, it will be
                        overwritten by the current logs.
  --render-range RENDER_RANGE
                        Specify a range of functionalities to regenerate (e.g.
                        `add-task`, `add-task,list-tasks`). Use comma to
                        separate start and end IDs. If only one functionality
                        ID is provided, only that functionality is
                        regenerated. Range is inclusive of both start and end
                        IDs. The code is first reset to the functionality
                        before the range. To regenerate one functionality and
                        keep the functionalities after it, use --regenerate.
  --render-from RENDER_FROM
                        Continue generation starting from this specific
                        functionality (e.g. `add-task`). The functionality
                        with this ID will be included in the output. The
                        functionality ID must match one of the functionalities
                        in your plain file.
  --regenerate REGENERATE
                        Regenerate a single functionality (e.g. `add-task`)
                        that a full regeneration has already finished. The
                        other functionalities stay as they are. The
                        functionality ID must match one of the functionalities
                        in your plain file.
  --force-render        Regenerate every module of the project again, from the
                        first one. The client does not ask where to start and
                        the code regenerated before is replaced.
  --unittests-script UNITTESTS_SCRIPT
                        Shell script to run unit tests on generated code.
                        Receives the module's code folder path as its first
                        argument (e.g. `plain_modules/module_name/code`).
  --conformance-tests-script CONFORMANCE_TESTS_SCRIPT
                        Path to conformance tests shell script. Every
                        conformance test script should accept two arguments:
                        1) Path to a folder (e.g.
                        `plain_modules/module_name/code`) containing generated
                        source code, 2) Path to a subfolder of the module's
                        tests folder (e.g.
                        `plain_modules/module_name/tests/subfoldername`)
                        containing test files.
  --prepare-environment-script PREPARE_ENVIRONMENT_SCRIPT
                        Path to a shell script that prepares the testing
                        environment. The script should accept the source code
                        folder path as its first argument.
  --test-script-timeout TEST_SCRIPT_TIMEOUT
                        Timeout for test scripts in seconds. If not provided,
                        the default timeout of 120 seconds is used.
  --api [API]           Alternative base URL for the API. Default:
                        `https://api.codeplain.ai`
  --api-key API_KEY     API key used to access the API. If not provided, the
                        `CODEPLAIN_API_KEY` environment variable is used.
  --full-plain          Full preview ***plain specification before code
                        generation. Use when you want to preview context of
                        all ***plain primitives that are going to be included
                        in order to regenerate the given module.
  --dry-run             Dry run preview of the code generation (without
                        actually making any changes).
  --replay-with REPLAY_WITH
  --job-tag JOB_TAG     Tag sent to the server with every request and attached
                        to the regeneration's LangSmith traces (max 300
                        characters).
  --template-dir TEMPLATE_DIR
                        Path to a custom template directory. Templates are
                        searched in the following order: 1) Directory
                        containing the plain file, 2) Custom template
                        directory (if provided through this argument), 3)
                        Built-in standard_template_library directory
  --tests-folder TESTS_FOLDER
                        Folder scanned for test plain files; repeat the option
                        for more than one. Defaults to 'tests' next to the
                        plain file.
  --copy-build          If set, copy the regenerated contents of code in
                        `--base-folder` folder to `--build-dest` folder after
                        successful regeneration.
  --build-dest BUILD_DEST
                        Target folder to copy regenerated contents of code to
                        (used only if --copy-build is set).
  --copy-conformance-tests
                        If set, copy the module's conformance tests (from
                        `<build-folder>/<module>/tests`) to `--conformance-
                        tests-dest` folder after successful regeneration.
                        Requires --conformance-tests-script.
  --conformance-tests-dest CONFORMANCE_TESTS_DEST
                        Target folder to copy conformance tests of code to
                        (used only if --copy-conformance-tests is set).
  --render-machine-graph
                        If set, render the state machine graph.
  --logging-config-path LOGGING_CONFIG_PATH
                        Path to the logging configuration file.
  --headless            Run in headless mode: no TUI. Progress is written to
                        the log file and streamed to stdout as it happens; the
                        specification text itself stays in the log file only.
                        Used automatically when stdin, stdout or stderr is not
                        a terminal.
  --exit-when-done, --no-exit-when-done
                        Close the terminal interface as soon as regeneration
                        stops, instead of keeping it open until you press
                        Enter. The regeneration summary is printed to the
                        terminal as usual. Use --no-exit-when-done to keep the
                        interface open when config.yaml turns this on.
                        Headless regeneration always ends by itself, so the
                        option changes nothing there.
  --status              Display account status including user information, API
                        key label, and regeneration credits. Does not
                        regenerate any code.
  --version             Display the client version and exit.

configuration:
  --config-name CONFIG_NAME
                        Name of the config file to look for. Looked up in the
                        plain file directory and the current working
                        directory. Defaults to config.yaml.

```