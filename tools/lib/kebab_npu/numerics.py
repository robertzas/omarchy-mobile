# SPDX-License-Identifier: MIT
"""Native CPU fixtures and strict float32 output validation for QNN HTA."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path


class NumericalError(ValueError):
    """Native output is absent, malformed, or outside the declared budget."""


def load_fixture(path: Path) -> dict:
    fixture = json.loads(path.read_text())
    if fixture.get("schema") != 1 or fixture.get("kind") != "conv1x1":
        raise NumericalError("not a schema-1 conv1x1 fixture")
    if fixture.get("layout") != "NCHW" or fixture.get("dtype") != "float32":
        raise NumericalError("fixture requires an NCHW ONNX float32 graph")
    if fixture.get("native_layout") != "NHWC":
        raise NumericalError("fixture must declare QAIRT's native NHWC layout")
    return fixture


def nchw_to_nhwc(values, shape) -> list[float]:
    """Permute one ONNX NCHW tensor to QAIRT's native dense layout."""
    if len(shape) != 4:
        raise NumericalError("NCHW-to-NHWC conversion requires a rank-four tensor")
    n_count, channels, height, width = shape
    if len(values) != math.prod(shape):
        raise NumericalError("tensor data does not match its NCHW shape")
    output = []
    for n in range(n_count):
        for y in range(height):
            for x in range(width):
                for channel in range(channels):
                    output.append(values[((n * channels + channel) * height + y) * width + x])
    return output


def evaluate_conv1x1(fixture: dict) -> list[float]:
    """Evaluate the fixture directly; no third-party runtime or QNN code."""
    input_shape = fixture["input_shape"]
    weight_shape = fixture["weight_shape"]
    if len(input_shape) != 4 or len(weight_shape) != 4:
        raise NumericalError("conv1x1 input and weights must be rank four")
    n_count, in_channels, height, width = input_shape
    out_channels, weight_channels, kernel_h, kernel_w = weight_shape
    if n_count != 1 or in_channels != weight_channels or (kernel_h, kernel_w) != (1, 1):
        raise NumericalError("fixture is not a batch-one 1x1 convolution")
    inputs = fixture["input"]
    weights = fixture["weights"]
    bias = fixture["bias"]
    if len(inputs) != math.prod(input_shape):
        raise NumericalError("input data does not match input_shape")
    if len(weights) != math.prod(weight_shape) or len(bias) != out_channels:
        raise NumericalError("weight/bias data does not match weight_shape")
    expected_shape = [1, out_channels, height, width]
    if fixture.get("output_shape") != expected_shape:
        raise NumericalError("fixture output_shape is inconsistent")
    plane = height * width
    output = []
    for out_channel in range(out_channels):
        for y in range(height):
            for x in range(width):
                value = float(bias[out_channel])
                for in_channel in range(in_channels):
                    input_index = in_channel * plane + y * width + x
                    weight_index = out_channel * in_channels + in_channel
                    value += inputs[input_index] * weights[weight_index]
                output.append(value)
    expected = fixture.get("expected")
    if len(expected) != len(output):
        raise NumericalError("fixture expected output has the wrong length")
    for index, (actual, wanted) in enumerate(zip(output, expected)):
        if not math.isclose(actual, wanted, rel_tol=1e-12, abs_tol=1e-12):
            raise NumericalError(f"fixture is wrong at output {index}: {actual} != {wanted}")
    return output


def as_float32(values) -> list[float]:
    return [struct.unpack("<f", struct.pack("<f", value))[0] for value in values]


def float32_bytes(values) -> bytes:
    return b"".join(struct.pack("<f", value) for value in values)


def read_float32(path: Path, expected_count: int | None = None) -> list[float]:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise NumericalError(f"cannot read native output {path}: {error}") from error
    if not data or len(data) % 4:
        raise NumericalError("native output is empty or not a whole float32 tensor")
    if expected_count is not None and len(data) != expected_count * 4:
        raise NumericalError(
            f"native output has {len(data) // 4} values; expected {expected_count}"
        )
    values = [value[0] for value in struct.iter_unpack("<f", data)]
    if any(not math.isfinite(value) for value in values):
        raise NumericalError("native output contains NaN or infinity")
    return values


