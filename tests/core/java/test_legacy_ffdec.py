"""
Copyright (c) Modding Forge
"""

import shutil
from pathlib import Path

import pytest

from core.java.legacy_ffdec import LegacyFFDec
from java_test_utils import JavaTestUtils

SVG_SHAPE: str = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" '
    'viewBox="0 0 40 40"><rect x="2" y="2" width="36" height="36" fill="#ff8800"/>'
    "</svg>"
)
"""Orange square used as replacement shape."""


class TestLegacyFFDec:
    """
    Tests `core.java.legacy_ffdec.LegacyFFDec`.
    """

    def test_swf2xml_and_xml2swf_round_trip(
        self, legacy_ffdec: LegacyFFDec, legacy_swf_file: Path, tmp_path: Path
    ) -> None:
        """
        Tests that converting an SWF file to XML and back restores the identical file.
        """

        # given
        converted_folder: Path = tmp_path / "converted"
        converted_folder.mkdir()

        # when
        xml_file: Path = legacy_ffdec.swf2xml(legacy_swf_file)
        moved_xml_file: Path = Path(shutil.move(xml_file, converted_folder))
        converted_swf_file: Path = legacy_ffdec.xml2swf(moved_xml_file)

        # then
        assert moved_xml_file.read_text("utf-8").startswith("<?xml")
        assert converted_swf_file.read_bytes() == legacy_swf_file.read_bytes()

    def test_replace_shapes_with_svg(
        self, legacy_ffdec: LegacyFFDec, legacy_swf_file: Path, tmp_path: Path
    ) -> None:
        """
        Tests that a shape is replaced with the content of an SVG file.
        """

        # given
        svg_file: Path = tmp_path / "square.svg"
        svg_file.write_text(SVG_SHAPE, "utf-8")

        # when
        legacy_ffdec.replace_shapes(
            legacy_swf_file, {svg_file: [JavaTestUtils.SHAPE_ID]}
        )
        xml: str = legacy_ffdec.swf2xml(legacy_swf_file).read_text("utf-8")

        # then
        assert 'red="255"' in xml
        assert 'green="136"' in xml

    def test_replace_shapes_with_unknown_id(
        self, legacy_ffdec: LegacyFFDec, legacy_swf_file: Path, tmp_path: Path
    ) -> None:
        """
        Tests that replacing a character that does not exist raises a ValueError.
        """

        # given
        svg_file: Path = tmp_path / "square.svg"
        svg_file.write_text(SVG_SHAPE, "utf-8")

        # when / then
        with pytest.raises(ValueError):
            legacy_ffdec.replace_shapes(
                legacy_swf_file, {svg_file: [JavaTestUtils.SHAPE_ID + 1]}
            )

    @pytest.mark.parametrize("format", ["svg", "png"])
    def test_export_shapes(
        self,
        legacy_ffdec: LegacyFFDec,
        legacy_swf_file: Path,
        tmp_path: Path,
        format: str,
    ) -> None:
        """
        Tests that shapes are exported to one file per shape, named by its id.
        """

        # given
        output_folder: Path = tmp_path / "shapes"

        # when
        legacy_ffdec.export_shapes(
            legacy_swf_file, [JavaTestUtils.SHAPE_ID], output_folder, format
        )

        # then
        assert [path.name for path in output_folder.iterdir()] == [
            f"{JavaTestUtils.SHAPE_ID}.{format}"
        ]
