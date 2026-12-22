"""
Copyright (c) Modding Forge
"""

import pytest

from core.update.merge.conflict_choice import ConflictChoice
from core.update.merge.script_merge import ScriptMerge
from core.update.merge.script_merger import ScriptMerger
from core.update.merge.script_version import ScriptVersion


class TestScriptMerger:
    """
    Tests `core.update.merge.script_merger.ScriptMerger`.
    """

    @staticmethod
    def create(*lines: str, extra: str = "") -> ScriptVersion:
        """
        Creates a class with a function.

        Args:
            *lines (str): Lines of the function.
            extra (str, optional): Name of a second, empty function. Defaults to "".

        Returns:
            ScriptVersion: The script.
        """

        source: list[str] = ["class Menu", "{", "   var width = 1;"]
        for name, body in (("show", lines), (extra, ())):
            if name:
                source += [f"   function {name}()", "   {"]
                source += [f"      {line}" for line in body]
                source.append("   }")
        text: str = "\n".join([*source, "}"])

        return ScriptVersion.create(text, text)

    @staticmethod
    def merge(
        base: ScriptVersion, update: ScriptVersion, reskin: ScriptVersion
    ) -> ScriptMerge:
        """
        Merges with the policy that the update wins.

        Args:
            base (ScriptVersion): The old version.
            update (ScriptVersion): The new version.
            reskin (ScriptVersion): The reskin.

        Returns:
            ScriptMerge: The result.
        """

        return ScriptMerger.merge(base, update, reskin, ConflictChoice.Update)

    def test_merge_different_lines_of_a_function(self) -> None:
        """
        Tests that neighboring lines and new functions of both sides are merged.
        """

        # given
        create = TestScriptMerger.create

        # when
        result: ScriptMerge = TestScriptMerger.merge(
            create("a = 1;", "b = 1;", "c = 1;"),
            create("a = 2;", "b = 1;", "c = 1;", extra="update"),
            create("a = 1;", "b = 3;", "c = 1;", extra="reskin"),
        )

        # then
        assert result.conflicts == []
        assert "a = 2;\n      b = 3;\n      c = 1;" in result.source
        assert "function update()" in result.source
        assert "function reskin()" in result.source

    @pytest.mark.parametrize(
        "reskin, expected",
        [
            (["a = 1;", "x();", "b = 1;"], "a = 1;\n      x();\n      b = 2;"),
            (["a = 1;", "b = 1;", "x();"], "a = 1;\n      b = 2;\n      x();"),
        ],
    )
    def test_merge_insertion_next_to_changed_line(
        self, reskin: list[str], expected: str
    ) -> None:
        """
        Tests that lines inserted next to a line the other side changed in place are
        merged.

        Args:
            reskin (list[str]): Lines of the function in the reskin.
            expected (str): Merged lines.
        """

        # given
        create = TestScriptMerger.create

        # when
        result: ScriptMerge = TestScriptMerger.merge(
            create("a = 1;", "b = 1;"), create("a = 1;", "b = 2;"), create(*reskin)
        )

        # then
        assert result.conflicts == []
        assert expected in result.source

    @pytest.mark.parametrize(
        "update, reskin",
        [
            (["a = 2;", "b = 1;"], ["a = 3;", "b = 1;"]),
            (["a = 1;", "x();", "b = 1;"], ["a = 1;", "y();", "b = 1;"]),
            (["a = 1;", "b = 2;", "c = 2;"], ["a = 1;", "x();", "b = 1;"]),
            (["var _loc2_ = 1;", "a = 1;", "b = 1;"], ["a = 1;", "b = 3;"]),
        ],
    )
    def test_merge_conflict_takes_whole_function(
        self, update: list[str], reskin: list[str]
    ) -> None:
        """
        Tests that a function is a conflict when both changed the same line, inserted
        at the same place or use different local variables.

        Args:
            update (list[str]): Lines of the function in the new version.
            reskin (list[str]): Lines of the function in the reskin.
        """

        # given
        update_version: ScriptVersion = TestScriptMerger.create(*update)

        # when
        result: ScriptMerge = TestScriptMerger.merge(
            TestScriptMerger.create("a = 1;", "b = 1;"),
            update_version,
            TestScriptMerger.create(*reskin),
        )

        # then
        assert [conflict.name for conflict in result.conflicts] == ["function show"]
        assert not result.is_decided
        assert result.normalized == update_version.normalized

    def test_split_and_join_keep_code(self) -> None:
        """
        Tests that splitting a script into its members loses nothing.
        """

        # given
        source: str = ScriptVersion.join(
            TestScriptMerger.create("a = 1;", extra="other").sources
        )

        # when
        members: dict[str, str] = ScriptVersion.split(source)

        # then
        assert list(members) == ["class", "var width", "function show", "function other"]
        assert ScriptVersion.join(members) == source
