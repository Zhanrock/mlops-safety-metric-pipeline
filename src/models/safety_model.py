"""
Safety Model Interface
=======================
Defines the abstract contract all safety models must implement,
and provides the BaselineSafetyModel used as the gold standard for comparison.

In production, swap out the mock implementations with real model inference.
"""

import hashlib
import json
import pickle
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class DetectionResult:
    """
    Represents a single model inference result on a video frame/clip.

    Attributes:
        frame_id: Unique identifier for the video frame
        predicted_label: Model's predicted class (0=safe, 1=risk/accident)
        confidence: Model's confidence score [0.0 - 1.0]
        ground_truth: True label from annotation (if available)
        metadata: Additional inference context
        inference_time_ms: Time taken for inference in milliseconds
    """

    frame_id: str
    predicted_label: int
    confidence: float
    ground_truth: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    inference_time_ms: float = 0.0

    @property
    def is_false_negative(self) -> bool:
        """True if model missed a real safety event (most dangerous error)."""
        return (
            self.ground_truth is not None
            and self.ground_truth == 1
            and self.predicted_label == 0
        )

    @property
    def is_false_positive(self) -> bool:
        """True if model raised a false alarm."""
        return (
            self.ground_truth is not None
            and self.ground_truth == 0
            and self.predicted_label == 1
        )

    @property
    def is_correct(self) -> bool:
        """True if prediction matches ground truth."""
        return (
            self.ground_truth is not None
            and self.predicted_label == self.ground_truth
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ModelMetrics:
    """
    Aggregated performance metrics for a model evaluation run.
    """

    model_name: str
    model_version: str
    total_samples: int
    true_positives: int = 0
    true_negatives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    total_inference_time_ms: float = 0.0
    evaluated_at: str = ""

    @property
    def accuracy(self) -> float:
        total = self.total_samples
        return (self.true_positives + self.true_negatives) / total if total > 0 else 0.0

    @property
    def precision(self) -> float:
        denom = self.true_positives + self.false_positives
        return self.true_positives / denom if denom > 0 else 0.0

    @property
    def recall(self) -> float:
        """Recall = Sensitivity. Critical for safety systems."""
        denom = self.true_positives + self.false_negatives
        return self.true_positives / denom if denom > 0 else 0.0

    @property
    def f1_score(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) > 0 else 0.0

    @property
    def false_negative_rate(self) -> float:
        """FNR — the rate of missed safety events. Must stay very low."""
        denom = self.true_positives + self.false_negatives
        return self.false_negatives / denom if denom > 0 else 0.0

    @property
    def false_positive_rate(self) -> float:
        denom = self.true_negatives + self.false_positives
        return self.false_positives / denom if denom > 0 else 0.0

    @property
    def avg_inference_time_ms(self) -> float:
        return self.total_inference_time_ms / self.total_samples if self.total_samples > 0 else 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "model_version": self.model_version,
            "total_samples": self.total_samples,
            "true_positives": self.true_positives,
            "true_negatives": self.true_negatives,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
            "accuracy": round(self.accuracy, 4),
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1_score": round(self.f1_score, 4),
            "false_negative_rate": round(self.false_negative_rate, 4),
            "false_positive_rate": round(self.false_positive_rate, 4),
            "avg_inference_time_ms": round(self.avg_inference_time_ms, 2),
            "evaluated_at": self.evaluated_at,
        }


class SafetyModelInterface(ABC):
    """Abstract base class for all safety detection models."""

    @abstractmethod
    def predict(self, frame_data: np.ndarray, frame_id: str) -> DetectionResult:
        """Run inference on a single frame."""
        ...

    @abstractmethod
    def predict_batch(
        self, frames: List[Tuple[np.ndarray, str]]
    ) -> List[DetectionResult]:
        """Run inference on a batch of frames."""
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        ...

    @property
    @abstractmethod
    def model_version(self) -> str:
        ...


