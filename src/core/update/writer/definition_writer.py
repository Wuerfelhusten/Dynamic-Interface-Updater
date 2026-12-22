"""
Copyright (c) Modding Forge
"""

from typing import Optional

import jpype

from core.swf.character_mapping import CharacterMapping
from core.swf.java_value_formatter import JavaValueFormatter
from core.swf.reference_replacer import ReferenceReplacer
from core.swf.swf_document import SwfDocument
from core.update.element.change_kind import ChangeKind
from core.update.element.element_kind import ElementKind
from core.update.merge.merge_decision import MergeDecision

from .character_copier import CharacterCopier
from .structure_merger import StructureMerger
from .write_failure import WriteFailure


class DefinitionWriter:
    """
    Writes merged decisions about character definitions into the reskin: replaced
    graphics, text properties, attachments, class scripts and added characters.
    Characters removed by the update are removed last, and only if the reskin no
    longer uses them.
    """

    TEXT_FONT_FIELD: str = "fontId"
    """Field of text fields that references their font."""

    __update: SwfDocument
    __reskin: SwfDocument
    __copier: CharacterCopier
    __update_mapping: CharacterMapping
    __removed: list[MergeDecision]

    def __init__(
        self,
        update: SwfDocument,
        reskin: SwfDocument,
        copier: CharacterCopier,
        update_mapping: CharacterMapping,
    ) -> None:
        """
        Args:
            update (SwfDocument): New version of the file.
            reskin (SwfDocument): The reskin being written.
            copier (CharacterCopier): Resolves characters of the new version.
            update_mapping (CharacterMapping): Old version mapped to the new version.
        """

        self.__update = update
        self.__reskin = reskin
        self.__copier = copier
        self.__update_mapping = update_mapping
        self.__removed = []

    def write(self, decision: MergeDecision) -> None:
        """
        Writes a decision about a definition.

        Args:
            decision (MergeDecision): The decision; it writes.

        Raises:
            KeyError: When a character is missing in the reskin or the new version.
        """

        kind: ElementKind = decision.key.kind
        if kind == ElementKind.Character and decision.change == ChangeKind.Added:
            self.__copier.copy(decision.key.character_id)
        elif kind == ElementKind.Character and decision.change == ChangeKind.Removed:
            self.__removed.append(decision)
        elif kind == ElementKind.Character:
            self.__replace_character(decision.key.character_id)
        elif kind == ElementKind.Text:
            self.__set_text_field(
                decision.key.character_id, decision.field, decision.parts
            )
        elif kind == ElementKind.Attachment:
            self.__write_attachment(decision)
        elif kind == ElementKind.ClassScript:
            self.__write_class_script(decision)

    def remove_unused(self) -> list[WriteFailure]:
        """
        Removes the characters the update removed, unless the reskin still uses them.

        Returns:
            list[WriteFailure]: Characters kept because the reskin uses them.
        """

        used: set[int] = self.__collect_used_characters()
        swf: jpype.JObject = self.__reskin.swf
        failures: list[WriteFailure] = []
        for decision in self.__removed:
            reskin_id: Optional[int] = self.__copier.get_reskin_id(
                decision.key.character_id
            )
            if reskin_id is None:
                continue

            if reskin_id in used:
                failures.append(
                    WriteFailure(
                        decision=decision, reason="Still used by the reskin.", kept=True
                    )
                )
                continue

            if not self.__reskin.has_definition(reskin_id):
                continue

            swf.removeTag(self.__copier.get_reskin_tag(reskin_id))
            for attachment in self.__reskin.get_attachments(reskin_id).values():
                swf.removeTag(attachment)
            class_script: Optional[jpype.JObject] = self.__reskin.class_scripts.get(
                reskin_id
            )
            if class_script is not None:
                swf.removeTag(class_script)

        return failures

    def __replace_character(self, base_id: int) -> None:
        """
        Replaces the definition of a character in the reskin with the new version's.

        Args:
            base_id (int): Id of the character in the old version.

        Raises:
            KeyError: When the character is missing in the reskin or the new version.
        """

        update_id: Optional[int] = self.__update_mapping.get_target(base_id)
        if update_id is None:
            raise KeyError(f"Character {base_id} is missing in the update.")

        reskin_id: Optional[int] = self.__copier.get_reskin_id(base_id)
        if reskin_id is None:
            # The reskin removed or rebuilt the character; the update brings it back.
            self.__copier.copy(update_id)
            return

        old_tag: jpype.JObject = self.__copier.get_reskin_tag(reskin_id)
        references: list[int] = self.__update.get_references(update_id)
        targets: list[int] = [
            self.__copier.resolve(reference, old_tag) for reference in references
        ]

        tag: jpype.JObject = self.__update.get_tag(update_id).cloneTag()
        tag.setSwf(self.__reskin.swf, True)
        ReferenceReplacer.replace(tag, references, targets)
        tag.setCharacterId(reskin_id)
        tag.setModified(True)
        self.__reskin.swf.replaceTag(old_tag, tag)
        self.__copier.set_reskin_tag(reskin_id, tag)

    def __set_text_field(self, base_id: int, field: str, parts: list[str]) -> None:
        """
        Sets a property of a text field to the new version's value.

        Args:
            base_id (int): Id of the text field in the old version.
            field (str): Name of the property.
            parts (list[str]):
                Parts of a structured value (like the bounds) to take from the new
                version; empty to take the whole value.

        Raises:
            KeyError: When the text field is missing in the reskin or the new version.
        """

        reskin_id, update_id = self.__get_ids(base_id)
        tag: jpype.JObject = self.__copier.get_reskin_tag(reskin_id)
        value: object = JavaValueFormatter.get_field(
            self.__update.get_tag(update_id), field
        )
        if field == DefinitionWriter.TEXT_FONT_FIELD:
            value = self.__copier.resolve(int(str(value)), tag)
        elif parts:
            value = StructureMerger.merge(
                JavaValueFormatter.get_field(tag, field), value, parts
            )

        setattr(tag, field, value)
        tag.setModified(True)

    def __write_attachment(self, decision: MergeDecision) -> None:
        """
        Replaces, adds or removes an attachment of a character in the reskin.

        Args:
            decision (MergeDecision): The decision.

        Raises:
            KeyError: When the character is missing in the reskin or the new version.
        """

        reskin_id, update_id = self.__get_ids(decision.key.character_id)
        name: str = decision.key.name or ""
        swf: jpype.JObject = self.__reskin.swf
        existing: Optional[jpype.JObject] = self.__reskin.get_attachments(reskin_id).get(
            name
        )

        if decision.change == ChangeKind.Removed:
            if existing is not None:
                swf.removeTag(existing)
            return

        tag: jpype.JObject = self.__update.get_attachments(update_id)[name].cloneTag()
        tag.setSwf(swf, True)
        tag.setCharacterId(reskin_id)
        tag.setModified(True)
        if existing is not None:
            swf.replaceTag(existing, tag)
        else:
            definition: jpype.JObject = self.__copier.get_reskin_tag(reskin_id)
            swf.addTag(int(swf.indexOfTag(definition)) + 1, tag)

    def __write_class_script(self, decision: MergeDecision) -> None:
        """
        Replaces, adds or removes the class script of a sprite in the reskin.

        Args:
            decision (MergeDecision): The decision.

        Raises:
            KeyError: When the sprite is missing in the reskin or the new version.
        """

        reskin_id, update_id = self.__get_ids(decision.key.character_id)
        existing: Optional[jpype.JObject] = self.__reskin.class_scripts.get(reskin_id)

        if decision.change == ChangeKind.Removed:
            if existing is not None:
                self.__reskin.swf.removeTag(existing)
            return

        if decision.script is not None and existing is not None:
            existing.setActionBytes(decision.script)
            existing.setModified(True)
            return

        update_script: jpype.JObject = self.__update.class_scripts[update_id]
        if existing is not None:
            existing.setActionBytes(SwfDocument.get_action_bytes(update_script))
            existing.setModified(True)
            return

        script: jpype.JObject = update_script.cloneTag()
        script.setSwf(self.__reskin.swf, True)
        script.spriteId = reskin_id
        script.setModified(True)
        self.__copier.add_class_script(script)

    def __get_ids(self, base_id: int) -> tuple[int, int]:
        """
        Args:
            base_id (int): Id of a character of the old version.

        Raises:
            KeyError: When the character is missing in the reskin or the new version.

        Returns:
            tuple[int, int]: Ids of the character in the reskin and the new version.
        """

        reskin_id: Optional[int] = self.__copier.get_reskin_id(base_id)
        update_id: Optional[int] = self.__update_mapping.get_target(base_id)
        if reskin_id is None or update_id is None:
            raise KeyError(
                f"Character {base_id} is missing in the reskin or the update."
            )

        return reskin_id, update_id

    def __collect_used_characters(self) -> set[int]:
        """
        Returns:
            set[int]: Ids of all characters the reskin uses: placed, referenced by
                other characters or exported.
        """

        swf: jpype.JObject = self.__reskin.swf
        swf.updateCharacters()
        character_id_tag: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.CharacterIdTag"
        )
        defining_tag: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.CharacterTag"
        )
        placement_tag: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.PlaceObjectTypeTag"
        )
        used: jpype.JObject = jpype.JClass("java.util.HashSet")()
        for tag in swf.getTags():
            # Class scripts and attachments only refer to their own character.
            if character_id_tag.class_.isInstance(tag) and not (
                defining_tag.class_.isInstance(tag)
                or placement_tag.class_.isInstance(tag)
            ):
                continue

            tag.getNeededCharacters(used, jpype.JClass("java.util.HashSet")(), swf)
            if str(tag.getTagName()) == "ExportAssets":
                for character_id in tag.tags:
                    used.add(character_id)

        return {int(character_id) for character_id in used}
