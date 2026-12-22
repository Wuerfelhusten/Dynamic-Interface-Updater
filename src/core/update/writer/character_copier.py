"""
Copyright (c) Modding Forge
"""

import logging
from typing import Optional

import jpype

from core.swf.character_mapping import CharacterMapping
from core.swf.reference_replacer import ReferenceReplacer
from core.swf.swf_document import SwfDocument


class CharacterCopier:
    """
    Resolves characters of the new version in the reskin: characters that exist in the
    old version map to their counterparts in the reskin, characters that only exist in
    the new version are copied into the reskin with new ids, after their dependencies.
    """

    CONTROL_TAGS: frozenset[str] = frozenset(
        {
            "ShowFrame",
            "PlaceObject",
            "PlaceObject2",
            "PlaceObject3",
            "PlaceObject4",
            "RemoveObject",
            "RemoveObject2",
            "DoAction",
            "DoInitAction",
        }
    )
    """Root tags that use characters; definitions are inserted before them."""

    ID_GAP: int = 100
    """
    Distance of the ids of copies to the largest id of the file, which leaves ids for
    characters that later versions add.
    """

    log: logging.Logger = logging.getLogger("CharacterCopier")

    __update: SwfDocument
    __reskin: SwfDocument
    __base_by_update: dict[int, int]
    __reskin_by_base: dict[int, int]
    __copied: dict[int, int]
    __reskin_tags: dict[int, jpype.JObject]
    __next_id: int
    __free_ids: set[int]
    __missing_ids: set[int]
    __pending_exports: dict[str, int]
    __pending_class_scripts: list[jpype.JObject]

    def __init__(
        self,
        update: SwfDocument,
        reskin: SwfDocument,
        update_mapping: CharacterMapping,
        reskin_mapping: CharacterMapping,
        existing: dict[int, int],
    ) -> None:
        """
        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin being written.
            update_mapping (CharacterMapping): Old version mapped to the new version.
            reskin_mapping (CharacterMapping): Old version mapped to the reskin.
            existing (dict[int, int]):
                Characters only in the new version that the reskin already has, mapped
                to the reskin's ids; they are not copied again.
        """

        self.__update = update
        self.__reskin = reskin
        self.__base_by_update = {
            update_id: base_id for base_id, update_id in update_mapping.pairs.items()
        }
        self.__reskin_by_base = dict(reskin_mapping.pairs)
        self.__copied = dict(existing)
        self.__reskin_tags = {
            character_id: reskin.get_tag(character_id)
            for character_id in reskin.character_ids
            if reskin.has_definition(character_id)
        }
        self.__next_id = (
            max(set(reskin.character_ids) | reskin.missing_ids, default=0)
            + CharacterCopier.ID_GAP
        )
        # Characters out of the way already keep their ids over all updates.
        self.__free_ids = {
            character_id
            for character_id in update.character_ids
            if character_id >= self.__next_id
        }
        self.__missing_ids = set()
        self.__pending_exports = {}
        self.__pending_class_scripts = []

    @property
    def missing_ids(self) -> set[int]:
        """Ids given to characters that are used but exist in neither file."""

        return set(self.__missing_ids)

    @property
    def copied(self) -> dict[int, int]:
        """
        Ids of characters only in the new version mapped to the ids of their copies (or
        existing equals) in the reskin.
        """

        return dict(self.__copied)

    def get_reskin_id(self, base_id: int) -> Optional[int]:
        """
        Args:
            base_id (int): Id of a character of the old version.

        Returns:
            Optional[int]: Id of its counterpart in the reskin, if any.
        """

        if base_id == SwfDocument.ROOT_ID:
            return SwfDocument.ROOT_ID

        return self.__reskin_by_base.get(base_id)

    def get_reskin_tag(self, reskin_id: int) -> jpype.JObject:
        """
        Args:
            reskin_id (int): Id of a character defined in the reskin, also a copied one.

        Raises:
            KeyError: When the reskin does not define the character.

        Returns:
            jpype.JObject: Its defining tag.
        """

        return self.__reskin_tags[reskin_id]

    def set_reskin_tag(self, reskin_id: int, tag: jpype.JObject) -> None:
        """
        Records that a character of the reskin is defined by another tag now.

        Args:
            reskin_id (int): Id of the character.
            tag (jpype.JObject): Its new defining tag.
        """

        self.__reskin_tags[reskin_id] = tag

    def resolve(self, update_id: int, before: Optional[jpype.JObject] = None) -> int:
        """
        Gets the id of a character of the new version in the reskin, copying it if it
        only exists in the new version.

        Args:
            update_id (int): Id of the character in the new version.
            before (Optional[jpype.JObject], optional):
                Root tag that will use the character; a copy is inserted before it.
                Defaults to None.

        Returns:
            int: Id of the character in the reskin.
        """

        # Display states without a character (FFDec writes -1) stay without one.
        if update_id <= SwfDocument.ROOT_ID:
            return update_id

        base_id: Optional[int] = self.__base_by_update.get(update_id)
        if base_id is not None:
            reskin_id: Optional[int] = self.__reskin_by_base.get(base_id)
            if reskin_id is not None:
                return reskin_id

        return self.copy(update_id, before)

    def copy(self, update_id: int, before: Optional[jpype.JObject] = None) -> int:
        """
        Copies a character of the new version into the reskin (once), with its
        dependencies, attachments and class script.

        Args:
            update_id (int): Id of the character in the new version.
            before (Optional[jpype.JObject], optional):
                Root tag that will use the character; the copy is inserted before it.
                Defaults to None.

        Returns:
            int: Id of the copy in the reskin.
        """

        if update_id in self.__copied:
            return self.__copied[update_id]

        if not self.__update.has_definition(update_id):
            return self.__copy_import(update_id)

        reskin_id: int = self.__allocate_id(update_id)
        self.__copied[update_id] = reskin_id

        references: list[int] = self.__update.get_references(update_id)
        targets: list[int] = [
            self.resolve(reference, before) for reference in references
        ]

        tag: jpype.JObject = self.__clone(self.__update.get_tag(update_id))
        ReferenceReplacer.replace(tag, references, targets)
        tag.setCharacterId(reskin_id)
        tag.setModified(True)
        self.__insert_definition(tag, targets, before)
        self.__reskin_tags[reskin_id] = tag

        swf: jpype.JObject = self.__reskin.swf
        for attachment in self.__update.get_attachments(update_id).values():
            copied_attachment: jpype.JObject = self.__clone(attachment)
            copied_attachment.setCharacterId(reskin_id)
            copied_attachment.setModified(True)
            swf.addTag(int(swf.indexOfTag(tag)) + 1, copied_attachment)

        class_script: Optional[jpype.JObject] = self.__update.class_scripts.get(
            update_id
        )
        if class_script is not None:
            copied_script: jpype.JObject = self.__clone(class_script)
            copied_script.spriteId = reskin_id
            copied_script.setModified(True)
            self.__pending_class_scripts.append(copied_script)

        self.log.debug(f"Copied character {update_id} of the update as {reskin_id}.")

        return reskin_id

    def __allocate_id(self, update_id: int) -> int:
        """
        Args:
            update_id (int): Id of the character in its own file.

        Returns:
            int: An unused character id: its own one if that is out of the way.
        """

        if update_id in self.__free_ids:
            return update_id

        while self.__next_id in self.__free_ids:
            self.__next_id += 1

        reskin_id: int = self.__next_id
        self.__next_id += 1

        return reskin_id

    def add_export(self, name: str, reskin_id: int) -> None:
        """
        Exports a character of the reskin under a new name, when the copies are
        finished.

        Args:
            name (str): The export name.
            reskin_id (int): Id of the character.
        """

        self.__pending_exports[name] = reskin_id

    def add_class_script(self, script: jpype.JObject) -> None:
        """
        Adds a class script to the reskin when the copies are finished.

        Args:
            script (jpype.JObject): The class script (`DoInitAction`) for the reskin.
        """

        self.__pending_class_scripts.append(script)

    def finish(self) -> None:
        """
        Inserts the new exports and class scripts: after the existing class scripts,
        so that new classes may extend existing ones, and before the root timeline
        places any instance.
        """

        swf: jpype.JObject = self.__reskin.swf
        tags: list[jpype.JObject] = list(swf.getTags())
        class_script_indexes: list[int] = [
            index
            for index, tag in enumerate(tags)
            if str(tag.getTagName()) == "DoInitAction"
        ]
        index: int = (
            class_script_indexes[-1] + 1
            if class_script_indexes
            else self.__get_first_control_index()
        )

        new_tags: list[jpype.JObject] = []
        if self.__pending_exports:
            export_tag: jpype.JObject = jpype.JClass(
                "com.jpexs.decompiler.flash.tags.ExportAssetsTag"
            )(swf)
            for name, reskin_id in self.__pending_exports.items():
                export_tag.tags.add(jpype.JInt(reskin_id))
                export_tag.names.add(name)
            new_tags.append(export_tag)
        new_tags.extend(self.__pending_class_scripts)

        for offset, tag in enumerate(new_tags):
            swf.addTag(index + offset, tag)

        self.__pending_exports = {}
        self.__pending_class_scripts = []
        swf.updateCharacters()
        swf.assignExportNamesToSymbols()

    def __copy_import(self, update_id: int) -> int:
        """
        Imports a character the new version imports, under the same name. Characters that
        are used but do not exist get an unused id.

        Args:
            update_id (int): Id of the imported character in the new version.

        Raises:
            KeyError: When the new version neither defines nor imports the character.

        Returns:
            int: Id of the imported character in the reskin.
        """

        name: Optional[str] = next(
            (
                import_name
                for import_name, character_id in self.__update.imports.items()
                if character_id == update_id
            ),
            None,
        )
        if name is None:
            if update_id not in self.__update.missing_ids:
                raise KeyError(f"Character {update_id} does not exist in the update.")

            # Flash shows nothing there; it must not become another character.
            missing_id: int = self.__allocate_id(update_id)
            self.__missing_ids.add(missing_id)
            self.__copied[update_id] = missing_id
            return missing_id

        existing_id: Optional[int] = self.__reskin.imports.get(name)
        if existing_id is not None:
            self.__copied[update_id] = existing_id
            return existing_id

        source_tag: jpype.JObject = next(
            tag
            for tag in self.__update.swf.getTags()
            if str(tag.getTagName()).startswith("ImportAssets")
            and name in [str(import_name) for import_name in tag.names]
        )
        import_tag: jpype.JObject = self.__clone(source_tag)
        reskin_id: int = self.__allocate_id(update_id)
        import_tag.tags.clear()
        import_tag.names.clear()
        import_tag.tags.add(jpype.JInt(reskin_id))
        import_tag.names.add(name)
        import_tag.setModified(True)

        swf: jpype.JObject = self.__reskin.swf
        swf.addTag(self.__get_first_definition_index(), import_tag)
        self.__copied[update_id] = reskin_id

        return reskin_id

    def __insert_definition(
        self,
        tag: jpype.JObject,
        dependencies: list[int],
        before: Optional[jpype.JObject],
    ) -> None:
        """
        Inserts a copied definition after the definitions it depends on, before the
        root timeline uses any character, or right before a given tag.

        Args:
            tag (jpype.JObject): The definition.
            dependencies (list[int]): Ids of the characters it uses in the reskin.
            before (Optional[jpype.JObject]): Root tag that uses the definition, if any.
        """

        swf: jpype.JObject = self.__reskin.swf
        index: int = self.__get_first_control_index()
        dependency_indexes: list[int] = [
            int(swf.indexOfTag(self.__reskin_tags[dependency]))
            for dependency in dependencies
            if dependency in self.__reskin_tags
        ]
        if dependency_indexes:
            index = max(dependency_indexes) + 1

        if before is not None:
            before_index: int = int(swf.indexOfTag(before))
            if before_index >= 0:
                index = min(index, before_index)

        swf.addTag(index, tag)

    def __clone(self, tag: jpype.JObject) -> jpype.JObject:
        """
        Args:
            tag (jpype.JObject): A tag of the new version.

        Returns:
            jpype.JObject: A copy of the tag that belongs to the reskin.
        """

        copied: jpype.JObject = tag.cloneTag()
        copied.setSwf(self.__reskin.swf, True)

        return copied

    def __get_first_control_index(self) -> int:
        """
        Returns:
            int: Index of the first root tag that uses characters.
        """

        tags: list[jpype.JObject] = list(self.__reskin.swf.getTags())
        for index, tag in enumerate(tags):
            if str(tag.getTagName()) in CharacterCopier.CONTROL_TAGS:
                return index

        return len(tags)

    def __get_first_definition_index(self) -> int:
        """
        Returns:
            int: Index of the first character definition of the reskin.
        """

        character_tag_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.CharacterTag"
        )
        tags: list[jpype.JObject] = list(self.__reskin.swf.getTags())
        for index, tag in enumerate(tags):
            if character_tag_class.class_.isInstance(tag):
                return index

        return self.__get_first_control_index()
