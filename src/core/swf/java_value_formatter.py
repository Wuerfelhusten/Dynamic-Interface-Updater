"""
Copyright (c) Modding Forge
"""

import jpype


class JavaValueFormatter:
    """
    Formats values of FFDec's object model (matrices, color transforms, filters,
    rectangles, colors …) as stable text, so that values of two files can be compared
    and shown in reports.
    """

    SKIPPED_ANNOTATIONS: frozenset[str] = frozenset({"Internal", "Calculated"})
    """Annotations of fields that FFDec derives or uses internally; they are skipped."""

    FFDEC_PACKAGE: str = "com.jpexs."
    """Package prefix of FFDec's classes, whose public fields are formatted."""

    MAX_DEPTH: int = 8
    """Nesting depth up to which values are formatted."""

    @staticmethod
    def format(value: object) -> str:
        """
        Formats a value: FFDec's objects by their public fields, lists element-wise,
        byte arrays as hex and everything else by its text.

        Args:
            value (object): The value; None stands for Java's `null`.

        Returns:
            str: The formatted value.
        """

        return JavaValueFormatter.__format(value, 0)

    @staticmethod
    def get_field(value: jpype.JObject, name: str) -> object:
        """
        Gets a public field through reflection, which also works for fields that share
        their name with a method.

        Args:
            value (jpype.JObject): Object with the field.
            name (str): Name of the field.

        Returns:
            object: Value of the field.
        """

        return value.getClass().getField(name).get(value)

    @staticmethod
    def get_public_fields(
        value: jpype.JObject, declared_only: bool = False
    ) -> list[str]:
        """
        Gets the names of the public, non-static fields of an object that FFDec neither
        derives nor uses internally.

        Args:
            value (jpype.JObject): The object.
            declared_only (bool, optional):
                Whether to only include fields declared by the object's own class.
                Defaults to False.

        Returns:
            list[str]: Names of the fields, in declaration order.
        """

        modifier_class: jpype.JClass = jpype.JClass("java.lang.reflect.Modifier")
        fields: jpype.JObject = (
            value.getClass().getDeclaredFields()
            if declared_only
            else value.getClass().getFields()
        )

        names: list[str] = []
        for field in fields:
            modifiers: int = int(field.getModifiers())
            if not modifier_class.isPublic(modifiers) or modifier_class.isStatic(
                modifiers
            ):
                continue

            annotations: set[str] = {
                str(annotation.annotationType().getSimpleName())
                for annotation in field.getAnnotations()
            }
            if annotations & JavaValueFormatter.SKIPPED_ANNOTATIONS:
                continue

            names.append(str(field.getName()))

        return names

    @staticmethod
    def __format(value: object, depth: int) -> str:
        """
        Formats a value up to the maximum nesting depth.

        Args:
            value (object): The value.
            depth (int): Current nesting depth.

        Returns:
            str: The formatted value.
        """

        if value is None:
            return "null"

        if isinstance(value, (bool, int, float, str)):
            return str(value)

        if isinstance(value, bytes):
            return value.hex()

        if not isinstance(value, jpype.JObject):
            return str(value)

        if isinstance(value, jpype.JArray):
            # JPype names array classes like Java, for example "byte[]".
            if type(value).__name__ == "byte[]":
                return bytes(value).hex()

            return JavaValueFormatter.__format_items(value, depth)

        if jpype.JClass("java.util.Collection").class_.isInstance(value):
            return JavaValueFormatter.__format_items(value, depth)

        class_name: str = str(value.getClass().getName())
        if (
            not class_name.startswith(JavaValueFormatter.FFDEC_PACKAGE)
            or depth >= JavaValueFormatter.MAX_DEPTH
            or value.getClass().isEnum()
        ):
            return str(value)

        fields: list[str] = []
        for name in JavaValueFormatter.get_public_fields(value):
            field_value: object = JavaValueFormatter.get_field(value, name)
            fields.append(
                f"{name}={JavaValueFormatter.__format(field_value, depth + 1)}"
            )

        return f"{value.getClass().getSimpleName()}({','.join(fields)})"

    @staticmethod
    def __format_items(items: jpype.JObject, depth: int) -> str:
        """
        Formats the items of a collection or an array.

        Args:
            items (jpype.JObject): The collection or array.
            depth (int): Current nesting depth.

        Returns:
            str: The formatted items.
        """

        return (
            "["
            + ",".join(JavaValueFormatter.__format(item, depth + 1) for item in items)
            + "]"
        )