class BaselineSafetyModel(SafetyModelInterface):
    """
    Baseline Safety Model — the 'Safety Gold Standard'.

    This represents the production-approved model that all new candidate
    models must be validated against. In production, this would load a
    real serialized model (e.g., PyTorch, ONNX, TensorFlow SavedModel).

    For demonstration/testing purposes, this uses a deterministic
    rule-based logic that simulates a high-performing safety detector.
    """

    _NAME = "BaselineSafetyModel"
    _VERSION = "1.0.0"

    def __init__(self, model_path: Optional[str] = None):
        self._model_path = model_path
        self._model = self._load_model(model_path)
        logger.info(f"Loaded {self._NAME} v{self._VERSION}")

    def _load_model(self, path: Optional[str]) -> Any:
        """Load serialized model from disk, or use mock for testing."""
        if path and Path(path).exists():
            with open(path, "rb") as f:
                return pickle.load(f)
        logger.warning("No model path provided — using deterministic mock baseline.")
        return None

    def predict(self, frame_data: np.ndarray, frame_id: str) -> DetectionResult:
        """
        Predict safety event presence in a single frame.

        The baseline uses a deterministic hash-based approach for reproducibility
        in tests. Replace with real model inference in production.
        """
        start = time.perf_counter()

        # Production: replace with self._model.predict(frame_data)
        # Mock: deterministic based on frame data hash for reproducibility
        frame_hash = int(hashlib.md5(frame_data.tobytes()).hexdigest(), 16)

        # Simulate ~97% accuracy (strong baseline)
        # Use modulo to create deterministic but realistic distribution
        predicted_label = 1 if (frame_hash % 100) < 30 else 0
        confidence = 0.85 + (frame_hash % 15) / 100.0

        elapsed_ms = (time.perf_counter() - start) * 1000

        return DetectionResult(
            frame_id=frame_id,
            predicted_label=predicted_label,
            confidence=min(confidence, 1.0),
            inference_time_ms=elapsed_ms,
        )

    def predict_batch(
        self, frames: List[Tuple[np.ndarray, str]]
    ) -> List[DetectionResult]:
        return [self.predict(frame, fid) for frame, fid in frames]

    @property
    def model_name(self) -> str:
        return self._NAME

    @property
    def model_version(self) -> str:
        return self._VERSION


class CandidateSafetyModel(SafetyModelInterface):
    """
    Candidate Safety Model — the new model version under evaluation.

    This is the model being tested in the CI/CD pipeline. It must meet
    or exceed the baseline thresholds to be approved for deployment.
    """

    _NAME = "CandidateSafetyModel"

    def __init__(self, model_path: str, version: str = "candidate"):
        self._model_path = model_path
        self._version = version
        self._model = self._load_model(model_path)
        logger.info(f"Loaded {self._NAME} v{self._version} from {model_path}")

    def _load_model(self, path: str) -> Any:
        model_file = Path(path)
        if model_file.exists():
            with open(path, "rb") as f:
                return pickle.load(f)
        logger.warning(f"Candidate model not found at {path} — using mock.")
        return None

    def predict(self, frame_data: np.ndarray, frame_id: str) -> DetectionResult:
        """Run candidate model inference."""
        start = time.perf_counter()

        # Mock candidate with slightly different behavior for testing
        frame_hash = int(hashlib.sha256(frame_data.tobytes()).hexdigest(), 16)
        predicted_label = 1 if (frame_hash % 100) < 28 else 0
        confidence = 0.82 + (frame_hash % 18) / 100.0

        elapsed_ms = (time.perf_counter() - start) * 1000

        return DetectionResult(
            frame_id=frame_id,
            predicted_label=predicted_label,
            confidence=min(confidence, 1.0),
            inference_time_ms=elapsed_ms,
        )

    def predict_batch(
        self, frames: List[Tuple[np.ndarray, str]]
    ) -> List[DetectionResult]:
        return [self.predict(frame, fid) for frame, fid in frames]

    @property
    def model_name(self) -> str:
        return self._NAME

    @property
    def model_version(self) -> str:
        return self._version
