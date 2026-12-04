"""
Copyright (c) Modding Forge
"""

from pydantic import BaseModel

from .update_package import UpdatePackage


class UpdateBundle(BaseModel, frozen=True):
    """
    Update package in memory: its manifest and the files it contains.
    """

    package: UpdatePackage
    """Manifest of the package."""

    contents: dict[str, bytes]
    """
    Paths in the package (with `/`) mapped to the contents of the files: SWF files,
    decompiled scripts and the summary; the manifest is written from `package`.
    """
