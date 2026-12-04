"""
Copyright (c) Modding Forge
"""

import jpype

from core.swf.swf_document import SwfDocument
from core.update.element.change_kind import ChangeKind
from core.update.element.element_kind import ElementKind
from core.update.merge.merge_decision import MergeDecision

from .character_copier import CharacterCopier


class DocumentWriter:
    """
    Writes merged decisions about the file into the reskin: exports, imports and the
    header.
    """

    __update: SwfDocument
    __reskin: SwfDocument
    __copier: CharacterCopier

    def __init__(
        self, update: SwfDocument, reskin: SwfDocument, copier: CharacterCopier
    ) -> None:
        """
        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin being written.
            copier (CharacterCopier): Resolves characters of the new version.
        """

        self.__update = update
        self.__reskin = reskin
        self.__copier = copier

    def write(self, decision: MergeDecision) -> None:
        """
        Writes a decision about the file.

        Args:
            decision (MergeDecision): The decision; it writes.

        Raises:
            KeyError: When a named element is missing.
        """

        name: str = decision.key.name or ""
        if decision.key.kind == ElementKind.Export:
            self.__write_export(name, decision.change)
        elif decision.key.kind == ElementKind.Import:
            self.__write_import(name, decision.change)
        elif decision.key.kind == ElementKind.Header:
            self.__write_header(name)

    def __write_export(self, name: str, change: ChangeKind) -> None:
        """
        Adds, changes or removes an export name in the reskin.

        Args:
            name (str): The export name.
            change (ChangeKind): The update's change of the name.

        Raises:
            KeyError: When the new version lacks the export.
        """

        for tag in self.__get_tags("ExportAssets"):
            names: list[str] = [str(export_name) for export_name in tag.names]
            if name not in names:
                continue

            index: int = names.index(name)
            if change == ChangeKind.Removed:
                # JPype gives Java lists Python's `remove`, which removes by value.
                del tag.tags[index]
                del tag.names[index]
            else:
                tag.tags.set(index, jpype.JInt(self.__resolve_export(name)))
            tag.setModified(True)

            return

        if change != ChangeKind.Removed:
            self.__copier.add_export(name, self.__resolve_export(name))

    def __resolve_export(self, name: str) -> int:
        """
        Args:
            name (str): An export name of the new version.

        Raises:
            KeyError: When the new version lacks the export.

        Returns:
            int: Id of the exported character in the reskin.
        """

        return self.__copier.resolve(self.__update.exports[name])

    def __write_import(self, name: str, change: ChangeKind) -> None:
        """
        Adds an imported character or updates the file it is imported from.

        Args:
            name (str): The import name.
            change (ChangeKind): The update's change of the import.

        Raises:
            KeyError: When the new version lacks the import.
        """

        if change == ChangeKind.Removed:
            return

        if name not in self.__reskin.imports:
            self.__copier.resolve(self.__update.imports[name])
            return

        url: str = self.__update.import_urls[name]
        for tag in self.__get_tags("ImportAssets"):
            if name in [str(import_name) for import_name in tag.names]:
                tag.url = url
                tag.setModified(True)

    def __write_header(self, name: str) -> None:
        """
        Sets a header property to the new version's value.

        Args:
            name (str): Name of the property (see `SwfDocument.header`).
        """

        swf: jpype.JObject = self.__reskin.swf
        update_swf: jpype.JObject = self.__update.swf
        if name == "version":
            swf.version = update_swf.version
        elif name == "frame_rate":
            swf.frameRate = update_swf.frameRate
        elif name == "stage":
            swf.displayRect = update_swf.displayRect
        elif name == "background":
            update_tags: list[jpype.JObject] = [
                tag
                for tag in update_swf.getTags()
                if str(tag.getTagName()) == "SetBackgroundColor"
            ]
            for tag in self.__get_tags("SetBackgroundColor"):
                if update_tags:
                    tag.backgroundColor = update_tags[0].backgroundColor
                    tag.setModified(True)

    def __get_tags(self, name_prefix: str) -> list[jpype.JObject]:
        """
        Args:
            name_prefix (str): Start of the tag names, for example `ImportAssets`.

        Returns:
            list[jpype.JObject]: The root tags of the reskin with matching names.
        """

        return [
            tag
            for tag in self.__reskin.swf.getTags()
            if str(tag.getTagName()).startswith(name_prefix)
        ]
