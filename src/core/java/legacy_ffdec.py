"""
Copyright (c) Modding Forge
"""

import logging
from pathlib import Path
from typing import Optional

import jpype

from core.utilities.filesystem import is_file

from .java_runtime import JavaRuntime


class LegacyFFDec:
    """
    FFDec 18.5.0, the version existing DIP patches were created with. Their XML paths
    and values follow its XML format, which later FFDec versions changed (for example
    matrix scales as floats instead of 16.16 fixed-point integers), so the patcher and
    the patch creator stay on it. It runs in the application's virtual machine with an
    own class loader, isolated from the current FFDec library on the class path, and
    behaves like the commandline of FFDec 18.5.0.
    """

    LIBRARY_FOLDER: str = "ffdec_legacy"
    """Folder of the legacy FFDec library inside the resources folder."""

    CHARSET: str = "UTF-8"
    """
    Charset for strings of SWF files before version 6; FFDec's commandline used the
    default charset of the formerly bundled Java 21 runtime.
    """

    SUPPORTED_SHAPE_SUFFIXES: tuple[str, ...] = (".svg", ".png", ".jpg", ".jpeg")
    """File types that are known to work as replacement shapes."""

    log: logging.Logger = logging.getLogger("LegacyFFDec")

    __java_runtime: JavaRuntime
    __library_path: Path
    __class_loader: Optional[jpype.JObject]

    def __init__(self, java_runtime: JavaRuntime, res_path: Path) -> None:
        """
        Args:
            java_runtime (JavaRuntime): Virtual machine that hosts the library.
            res_path (Path): Resources folder of the application.
        """

        self.__java_runtime = java_runtime
        self.__library_path = res_path / LegacyFFDec.LIBRARY_FOLDER
        self.__class_loader = None

    def replace_shapes(self, swf_file: Path, shapes: dict[Path, list[int]]) -> None:
        """
        Replaces shapes in an SWF file.

        Args:
            swf_file (Path): Path to SWF file.
            shapes (dict[Path, list[int]]):
                Replacement files (SVG or image) mapped to the ids of the shapes they
                replace.

        Raises:
            ValueError: When a character id does not exist or is not a shape.
        """

        self.log.info(f"Patching shapes of file '{swf_file.name}'...")

        swf: jpype.JObject = self.__load_swf(swf_file)
        shape_tag_class: jpype.JClass = self.__get_class(
            "com.jpexs.decompiler.flash.tags.base.ShapeTag"
        )

        for shape, ids in shapes.items():
            shape = shape.resolve()

            if not is_file(shape):
                self.log.error(
                    f"Failed to patch shape '{shape.name}': File does not exist!"
                )
                continue

            if shape.suffix.lower() not in LegacyFFDec.SUPPORTED_SHAPE_SUFFIXES:
                self.log.warning(
                    f"File type '{shape.suffix}' ('{shape.name}') is not supported or "
                    "tested and may lead to issues!"
                )

            for character_id in ids:
                character: Optional[jpype.JObject] = swf.getCharacter(character_id)
                if character is None:
                    raise ValueError(f"Character id {character_id} does not exist.")

                if not shape_tag_class.class_.isInstance(character):
                    raise ValueError(f"Character {character_id} is not a shape.")

                self.__replace_shape(character, shape)

        self.__save_swf(swf, swf_file)

        self.log.info("Shapes patched.")

    def swf2xml(self, swf_file: Path) -> Path:
        """
        Converts an SWF file to an XML file.

        Args:
            swf_file (Path): SWF file to convert to XML.

        Returns:
            Path: Converted XML file next to the SWF file.
        """

        self.log.info(f"Converting '{swf_file.name}' to XML...")

        out_path: Path = swf_file.with_suffix(".xml")

        swf: jpype.JObject = self.__load_swf(swf_file)
        exporter_class: jpype.JClass = self.__get_class(
            "com.jpexs.decompiler.flash.exporters.swf.SwfXmlExporter"
        )
        exporter_class().exportXml(swf, jpype.JClass("java.io.File")(str(out_path)))

        self.log.info("Converted to XML.")

        return out_path

    def xml2swf(self, xml_file: Path) -> Path:
        """
        Converts an XML file to an SWF file.

        Args:
            xml_file (Path): XML file to convert to SWF.

        Returns:
            Path: Converted SWF file next to the XML file.
        """

        self.log.info(f"Converting '{xml_file.name}' to SWF...")

        out_path: Path = xml_file.with_suffix(".swf")

        swf: jpype.JObject = self.__get_class("com.jpexs.decompiler.flash.SWF")(
            LegacyFFDec.CHARSET
        )
        importer_class: jpype.JClass = self.__get_class(
            "com.jpexs.decompiler.flash.importers.SwfXmlImporter"
        )
        input_stream: jpype.JObject = jpype.JClass("java.io.FileInputStream")(
            str(xml_file)
        )
        try:
            importer_class().importSwf(swf, input_stream)
        finally:
            input_stream.close()

        self.__save_swf(swf, out_path)

        self.log.info("Converted to SWF.")

        return out_path

    def export_shapes(
        self, swf_file: Path, shape_ids: list[int], outpath: Path, format: str
    ) -> None:
        """
        Exports the specified shapes from the specified SWF file to the specified output
        folder with the specified format.

        Args:
            swf_file (Path): Path to SWF file.
            shape_ids (list[int]): List of shape ids to export.
            outpath (Path): Path to folder the shapes get exported to.
            format (str): Export format of the shapes, for example `svg` or `png`.
        """

        self.log.info(f"Exporting {len(shape_ids)} shape(s) from '{swf_file}'...")

        swf: jpype.JObject = self.__load_swf(swf_file)
        character_tag_class: jpype.JClass = self.__get_class(
            "com.jpexs.decompiler.flash.tags.base.CharacterTag"
        )
        selected_tags: list[jpype.JObject] = [
            tag
            for tag in swf.getTags()
            if character_tag_class.class_.isInstance(tag)
            and int(tag.getCharacterId()) in shape_ids
        ]

        tag_list: jpype.JObject = self.__get_class(
            "com.jpexs.decompiler.flash.ReadOnlyTagList"
        )(jpype.JClass("java.util.ArrayList")(selected_tags))
        export_mode: jpype.JObject = self.__get_class(
            "com.jpexs.decompiler.flash.exporters.modes.ShapeExportMode"
        ).valueOf(format.upper())
        settings: jpype.JObject = self.__get_class(
            "com.jpexs.decompiler.flash.exporters.settings.ShapeExportSettings"
        )(export_mode, 1.0)

        self.__get_class(
            "com.jpexs.decompiler.flash.exporters.ShapeExporter"
        )().exportShapes(
            None,
            str(outpath),
            swf,
            tag_list,
            settings,
            swf.getExportEventListener(),
            1.0,
        )

        self.log.info(f"Shape(s) exported to '{outpath}'.")

    def __replace_shape(self, shape_tag: jpype.JObject, shape: Path) -> None:
        """
        Replaces a shape with the content of an SVG or image file.

        Args:
            shape_tag (jpype.JObject): Shape tag to replace.
            shape (Path): SVG or image file with the replacement.
        """

        if shape.suffix.lower() == ".svg":
            importer_class: jpype.JClass = self.__get_class(
                "com.jpexs.decompiler.flash.importers.svg.SvgImporter"
            )
            importer_class().importSvg(shape_tag, shape.read_text("utf-8"))

        else:
            importer_class = self.__get_class(
                "com.jpexs.decompiler.flash.importers.ShapeImporter"
            )
            # Format 0 detects the image type from the data; the shape is filled.
            importer_class().importImage(shape_tag, shape.read_bytes(), 0, True)

    def __load_swf(self, swf_file: Path) -> jpype.JObject:
        """
        Loads an SWF file.

        Args:
            swf_file (Path): SWF file to load.

        Returns:
            jpype.JObject: The loaded SWF (`com.jpexs.decompiler.flash.SWF`).
        """

        swf_class: jpype.JClass = self.__get_class("com.jpexs.decompiler.flash.SWF")
        input_stream: jpype.JObject = jpype.JClass("java.io.FileInputStream")(
            str(swf_file)
        )
        try:
            return swf_class(input_stream, False, LegacyFFDec.CHARSET)
        finally:
            input_stream.close()

    def __save_swf(self, swf: jpype.JObject, swf_file: Path) -> None:
        """
        Saves an SWF to a file.

        Args:
            swf (jpype.JObject): The SWF to save (`com.jpexs.decompiler.flash.SWF`).
            swf_file (Path): File to save the SWF to.
        """

        output_stream: jpype.JObject = jpype.JClass("java.io.BufferedOutputStream")(
            jpype.JClass("java.io.FileOutputStream")(str(swf_file))
        )
        try:
            swf.saveTo(output_stream)
        finally:
            output_stream.close()

    def __get_class(self, name: str) -> jpype.JClass:
        """
        Gets a class of the legacy library. Starts the virtual machine and creates the
        library's class loader on first use.

        Args:
            name (str): Fully qualified name of the class.

        Raises:
            FileNotFoundError: When the legacy library is missing.

        Returns:
            jpype.JClass: The class.
        """

        if self.__class_loader is None:
            jar_files: list[Path] = sorted(self.__library_path.glob("*.jar"))
            if not jar_files:
                raise FileNotFoundError(
                    f"Legacy FFDec library not found in '{self.__library_path}'."
                )

            self.__class_loader = self.__java_runtime.create_class_loader(jar_files)

        return jpype.JClass(name, loader=self.__class_loader)
