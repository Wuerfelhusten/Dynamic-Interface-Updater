"""
Copyright (c) Modding Forge
"""

import jpype

from core.swf.java_value_formatter import JavaValueFormatter


class StructureMerger:
    """
    Merges structured values of FFDec's object model (matrices, color transforms,
    rectangles …) part by part.
    """

    @staticmethod
    def merge(reskin_value: object, update_value: object, parts: list[str]) -> object:
        """
        Combines the reskin's value with parts of the update's value.

        Args:
            reskin_value (object): The reskin's value (an FFDec object).
            update_value (object): The update's value of the same type.
            parts (list[str]): Fields taken from the update's value.

        Returns:
            object: A copy of the reskin's value with the parts of the update's value.
        """

        merged: jpype.JObject = jpype.JClass("com.jpexs.helpers.Helper").deepCopy(
            reskin_value
        )
        for part in parts:
            setattr(
                merged,
                part,
                JavaValueFormatter.get_field(jpype.JObject(update_value), part),
            )

        return merged
