"""
Copyright (c) Modding Forge
"""

from pathlib import Path

from core.update.script_choice_store import ScriptChoiceStore


class TestScriptChoiceStore:
    """
    Tests `core.update.script_choice_store.ScriptChoiceStore`.
    """

    def test_remember(self, tmp_path: Path) -> None:
        """
        Tests that decisions are read again and can be forgotten.
        """

        # given
        path: Path = tmp_path / "data" / ScriptChoiceStore.FILE_NAME
        store = ScriptChoiceStore(path)
        store.add("first", "a = 1;")
        store.add("second", "")

        # when
        ScriptChoiceStore(path).remove("first")

        # then
        assert ScriptChoiceStore(path).choices == {"second": ""}

    def test_broken_file(self, tmp_path: Path) -> None:
        """
        Tests that a broken file only loses the decisions.
        """

        # given
        path: Path = tmp_path / ScriptChoiceStore.FILE_NAME
        path.write_text("broken")

        # when / then
        assert ScriptChoiceStore(path).choices == {}
