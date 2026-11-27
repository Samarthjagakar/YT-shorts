"""Shared launch-pack pacing and reviewed data for the editorial cuts."""
from .launch_pack import APPLE_RECEIPT, get_story
from .runtime import FPS, scene_frames

IPHONE_BEATS = ("iphone_hook", "iphone_product", "iphone_build", "iphone_equation",
                "iphone_costs", "iphone_margin", "iphone_disclosure", "iphone_loop")
REVEAL_SCENE = IPHONE_BEATS.index("iphone_equation")
BUILD_COST, GAP = APPLE_RECEIPT["values"]
RETAIL_PRICE = BUILD_COST + GAP
REVEALS = {
    "Apple": (REVEAL_SCENE, "leftover"),
    "Nvidia": (6, "grand"),
    "Amazon": (6, "nearly"),
    "Starbucks": (5, "eight"),
    "Costco": (5, "five"),
    "Ferrari": (3, "flips"),
    "OpenAI": (2, "million"),
}


def editorial_lead(topic: str) -> str | None:
    story = get_story(topic)
    return story.brands[0] if story else None


def reveal_frame(words, scene_start: int, duration: float, lead: str = "Apple") -> int:
    """Cue the result near its spoken beat and reserve a full second to read it."""
    index, keyword = REVEALS[lead]
    spoken = next((round(word.start * FPS) for word in words
                   if word.scene_index == index and word.text.casefold().strip(".,?!") == keyword),
                  scene_start + round(.9 * FPS))
    return min(max(scene_start, spoken), scene_start + max(0, scene_frames(duration) - FPS))
