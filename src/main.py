"""
Copyright (c) Cutleast
"""

import logging
import sys
from argparse import ArgumentParser, Namespace

from cli.command_line import CommandLine


def __init_argparser() -> ArgumentParser:
    """
    Initializes the commandline argument parser.

    Returns:
        ArgumentParser: The parser.
    """

    parser = ArgumentParser(
        prog="DIU",
        description="Dynamic Interface Updater: updates reskins of SWF interface mods "
        "to new versions of the mods. Without a command, the user interface starts.",
    )
    parser.add_argument(
        "-d", "--debug", help="Enables debug logging.", action="store_true"
    )
    CommandLine.add_commands(parser)

    return parser


def main() -> int:
    """
    Runs a command without the user interface, or the user interface.

    Returns:
        int: The exit code.
    """

    arguments: Namespace = __init_argparser().parse_args()

    if arguments.command is not None:
        logging.basicConfig(
            level=logging.DEBUG if arguments.debug else logging.INFO,
            format="[%(levelname)s] %(name)s: %(message)s",
        )
        # Imported late: commands only need the version, not the application.
        from app import App

        return CommandLine(App.APP_VERSION).run(arguments)

    from app import App

    return App(arguments).exec()


if __name__ == "__main__":
    sys.exit(main())
