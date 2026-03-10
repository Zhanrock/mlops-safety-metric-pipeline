"""
Edge Case Data Loader
======================
Manages loading and iteration over edge-case video data used for
safety metric validation. Supports both real video files and
synthetic test fixtures.

Edge case categories represent challenging real-world conditions
that safety models must handle reliably.
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple

import numpy as np

from src.utils.logger import get_logger

logger = get_logger(__name__)

EDGE_CASE_CATEGORIES = [
    "low_light",
    "occlusion",
    "motion_blur",
    "weather_conditions",
    "crowded_scenes",
    "partial_visibility",
]


@dataclass
class VideoSample:
    """
    Represents a single labelled video sample for evaluation.

    Attributes:
        sample_id: Unique identifier
        category: Edge case category this sample belongs to
        ground_truth: True label (0=safe, 1=safety_event)
        frame_data: Numpy array representing frame pixel data
        metadata: Additional context (resolution, fps, source, etc.)
        video_path: Optional path to source video file
    """

    sample_id: str
    category: str
    ground_truth: int
    frame_data: np.ndarray
    metadata: Dict = field(default_factory=dict)
    video_path: Optional[str] = None

    def __repr__(self) -> str:
        shape = self.frame_data.shape
        return (
            f"VideoSample(id={self.sample_id}, category={self.category}, "
            f"gt={self.ground_truth}, shape={shape})"
        )


class EdgeCaseDataLoader:
    """
    Loads edge-case video samples for model validation.

    Supports:
    - Loading from JSON metadata + numpy .npy frame files
    - Generating synthetic test data for CI/CD pipelines
    - Filtering by category
    - Streaming large datasets without loading all into memory

    Example:
        loader = EdgeCaseDataLoader("tests/fixtures/")
        for sample in loader.stream_samples(category="low_light"):
            result = model.predict(sample.frame_data, sample.sample_id)
    """

    def __init__(
        self,
        data_path: str = "tests/fixtures/edge_case_videos/",
        metadata_path: str = "tests/fixtures/edge_case_metadata.json",
        use_synthetic: bool = False,
        synthetic_count: int = 200,
    ):
        self._data_path = Path(data_path)
        self._metadata_path = Path(metadata_path)
        self._use_synthetic = use_synthetic
        self._synthetic_count = synthetic_count
        self._metadata: List[Dict] = []
        self._load_metadata()

    def _load_metadata(self) -> None:
        """Load sample metadata from JSON annotation file."""
        if self._use_synthetic:
            self._metadata = self._generate_synthetic_metadata()
            logger.info(
                f"Using {len(self._metadata)} synthetic edge case samples."
            )
            return

        if not self._metadata_path.exists():
            logger.warning(
                f"Metadata file not found at {self._metadata_path}. "
                "Falling back to synthetic data."
            )
            self._metadata = self._generate_synthetic_metadata()
            return

        with open(self._metadata_path, "r") as f:
            self._metadata = json.load(f)

        logger.info(f"Loaded metadata for {len(self._metadata)} samples.")

    def _generate_synthetic_metadata(self) -> List[Dict]:
        """
        Generate deterministic synthetic metadata for testing.

        Distributes samples evenly across edge case categories with
        a realistic 30% positive (safety event) rate.
        """
        rng = np.random.default_rng(seed=42)  # Fixed seed for reproducibility
        samples = []

        for i in range(self._synthetic_count):
            category = EDGE_CASE_CATEGORIES[i % len(EDGE_CASE_CATEGORIES)]
            ground_truth = int(rng.random() < 0.30)  # 30% positive rate

            samples.append(
                {
                    "sample_id": f"synthetic_{category}_{i:04d}",
                    "category": category,
                    "ground_truth": ground_truth,
                    "resolution": "1920x1080",
                    "fps": 30,
                    "duration_frames": 1,
                    "source": "synthetic",
                }
            )

        return samples

    def _load_frame(self, sample_meta: Dict) -> np.ndarray:
        """
        Load frame data for a sample.

        Tries to load from disk first; falls back to deterministic
        synthetic frame generation.
        """
        if not self._use_synthetic and self._data_path.exists():
            frame_file = self._data_path / f"{sample_meta['sample_id']}.npy"
            if frame_file.exists():
                return np.load(str(frame_file))

        # Generate deterministic synthetic frame based on sample ID
        seed = hash(sample_meta["sample_id"]) % (2**31)
        rng = np.random.default_rng(seed=seed)

        # Simulate different visual characteristics per category
        category = sample_meta.get("category", "unknown")
        if category == "low_light":
            frame = rng.integers(0, 50, size=(224, 224, 3), dtype=np.uint8)
        elif category == "motion_blur":
            frame = rng.integers(100, 200, size=(224, 224, 3), dtype=np.uint8)
        elif category == "weather_conditions":
            frame = rng.integers(150, 255, size=(224, 224, 3), dtype=np.uint8)
        else:
            frame = rng.integers(0, 255, size=(224, 224, 3), dtype=np.uint8)

        return frame

    def get_samples(
        self,
        category: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> List[VideoSample]:
        """
        Load all samples matching filter criteria into memory.

        Args:
            category: Filter to specific edge case category
            limit: Maximum number of samples to return

        Returns:
            List of VideoSample objects
        """
        samples = []
        filtered_meta = self._metadata

        if category:
            filtered_meta = [
                m for m in filtered_meta if m.get("category") == category
            ]

        if limit:
            filtered_meta = filtered_meta[:limit]

        for meta in filtered_meta:
            frame = self._load_frame(meta)
            sample = VideoSample(
                sample_id=meta["sample_id"],
                category=meta["category"],
                ground_truth=meta["ground_truth"],
                frame_data=frame,
                metadata={k: v for k, v in meta.items()
                          if k not in ("sample_id", "category", "ground_truth")},
            )
            samples.append(sample)

        logger.debug(f"Loaded {len(samples)} samples (category={category})")
        return samples

    def stream_samples(
        self,
        category: Optional[str] = None,
    ) -> Generator[VideoSample, None, None]:
        """
        Stream samples one at a time (memory-efficient for large datasets).

        Args:
            category: Filter to specific edge case category

        Yields:
            VideoSample objects one at a time
        """
        filtered_meta = self._metadata
        if category:
            filtered_meta = [
                m for m in filtered_meta if m.get("category") == category
            ]

        for meta in filtered_meta:
            frame = self._load_frame(meta)
            yield VideoSample(
                sample_id=meta["sample_id"],
                category=meta["category"],
                ground_truth=meta["ground_truth"],
                frame_data=frame,
                metadata={k: v for k, v in meta.items()
                          if k not in ("sample_id", "category", "ground_truth")},
            )

    @property
    def total_samples(self) -> int:
        return len(self._metadata)

    @property
    def categories(self) -> List[str]:
        return list({m["category"] for m in self._metadata})

    def category_distribution(self) -> Dict[str, Dict]:
        """Return count and positive rate breakdown per category."""
        dist: Dict[str, Dict] = {}
        for meta in self._metadata:
            cat = meta["category"]
            if cat not in dist:
                dist[cat] = {"total": 0, "positives": 0}
            dist[cat]["total"] += 1
            dist[cat]["positives"] += meta["ground_truth"]

        for cat, stats in dist.items():
            total = stats["total"]
            stats["positive_rate"] = round(stats["positives"] / total, 3) if total > 0 else 0.0

        return dist
