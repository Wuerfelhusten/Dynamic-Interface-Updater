"""
Copyright (c) Modding Forge
"""

from typing import Optional

from .change_kind import ChangeKind
from .diff_context import DiffContext
from .element_change import ElementChange
from .element_key import ElementKey
from .element_kind import ElementKind
from .field_change import FieldChange


class DocumentDiffer:
    """
    Compares the properties of two files: exports, imports and the header.
    """

    __context: DiffContext

    def __init__(self, context: DiffContext) -> None:
        """
        Args:
            context (DiffContext): Files of the comparison.
        """

        self.__context = context

    def diff(self) -> list[ElementChange]:
        """
        Compares the exports, the imports and the header of both files.

        Returns:
            list[ElementChange]: The changes.
        """

        return self.__diff_exports() + self.__diff_imports() + self.__diff_header()

    def __diff_exports(self) -> list[ElementChange]:
        """
        Compares the export names by the characters they export.

        Returns:
            list[ElementChange]: The changes.
        """

        source_exports: dict[str, int] = self.__context.source.exports
        target_exports: dict[str, int] = self.__context.target.exports

        changes: list[ElementChange] = []
        for name in sorted(set(source_exports) | set(target_exports)):
            before: Optional[str] = (
                str(source_exports[name]) if name in source_exports else None
            )
            after: Optional[str] = (
                self.__context.get_target_reference(target_exports[name])
                if name in target_exports
                else None
            )
            changes.extend(
                DocumentDiffer.__create_change(
                    ElementKind.Export, name, {"character": (before, after)}
                )
            )

        return changes

    def __diff_imports(self) -> list[ElementChange]:
        """
        Compares the imported characters by their names, ids and source files.

        Returns:
            list[ElementChange]: The changes.
        """

        source_imports: dict[str, int] = self.__context.source.imports
        target_imports: dict[str, int] = self.__context.target.imports
        source_urls: dict[str, str] = self.__context.source.import_urls
        target_urls: dict[str, str] = self.__context.target.import_urls

        changes: list[ElementChange] = []
        for name in sorted(set(source_imports) | set(target_imports)):
            character_before: Optional[str] = (
                str(source_imports[name]) if name in source_imports else None
            )
            character_after: Optional[str] = (
                self.__context.get_target_reference(target_imports[name])
                if name in target_imports
                else None
            )
            changes.extend(
                DocumentDiffer.__create_change(
                    ElementKind.Import,
                    name,
                    {
                        "character": (character_before, character_after),
                        "url": (source_urls.get(name), target_urls.get(name)),
                    },
                )
            )

        return changes

    def __diff_header(self) -> list[ElementChange]:
        """
        Compares the header properties.

        Returns:
            list[ElementChange]: The changes.
        """

        source_header: dict[str, str] = self.__context.source.header
        target_header: dict[str, str] = self.__context.target.header

        changes: list[ElementChange] = []
        for name in sorted(source_header):
            changes.extend(
                DocumentDiffer.__create_change(
                    ElementKind.Header,
                    name,
                    {"value": (source_header[name], target_header.get(name))},
                    always_changed=True,
                )
            )

        return changes

    @staticmethod
    def __create_change(
        kind: ElementKind,
        name: str,
        values: dict[str, tuple[Optional[str], Optional[str]]],
        always_changed: bool = False,
    ) -> list[ElementChange]:
        """
        Creates the change of a named element if any of its values differ.

        Args:
            kind (ElementKind): Kind of the element.
            name (str): Name of the element.
            values (dict[str, tuple[Optional[str], Optional[str]]]):
                Fields mapped to their values in the source and the target.
            always_changed (bool, optional):
                Whether the element exists in both files even if a value is missing,
                like the header. Defaults to False.

        Returns:
            list[ElementChange]: The change, if any.
        """

        fields: dict[str, FieldChange] = {
            field: FieldChange(before=before, after=after)
            for field, (before, after) in values.items()
            if before != after
        }
        if not fields:
            return []

        first_before, first_after = next(iter(values.values()))

        return [
            ElementChange(
                key=ElementKey(kind=kind, name=name),
                kind=(
                    ChangeKind.Changed
                    if always_changed
                    else ChangeKind.between(first_before, first_after)
                ),
                label=name,
                fields=fields,
            )
        ]