def correlation(expected: list[float], actual: list[float]) -> float:
    mean_expected = math.fsum(expected) / len(expected)
    mean_actual = math.fsum(actual) / len(actual)
    expected_variance = math.fsum((value - mean_expected) ** 2 for value in expected)
    actual_variance = math.fsum((value - mean_actual) ** 2 for value in actual)
    if expected_variance == 0 or actual_variance == 0:
        if all(a == b for a, b in zip(expected, actual)):
            return 1.0
        raise NumericalError("correlation is undefined for a differing constant tensor")
    covariance = math.fsum(
        (a - mean_expected) * (b - mean_actual)
        for a, b in zip(expected, actual)
    )
    return covariance / math.sqrt(expected_variance * actual_variance)


def compare(expected: list[float], actual: list[float], tolerance: dict) -> dict:
    if len(expected) != len(actual) or not expected:
        raise NumericalError("native output tensor lengths differ or are empty")
    if any(not math.isfinite(value) for value in (*expected, *actual)):
        raise NumericalError("comparison input contains NaN or infinity")
    try:
        raw_tolerances = [tolerance[key] for key in ("absolute", "relative", "correlation")]
        if any(isinstance(value, bool) for value in raw_tolerances):
            raise NumericalError("invalid numerical tolerance")
        absolute, relative, minimum_correlation = (float(value) for value in raw_tolerances)
    except (KeyError, TypeError, ValueError) as error:
        raise NumericalError("invalid numerical tolerance") from error
    if (not all(math.isfinite(value) for value in (absolute, relative, minimum_correlation))
            or absolute < 0 or relative < 0 or not 0 <= minimum_correlation <= 1):
        raise NumericalError("invalid numerical tolerance")
    max_absolute = 0.0
    worst_index = -1
    for index, (wanted, measured) in enumerate(zip(expected, actual)):
        error = abs(wanted - measured)
        if error > max_absolute:
            max_absolute = error
            worst_index = index
        if error > absolute + relative * abs(wanted):
            raise NumericalError(
                f"output {index}: got {measured}, expected {wanted}, "
                f"absolute error {error} exceeds {absolute + relative * abs(wanted)}"
            )
    try:
        measured_correlation = correlation(expected, actual)
    except NumericalError:
        if minimum_correlation > 0:
            raise
        measured_correlation = None
    if measured_correlation is not None and not math.isfinite(measured_correlation):
        raise NumericalError("correlation is not finite")
    if measured_correlation is not None and measured_correlation < minimum_correlation:
        raise NumericalError(
            f"correlation {measured_correlation:.9f} is below {minimum_correlation:.9f}"
        )
    return {
        "count": len(expected),
        "max_absolute_error": max_absolute,
        "worst_index": worst_index,
        "correlation": measured_correlation,
    }


def compare_fixture(fixture_path: Path, output_path: Path) -> dict[str, float]:
    fixture = load_fixture(fixture_path)
    expected = as_float32(nchw_to_nhwc(evaluate_conv1x1(fixture), fixture["output_shape"]))
    actual = read_float32(output_path, len(expected))
    return compare(expected, actual, fixture["tolerance"])


def read_native(path: Path, dtype: str, expected_count: int | None = None):
    if dtype == "float32":
        return read_float32(path, expected_count)
    if dtype != "uint8":
        raise NumericalError(f"unsupported native output dtype {dtype!r}")
    try:
        data = path.read_bytes()
    except OSError as error:
        raise NumericalError(f"cannot read native output {path}: {error}") from error
    if not data or (expected_count is not None and len(data) != expected_count):
        raise NumericalError("native uint8 output is empty or has the wrong tensor size")
    return list(data)


def compare_native(expected_path: Path, actual_path: Path, dtype: str,
                   tolerance: dict) -> dict[str, float]:
    expected = read_native(expected_path, dtype)
    actual = read_native(actual_path, dtype, len(expected))
    return compare(expected, actual, tolerance)


def compare_tensors(expected_path: Path, actual_path: Path, tolerance: dict,
                    dtype="float32") -> dict[str, float]:
    return compare_native(expected_path, actual_path, dtype, tolerance)


def write_fixture_tensors(fixture_path: Path, input_path: Path, output_path: Path) -> None:
    """Write private native input and independently computed CPU reference."""
    fixture = load_fixture(fixture_path)
    expected = evaluate_conv1x1(fixture)
    input_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.write_bytes(float32_bytes(nchw_to_nhwc(fixture["input"], fixture["input_shape"])))
    output_path.write_bytes(float32_bytes(nchw_to_nhwc(expected, fixture["output_shape"])))
