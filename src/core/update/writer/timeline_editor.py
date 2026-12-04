"""
Copyright (c) Modding Forge
"""

import jpype


class TimelineEditor:
    """
    Edits the tags of a timeline (the root timeline or a sprite) frame by frame.
    """

    SHOW_FRAME: str = "ShowFrame"
    """Name of the tag that ends a frame."""

    __timelined: jpype.JObject
    __swf: jpype.JObject
    __is_root: bool

    def __init__(
        self, timelined: jpype.JObject, swf: jpype.JObject, is_root: bool
    ) -> None:
        """
        Args:
            timelined (jpype.JObject):
                The SWF for the root timeline, otherwise the sprite.
            swf (jpype.JObject): The SWF the timeline belongs to.
            is_root (bool): Whether the timeline is the root timeline.
        """

        self.__timelined = timelined
        self.__swf = swf
        self.__is_root = is_root

    @property
    def tags(self) -> list[jpype.JObject]:
        """The tags of the timeline."""

        return list(self.__timelined.getTags())

    @property
    def frame_count(self) -> int:
        """Number of frames, counted by the tags that end frames."""

        return sum(
            1 for tag in self.tags if str(tag.getTagName()) == TimelineEditor.SHOW_FRAME
        )

    def get_frame_tags(self, frame: int) -> list[jpype.JObject]:
        """
        Args:
            frame (int): A frame, starting at 1.

        Returns:
            list[jpype.JObject]: The tags of the frame, without the tag that ends it.
        """

        frame_tags: list[jpype.JObject] = []
        current: int = 1
        for tag in self.tags:
            if str(tag.getTagName()) == TimelineEditor.SHOW_FRAME:
                if current == frame:
                    break

                current += 1
            elif current == frame:
                frame_tags.append(tag)

        return frame_tags

    def get_depth_tags(self, depth: int) -> list[jpype.JObject]:
        """
        Args:
            depth (int): A depth.

        Returns:
            list[jpype.JObject]: The tags that place or remove characters at the depth.
        """

        depth_tag_class: jpype.JClass = jpype.JClass(
            "com.jpexs.decompiler.flash.tags.base.DepthTag"
        )

        return [
            tag
            for tag in self.tags
            if depth_tag_class.class_.isInstance(tag) and int(tag.getDepth()) == depth
        ]

    def insert_at_frame_end(self, frame: int, tag: jpype.JObject) -> None:
        """
        Inserts a tag at the end of a frame, before the tag that ends it.

        Args:
            frame (int): The frame, starting at 1.
            tag (jpype.JObject): The tag.
        """

        self.__timelined.addTag(self.__get_frame_end_index(frame), tag)

    def insert_at_frame_start(self, frame: int, tag: jpype.JObject) -> None:
        """
        Inserts a tag at the start of a frame.

        Args:
            frame (int): The frame, starting at 1.
            tag (jpype.JObject): The tag.
        """

        index: int = 0 if frame <= 1 else self.__get_frame_end_index(frame - 1) + 1
        self.__timelined.addTag(index, tag)

    def remove(self, tag: jpype.JObject) -> None:
        """
        Removes a tag.

        Args:
            tag (jpype.JObject): The tag.
        """

        self.__timelined.removeTag(tag)

    def set_frame_count(self, count: int) -> None:
        """
        Adds frames at the end, or removes the tags of frames after the count.

        Args:
            count (int): The new number of frames.
        """

        current: int = self.frame_count
        while current < count:
            self.__timelined.addTag(
                jpype.JClass("com.jpexs.decompiler.flash.tags.ShowFrameTag")(self.__swf)
            )
            current += 1

        if current > count:
            ends: int = 0
            for tag in self.tags:
                if ends >= count and str(tag.getTagName()) != "End":
                    self.__timelined.removeTag(tag)
                elif str(tag.getTagName()) == TimelineEditor.SHOW_FRAME:
                    ends += 1

    def finish(self) -> None:
        """
        Updates FFDec's model of the timeline after edits.
        """

        count: int = self.frame_count
        if self.__is_root:
            self.__swf.frameCount = count
            self.__swf.resetTimelines(self.__swf)
        else:
            self.__timelined.frameCount = count
            self.__timelined.setModified(True)
            self.__timelined.resetTimeline()

    def __get_frame_end_index(self, frame: int) -> int:
        """
        Args:
            frame (int): A frame, starting at 1.

        Returns:
            int: Index of the tag that ends the frame; the end of the tags if missing.
        """

        tags: list[jpype.JObject] = self.tags
        current: int = 0
        for index, tag in enumerate(tags):
            if str(tag.getTagName()) == TimelineEditor.SHOW_FRAME:
                current += 1
                if current == frame:
                    return index

        return len(tags)
