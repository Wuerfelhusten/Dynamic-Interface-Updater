"""
Copyright (c) Modding Forge
"""

from typing import Optional

import jpype

from core.swf.java_value_formatter import JavaValueFormatter
from core.swf.swf_document import SwfDocument
from core.swf.tag_fingerprint import TagFingerprint

from .change_kind import ChangeKind
from .diff_context import DiffContext
from .element_change import ElementChange
from .element_key import ElementKey
from .element_kind import ElementKind
from .field_change import FieldChange


class CharacterDiffer:
    """
    Compares the definitions of characters: added and removed characters, changed
    graphics as a whole, text fields property by property, attachments and class
    scripts. Timelines are compared by the `TimelineDiffer`.
    """

    TEXT_TYPE: str = "DefineEditText"
    """Type of text fields, which are compared property by property."""

    TEXT_FONT_FIELD: str = "fontId"
    """Field of text fields that references their font."""

    TEXT_SKIPPED_FIELDS: frozenset[str] = frozenset({"characterID"})
    """Fields of text fields that are not compared (the own id)."""

    __context: DiffContext

    def __init__(self, context: DiffContext) -> None:
        """
        Args:
            context (DiffContext): Files of the comparison.
        """

        self.__context = context

    def diff(self) -> list[ElementChange]:
        """
        Compares the definitions of the characters of both files.

        Returns:
            list[ElementChange]: The changes.
        """

        source: SwfDocument = self.__context.source
        target: SwfDocument = self.__context.target
        changes: list[ElementChange] = []

        for source_id in self.__context.mapping.unmatched_source:
            changes.append(
                ElementChange(
                    key=ElementKey(kind=ElementKind.Character, character_id=source_id),
                    kind=ChangeKind.Removed,
                    label=self.__context.source_labeler.get_label(source_id),
                    fields={
                        "type": FieldChange(
                            before=source.get_type(source_id), after=None
                        )
                    },
                )
            )

        for target_id in self.__context.mapping.unmatched_target:
            changes.append(
                ElementChange(
                    key=ElementKey(kind=ElementKind.Character, character_id=target_id),
                    kind=ChangeKind.Added,
                    label=self.__context.target_labeler.get_label(target_id),
                    fields={
                        "type": FieldChange(
                            before=None, after=target.get_type(target_id)
                        )
                    },
                )
            )

        for source_id, target_id in sorted(self.__context.mapping.pairs.items()):
            if not source.has_definition(source_id) or not target.has_definition(
                target_id
            ):
                continue

            changes.extend(self.__diff_definition(source_id, target_id))
            changes.extend(self.__diff_attachments(source_id, target_id))
            changes.extend(self.__diff_class_script(source_id, target_id))

        return changes

    def __diff_definition(self, source_id: int, target_id: int) -> list[ElementChange]:
        """
        Compares the definitions of two matched characters; sprites are skipped, their
        content is compared as timeline.

        Args:
            source_id (int): Id of the source character.
            target_id (int): Id of the target character.

        Returns:
            list[ElementChange]: The change, if any.
        """

        source: SwfDocument = self.__context.source
        character_type: str = source.get_type(source_id)
        if character_type == SwfDocument.SPRITE_TYPE:
            return []

        fields: dict[str, FieldChange]
        kind: ElementKind
        if character_type == CharacterDiffer.TEXT_TYPE:
            kind = ElementKind.Text
            fields = self.__diff_text(source_id, target_id)
        else:
            kind = ElementKind.Character
            fields = self.__diff_content(source_id, target_id)

        if not fields:
            return []

        return [
            ElementChange(
                key=ElementKey(kind=kind, character_id=source_id),
                kind=ChangeKind.Changed,
                label=self.__context.source_labeler.get_label(source_id),
                fields=fields,
            )
        ]

    def __diff_content(self, source_id: int, target_id: int) -> dict[str, FieldChange]:
        """
        Compares two characters as a whole by their fingerprints.

        Args:
            source_id (int): Id of the source character.
            target_id (int): Id of the target character.

        Returns:
            dict[str, FieldChange]: The changed content, empty if both are equal.
        """

        target_fingerprint: Optional[str] = TagFingerprint.compute(
            self.__context.target, target_id
        )
        mapped_fingerprint: Optional[str] = TagFingerprint.compute(
            self.__context.source, source_id, self.__context.mapping.pairs
        )
        if mapped_fingerprint == target_fingerprint:
            return {}

        return {
            "content": FieldChange(
                before=TagFingerprint.compute(self.__context.source, source_id),
                after=target_fingerprint,
            )
        }

    def __diff_text(self, source_id: int, target_id: int) -> dict[str, FieldChange]:
        """
        Compares the properties of two text fields; the font is compared as reference.

        Args:
            source_id (int): Id of the source text field.
            target_id (int): Id of the target text field.

        Returns:
            dict[str, FieldChange]: The changed properties.
        """

        source_values: dict[str, str] = self.__get_text_values(
            self.__context.source.get_tag(source_id), is_source=True
        )
        target_values: dict[str, str] = self.__get_text_values(
            self.__context.target.get_tag(target_id), is_source=False
        )

        return {
            name: FieldChange(
                before=source_values.get(name), after=target_values.get(name)
            )
            for name in sorted(set(source_values) | set(target_values))
            if source_values.get(name) != target_values.get(name)
        }

    def __get_text_values(self, tag: jpype.JObject, is_source: bool) -> dict[str, str]:
        """
        Reads the properties of a text field.

        Args:
            tag (jpype.JObject): The text field (`DefineEditTextTag`).
            is_source (bool): Whether the text field belongs to the source file.

        Returns:
            dict[str, str]: Names of the properties mapped to their formatted values.
        """

        values: dict[str, str] = {}
        for name in JavaValueFormatter.get_public_fields(tag, declared_only=True):
            if name in CharacterDiffer.TEXT_SKIPPED_FIELDS:
                continue

            value: object = JavaValueFormatter.get_field(tag, name)
            if name == CharacterDiffer.TEXT_FONT_FIELD:
                font_id: int = int(str(value))
                values[name] = (
                    str(font_id)
                    if is_source
                    else self.__context.get_target_reference(font_id)
                )
            else:
                values[name] = JavaValueFormatter.format(value)

        return values

    def __diff_attachments(self, source_id: int, target_id: int) -> list[ElementChange]:
        """
        Compares the tags that add properties to two matched characters.

        Args:
            source_id (int): Id of the source character.
            target_id (int): Id of the target character.

        Returns:
            list[ElementChange]: The changes.
        """

        source_tags: dict[str, jpype.JObject] = self.__context.source.get_attachments(
            source_id
        )
        target_tags: dict[str, jpype.JObject] = self.__context.target.get_attachments(
            target_id
        )

        changes: list[ElementChange] = []
        for name in sorted(set(source_tags) | set(target_tags)):
            before: Optional[str] = CharacterDiffer.__hash_attachment(
                source_tags.get(name)
            )
            after: Optional[str] = CharacterDiffer.__hash_attachment(
                target_tags.get(name)
            )
            if before == after:
                continue

            changes.append(
                ElementChange(
                    key=ElementKey(
                        kind=ElementKind.Attachment, character_id=source_id, name=name
                    ),
                    kind=ChangeKind.between(before, after),
                    label=f"{self.__context.source_labeler.get_label(source_id)} {name}",
                    fields={"content": FieldChange(before=before, after=after)},
                )
            )

        return changes

    def __diff_class_script(self, source_id: int, target_id: int) -> list[ElementChange]:
        """
        Compares the class scripts of two matched sprites.

        Args:
            source_id (int): Id of the source sprite.
            target_id (int): Id of the target sprite.

        Returns:
            list[ElementChange]: The change, if any.
        """

        source_script: Optional[jpype.JObject] = self.__context.source.class_scripts.get(
            source_id
        )
        target_script: Optional[jpype.JObject] = self.__context.target.class_scripts.get(
            target_id
        )
        before: Optional[str] = (
            None
            if source_script is None
            else DiffContext.hash_bytes(SwfDocument.get_action_bytes(source_script))
        )
        after: Optional[str] = (
            None
            if target_script is None
            else DiffContext.hash_bytes(SwfDocument.get_action_bytes(target_script))
        )
        if before == after:
            return []

        return [
            ElementChange(
                key=ElementKey(kind=ElementKind.ClassScript, character_id=source_id),
                kind=ChangeKind.between(before, after),
                label=self.__context.source_labeler.get_label(source_id),
                fields={"bytecode": FieldChange(before=before, after=after)},
            )
        ]

    @staticmethod
    def __hash_attachment(tag: Optional[jpype.JObject]) -> Optional[str]:
        """
        Args:
            tag (Optional[jpype.JObject]): An attachment tag, if any.

        Returns:
            Optional[str]: Hash of its content without the character id, if any.
        """

        if tag is None:
            return None

        # Attachment tags start with the id of their character.
        return DiffContext.hash_bytes(bytes(tag.getOriginalData())[2:])
