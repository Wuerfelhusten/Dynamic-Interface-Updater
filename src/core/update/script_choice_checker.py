"""
Copyright (c) Modding Forge
"""

import jpype

from core.java.java_runtime import JavaRuntime
from core.swf.script_compiler import ScriptCompiler

from .merge.script_conflict import ScriptConflict
from .merge.script_version import ScriptVersion


class ScriptChoiceChecker:
    """
    Checks code the user wrote to decide a conflict in a script, before it is used.
    """

    CLASS_NAME: str = "Check"
    """Name of the class the checked functions are compiled in."""

    @staticmethod
    def check(conflict: ScriptConflict, code: str) -> None:
        """
        Compiles code for a conflict. Empty code removes the function or variable.

        Args:
            conflict (ScriptConflict): The conflict.
            code (str): The code.

        Raises:
            ValueError:
                When the code can not be compiled or is not the function or variable of
                the conflict.
        """

        if not code.strip() or code in (conflict.update, conflict.reskin):
            return

        # The code starts in the first line, so that the lines in errors are right.
        source: str = code
        if conflict.name == ScriptVersion.HEADER:
            source = f"{code}\n}}"
        elif conflict.name != ScriptVersion.WHOLE_SCRIPT:
            source = f"class {ScriptChoiceChecker.CLASS_NAME} {{ {code}\n}}"

        JavaRuntime.get().start()
        swf, tag = ScriptChoiceChecker.__create_script()
        members: dict[str, str] = ScriptVersion.split(
            ScriptCompiler.normalize(swf, tag, source)
        )
        # The compiler adds an empty constructor to the class.
        members.pop(f"function {ScriptChoiceChecker.CLASS_NAME}", None)
        if conflict.name not in members or (
            conflict.name not in (ScriptVersion.HEADER, ScriptVersion.WHOLE_SCRIPT)
            and set(members) != {ScriptVersion.HEADER, conflict.name}
        ):
            raise ValueError(f"The code must be only '{conflict.name}'.")

    @staticmethod
    def __create_script() -> tuple[jpype.JObject, jpype.JObject]:
        """
        Returns:
            tuple[jpype.JObject, jpype.JObject]:
                An empty SWF with a sprite and the tag of the sprite's class script.
        """

        swf: jpype.JObject = jpype.JClass("com.jpexs.decompiler.flash.SWF")()
        sprite: jpype.JObject = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.DefineSpriteTag"
        )(swf)
        sprite.spriteId = 1
        swf.addTag(sprite)
        swf.updateCharacters()
        tag: jpype.JObject = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.DoInitActionTag"
        )(swf)
        tag.spriteId = 1

        return swf, tag
