"""
Copyright (c) Modding Forge
"""

import jpype

from .swf_document import SwfDocument


class ScriptCompiler:
    """
    Compiles ActionScript 2 source code with FFDec, without changing the file.
    """

    MAX_PASSES: int = 5
    """Most passes of compiling and decompiling a script until its code is stable."""

    @staticmethod
    def compile(swf: jpype.JObject, script_tag: jpype.JObject, source: str) -> bytes:
        """
        Compiles source code for a script tag.

        Args:
            swf (jpype.JObject): The SWF of the script tag.
            script_tag (jpype.JObject): Tag the code is meant for; not changed.
            source (str): The source code.

        Raises:
            ValueError: When FFDec can not compile the code.

        Returns:
            bytes: The bytecode.
        """

        tag: jpype.JObject = ScriptCompiler.__clone(swf, script_tag)
        parser: jpype.JObject = jpype.JClass(
            "com.jpexs.decompiler.flash.action.parser.script.ActionScript2Parser"
        )(swf, tag)
        try:
            tag.setActions(parser.actionsFromString(source, swf.getCharset()))
        except jpype.JException as error:
            raise ValueError(
                f"The script can not be compiled: {error.getMessage()}"
            ) from error

        return SwfDocument.get_action_bytes(tag)

    @staticmethod
    def decompile(swf: jpype.JObject, script_tag: jpype.JObject, bytecode: bytes) -> str:
        """
        Decompiles bytecode as if it was the content of a script tag.

        Args:
            swf (jpype.JObject): The SWF of the script tag.
            script_tag (jpype.JObject): Tag the bytecode is meant for; not changed.
            bytecode (bytes): The bytecode.

        Returns:
            str: The source code.
        """

        # FFDec caches the source code of a tag, so every bytecode gets its own tag.
        tag: jpype.JObject = ScriptCompiler.__clone(swf, script_tag)
        tag.setActionBytes(bytecode)

        return SwfDocument.decompile(tag)

    @staticmethod
    def normalize(swf: jpype.JObject, script_tag: jpype.JObject, source: str) -> str:
        """
        Compiles and decompiles source code until it does not change anymore. Scripts
        that were saved in FFDec and scripts of other compilers then only differ where
        their behavior differs, not in notations like `i = i + 1` and `i += 1`.

        Args:
            swf (jpype.JObject): The SWF of the script tag.
            script_tag (jpype.JObject): Tag the code is meant for; not changed.
            source (str): The source code.

        Raises:
            ValueError:
                When FFDec can not compile the code or the code does not get stable.

        Returns:
            str: The normalized source code.
        """

        for _ in range(ScriptCompiler.MAX_PASSES):
            normalized: str = ScriptCompiler.decompile(
                swf, script_tag, ScriptCompiler.compile(swf, script_tag, source)
            )
            if normalized == source:
                return normalized

            source = normalized

        raise ValueError("The script changes with every compilation.")

    @staticmethod
    def __clone(swf: jpype.JObject, script_tag: jpype.JObject) -> jpype.JObject:
        """
        Args:
            swf (jpype.JObject): The SWF of the script tag.
            script_tag (jpype.JObject): The script tag.

        Returns:
            jpype.JObject: Copy of the tag that is not part of the file.
        """

        tag: jpype.JObject = script_tag.cloneTag()
        tag.setSwf(swf, True)

        return tag
