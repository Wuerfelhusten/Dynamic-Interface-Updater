"""
Copyright (c) Modding Forge
"""

from pathlib import Path

import jpype

from core.java.java_runtime import JavaRuntime
from core.java.legacy_ffdec import LegacyFFDec


class JavaTestUtils:
    """
    Test data and helpers for the tests of FFDec's libraries.
    """

    RES_PATH: Path = Path(__file__).parents[1] / "res"
    """Resources folder of the project."""

    SHAPE_ID: int = 1
    """Character id of the shape in the test SWF file."""

    @staticmethod
    def get_legacy_jar_files() -> list[Path]:
        """
        Returns:
            list[Path]: Jar files of the legacy FFDec library.
        """

        return sorted(
            (JavaTestUtils.RES_PATH / LegacyFFDec.LIBRARY_FOLDER).glob("*.jar")
        )

    @staticmethod
    def create_legacy_swf(java_runtime: JavaRuntime, swf_file: Path) -> None:
        """
        Creates an SWF file with one empty shape of 40 x 40 pixels, written by the
        legacy FFDec library.

        Args:
            java_runtime (JavaRuntime): The running virtual machine.
            swf_file (Path): File to create.
        """

        class_loader: jpype.JObject = java_runtime.create_class_loader(
            JavaTestUtils.get_legacy_jar_files()
        )

        def get_class(name: str) -> jpype.JClass:
            """
            Gets a class of the legacy library.

            Args:
                name (str): Name of the class relative to `com.jpexs.decompiler.flash`.

            Returns:
                jpype.JClass: The class.
            """

            return jpype.JClass(
                f"com.jpexs.decompiler.flash.{name}", loader=class_loader
            )

        rect_class: jpype.JClass = get_class("types.RECT")

        swf: jpype.JObject = get_class("SWF")(LegacyFFDec.CHARSET)
        swf.version = 10
        swf.frameRate = 30.0
        swf.frameCount = 1
        swf.hasEndTag = True
        swf.compression = get_class("SWFCompression").NONE
        swf.displayRect = rect_class(0, 8000, 0, 6000)

        # Replacement shapes are scaled into the bounds of the replaced shape.
        shape: jpype.JObject = get_class("tags.DefineShapeTag")(swf)
        shape.shapeId = JavaTestUtils.SHAPE_ID
        shape.shapeBounds = rect_class(0, 800, 0, 800)

        swf.addTag(shape)
        swf.addTag(get_class("tags.ShowFrameTag")(swf))

        output_stream: jpype.JObject = jpype.JClass("java.io.FileOutputStream")(
            str(swf_file)
        )
        try:
            swf.saveTo(output_stream)
        finally:
            output_stream.close()
