# SPDX-License-Identifier: MIT
"""Frigate DetectionApi adapter for the Omamobile fixed-layout ZMQ sidecar.

Place this module in frigate/detectors/plugins and make the omamobile_tpu Python
package importable.  Frigate discovers plugin subclasses at startup.  The wire
layout is [ymin, xmin, ymax, xmax, class_id, score]; detect_raw converts it to
Frigate's public [class_id, score, ymin, xmin, ymax, xmax] layout. Native replies
are required by default; recorded-test explicitly opts into offline replay.
"""
from typing import ClassVar, Literal

import numpy as np
from pydantic import ConfigDict, Field, model_validator

from frigate.detectors.detection_api import DetectionApi
from frigate.detectors.detector_config import BaseDetectorConfig, ModelTypeEnum

from omamobile_tpu.client import DetectorProtocolError, ZmqDetectorClient

DETECTOR_KEY = "omamobile_tpu"


class OmamobileTpuDetectorConfig(BaseDetectorConfig):
    model_config = ConfigDict(
        title="Omamobile recorded/native detector sidecar", validate_assignment=True
    )
    # Informational only: Frigate v0.18.3 does not consume this attribute.
    # Detector processes and the REP sidecar provide the actual serialization.
    shareable: ClassVar[bool] = False

    type: Literal[DETECTOR_KEY]
    mode: Literal["native", "recorded-test"] = Field(
        default="native",
        title="Native inference or explicitly opted-in recorded protocol testing",
    )
    endpoint: str = Field(
        default="ipc:///run/omamobile/tpu-detector.ipc",
        title="ZMQ sidecar endpoint",
    )
    timeout_ms: int = Field(
        default=1000,
        ge=1,
        le=60000,
        title="Complete request/reply timeout in milliseconds",
    )

    @model_validator(mode="after")
    def require_ssd_model(self):
        if self.model is not None and self.model.model_type != ModelTypeEnum.ssd:
            raise ValueError("omamobile_tpu supports only SSD model_type")
        return self


class OmamobileTpuDetector(DetectionApi):
    type_key = DETECTOR_KEY
    supported_models = [ModelTypeEnum.ssd]

    def __init__(self, detector_config: OmamobileTpuDetectorConfig):
        self.detector_config = detector_config
        self.thresh = 0.4
        self.height = detector_config.model.height
        self.width = detector_config.model.width
        self.model_type = detector_config.model.model_type
        self.client = ZmqDetectorClient(
            detector_config.endpoint, detector_config.timeout_ms
        )

    @property
    def last_native_metadata(self):
        """Last sideband sequence/count/error, including failed calls."""
        return self.client.last_native_metadata

    def detect_raw(self, tensor_input):
        expected = (1, self.height, self.width, 3)
        if tensor_input.shape != expected:
            raise ValueError(
                f"input shape {tensor_input.shape} does not match model shape {expected}"
            )
        result = self.client.detect(tensor_input)
        expected_source = (
            "recorded" if self.detector_config.mode == "recorded-test" else "native"
        )
        if result.source != expected_source:
            raise DetectorProtocolError(
                f"{self.detector_config.mode} mode requires {expected_source} results, "
                f"got {result.source}"
            )
        native = result.detections
        detections = np.zeros((20, 6), dtype=np.float32)
        count = result.count
        detections[:count, 0] = native[:count, 4]
        detections[:count, 1] = native[:count, 5]
        detections[:count, 2:6] = native[:count, 0:4]
        return np.ascontiguousarray(detections, dtype=np.float32)

    def close(self):
        """Close explicitly owned clients; Frigate v0.18.3 relies on process exit."""
        self.client.close()
