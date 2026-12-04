"""
Copyright (c) Modding Forge
"""

from typing import Optional

import pytest

from core.swf.swf_document import SwfDocument
from core.swf.tag_fingerprint import TagFingerprint
from swf_test_builder import SwfTestBuilder


@pytest.mark.usefixtures("java_runtime")
class TestTagFingerprint:
    """
    Tests `core.swf.tag_fingerprint.TagFingerprint`.
    """

    def test_compute_with_mapped_references(self) -> None:
        """
        Tests that equal sprites referencing renumbered characters get equal
        fingerprints once their references are mapped.
        """

        # given
        source: SwfDocument = (
            SwfTestBuilder()
            .add_shape(1, "#ff0000")
            .add_shape(2, "#0000ff")
            .add_sprite(3, [(1, 1, None), (2, 2, "icon")])
            .build()
        )
        target: SwfDocument = (
            SwfTestBuilder()
            .add_shape(2, "#0000ff")
            .add_shape(5, "#ff0000")
            .add_sprite(9, [(1, 5, None), (2, 2, "icon")])
            .build()
        )

        # when
        source_fingerprint: Optional[str] = TagFingerprint.compute(
            source, 3, {1: 5, 2: 2}
        )
        target_fingerprint: Optional[str] = TagFingerprint.compute(target, 9)

        # then
        assert source_fingerprint is not None
        assert source_fingerprint == target_fingerprint

    def test_compute_without_mapped_reference(self) -> None:
        """
        Tests that a fingerprint cannot be computed while a reference is unmapped.
        """

        # given
        source: SwfDocument = (
            SwfTestBuilder()
            .add_shape(1, "#ff0000")
            .add_sprite(3, [(1, 1, None)])
            .build()
        )

        # when
        fingerprint: Optional[str] = TagFingerprint.compute(source, 3, {})

        # then
        assert fingerprint is None

    def test_compute_differs_for_different_content(self) -> None:
        """
        Tests that characters with different content get different fingerprints.
        """

        # given
        document: SwfDocument = (
            SwfTestBuilder().add_shape(1, "#ff0000").add_shape(2, "#00ff00").build()
        )

        # when / then
        assert TagFingerprint.compute(document, 1) != TagFingerprint.compute(document, 2)
