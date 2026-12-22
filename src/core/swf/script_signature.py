"""
Copyright (c) Modding Forge
"""

import hashlib
import re

from .swf_document import SwfDocument


class ScriptSignature:
    """
    Identifies a version of a file by its class scripts. Reskinners change graphics and
    rarely scripts, so scripts tell versions apart that a reskin no longer resembles.
    """

    STRING_PATTERN: re.Pattern[bytes] = re.compile(rb"[A-Za-z_$][\w$]*(?=\x00)")
    """Pattern of names in bytecode, which end with a zero byte."""

    @staticmethod
    def collect_strings(document: SwfDocument) -> set[str]:
        """
        Collects the names the scripts of a file use, for example of instances.

        Args:
            document (SwfDocument): The file.

        Returns:
            set[str]: The names, and all other words in the scripts.
        """

        names: set[str] = set()
        for tag in document.scripts:
            names.update(
                name.decode("ascii")
                for name in ScriptSignature.STRING_PATTERN.findall(
                    SwfDocument.get_action_bytes(tag)
                )
            )

        return names

    @staticmethod
    def compute(document: SwfDocument) -> dict[str, str]:
        """
        Computes the hashes of the class scripts of a file. Scripts of sprites without
        an export name are left out, as nothing but their id identifies them.

        Args:
            document (SwfDocument): The file.

        Returns:
            dict[str, str]: Export names of the scripts' sprites mapped to the hashes.
        """

        scripts = document.class_scripts

        return {
            name: hashlib.sha1(
                SwfDocument.get_action_bytes(scripts[character_id])
            ).hexdigest()
            for name, character_id in document.exports.items()
            if character_id in scripts
        }
