"""Persistent image library used by the image recall listener."""

import difflib
import hashlib
import json
import random
import re
import shutil
import uuid
from pathlib import Path

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Image
from astrbot.core.config import AstrBotConfig
from astrbot.core.message.components import At

SIZE_LIMIT = 5 * 1024 * 1024


class ImageLibraryFilter(filter.CustomFilter):
    """Activate the image listener only for relevant private or mentioned messages."""

    def filter(self, event: AstrMessageEvent, cfg: AstrBotConfig) -> bool:
        """Check whether this message can save or recall a named image.

        Args:
            event: Incoming message event.
            cfg: Configuration for the current conversation.

        Returns:
            Whether the image library should inspect this event.
        """
        message = event.get_messages()
        is_private = event.is_private_chat()
        is_mentioned = any(
            isinstance(component, At) and str(component.qq) == str(event.get_self_id())
            for component in message
        )
        if not (is_private or is_mentioned):
            return False
        return bool(re.match(r"^\s*(?:这是|发)\s*.+", event.get_message_str() or ""))


async def save_images(data_dir: Path, label: str, images: list[Image]) -> int:
    """Copy message images into the plugin data directory and index them.

    Args:
        data_dir: Persistent data directory returned by ``StarTools``.
        label: Name associated with the images.
        images: Image components from the current or replied-to message.

    Returns:
        Number of images successfully saved.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    image_dir = data_dir / "saved_images"
    image_dir.mkdir(parents=True, exist_ok=True)
    index_path = data_dir / "images.json"
    index = (
        json.loads(index_path.read_text(encoding="utf-8"))
        if index_path.exists()
        else {}
    )
    entry = index.setdefault(label, {"files": [], "next_index": 0})
    label_dir = image_dir / hashlib.sha256(label.encode("utf-8")).hexdigest()[:16]
    label_dir.mkdir(parents=True, exist_ok=True)

    saved_count = 0
    for image in images:
        try:
            source_path = Path(await image.convert_to_file_path())
            if not source_path.is_file() or source_path.stat().st_size > SIZE_LIMIT:
                continue
            suffix = source_path.suffix.lower() or ".img"
            destination = label_dir / f"{uuid.uuid4().hex}{suffix}"
            shutil.copy2(source_path, destination)
            entry["files"].append(str(destination.relative_to(data_dir)))
            saved_count += 1
        except Exception as exc:
            logger.warning("Failed to save an image in the image library: %s", exc)
            continue

    if saved_count:
        index_path.write_text(
            json.dumps(index, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return saved_count


def next_image(data_dir: Path, requested_label: str) -> tuple[str, Path] | None:
    """Resolve a label exactly or fuzzily and return its next image in order.

    Args:
        data_dir: Persistent data directory returned by ``StarTools``.
        requested_label: Label requested by the user.

    Returns:
        The matched label and image path, or None if no saved image exists.
    """
    index_path = data_dir / "images.json"
    if not index_path.is_file():
        return None

    index = json.loads(index_path.read_text(encoding="utf-8"))
    if not index:
        return None

    normalized_label = requested_label.casefold().strip()
    label_by_normalized = {label.casefold(): label for label in index}
    matched_label = label_by_normalized.get(normalized_label)
    if matched_label is None:
        overlapping_labels = [
            label for label in index if set(normalized_label) & set(label.casefold())
        ]
        if not overlapping_labels:
            available_images = [
                data_dir / file_path
                for label, entry in index.items()
                for file_path in entry.get("files", [])
                if (data_dir / file_path).is_file()
            ]
            return ("", random.choice(available_images)) if available_images else None

        matched_label = max(
            overlapping_labels,
            key=lambda label: difflib.SequenceMatcher(
                None,
                normalized_label,
                label.casefold(),
            ).ratio(),
        )

    entry = index[matched_label]
    files = [
        file_path
        for file_path in entry.get("files", [])
        if (data_dir / file_path).is_file()
    ]
    if not files:
        return None

    next_index = entry.get("next_index", 0) % len(files)
    image_path = data_dir / files[next_index]
    entry["files"] = files
    entry["next_index"] = (next_index + 1) % len(files)
    index_path.write_text(
        json.dumps(index, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return matched_label, image_path
