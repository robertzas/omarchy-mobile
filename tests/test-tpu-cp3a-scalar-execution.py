#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline-only NNAPI mock tests for the conditional CP3A scalar client.

No phone, Android runtime, TPU, DGD0, registration, or hardware execution is
used. A host build of the real client runs against a generated API mock so the
model, call sequence, arithmetic, and fail-closed negative controls are testable.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "tools/tpu-cp3a-scalar-execution.c"
CAPTURE_CLIENT = ROOT / "tools/tpu-cp3a-nnapi.c"
CAPTURE_RUNNER = ROOT / "tools/tpu-cp3a-run.sh"
TEST_OUT = Path(os.environ.get(
    "TPU_CP3A_TEST_OUT", ROOT / "out/tpu-cp3a-scalar-execution-tests"))
INPUT_SHA256 = "61f13a35f56cf692efa90ee0a001d89369f10c78104f62265d9763ac552314df"
OUTPUT_SHA256 = "67586e98fad27da0b9968bc039a1ef34c939b9b8e523a8bef89d478608c5ecf6"

HEADER = r"""// Generated offline test double; not an Android or hardware interface.
#ifndef TPU_CP3A_SCALAR_MOCK_NNAPI_H
#define TPU_CP3A_SCALAR_MOCK_NNAPI_H
#include <stddef.h>
#include <stdint.h>

typedef struct ANeuralNetworksDevice ANeuralNetworksDevice;
typedef struct ANeuralNetworksModel ANeuralNetworksModel;
typedef struct ANeuralNetworksCompilation ANeuralNetworksCompilation;
typedef struct ANeuralNetworksExecution ANeuralNetworksExecution;
typedef struct {
	int32_t type;
	uint32_t dimensionCount;
	const uint32_t *dimensions;
	float scale;
	int32_t zeroPoint;
} ANeuralNetworksOperandType;

enum {
	ANEURALNETWORKS_NO_ERROR = 0,
	ANEURALNETWORKS_INT32 = 1,
	ANEURALNETWORKS_TENSOR_INT32 = 4,
	ANEURALNETWORKS_TENSOR_QUANT8_ASYMM = 5,
	ANEURALNETWORKS_FULLY_CONNECTED = 9,
	ANEURALNETWORKS_FUSED_NONE = 0,
	ANEURALNETWORKS_PREFER_LOW_POWER = 0,
	ANEURALNETWORKS_DEVICE_ACCELERATOR = 4,
};

int ANeuralNetworks_getDeviceCount(uint32_t *count);
int ANeuralNetworks_getDevice(uint32_t index, ANeuralNetworksDevice **device);
int ANeuralNetworksDevice_getName(const ANeuralNetworksDevice *device,
				 const char **name);
int ANeuralNetworksDevice_getType(const ANeuralNetworksDevice *device,
				 int32_t *type);
int ANeuralNetworksModel_create(ANeuralNetworksModel **model);
int ANeuralNetworksModel_addOperand(ANeuralNetworksModel *model,
				   const ANeuralNetworksOperandType *type);
int ANeuralNetworksModel_setOperandValue(ANeuralNetworksModel *model,
					uint32_t index, const void *buffer,
					size_t length);
int ANeuralNetworksModel_addOperation(ANeuralNetworksModel *model, int32_t type,
				     uint32_t inputCount, const uint32_t *inputs,
				     uint32_t outputCount, const uint32_t *outputs);
int ANeuralNetworksModel_identifyInputsAndOutputs(ANeuralNetworksModel *model,
						 uint32_t inputCount,
						 const uint32_t *inputs,
						 uint32_t outputCount,
						 const uint32_t *outputs);
int ANeuralNetworksModel_finish(ANeuralNetworksModel *model);
int ANeuralNetworksCompilation_createForDevices(
	ANeuralNetworksModel *model, const ANeuralNetworksDevice *const *devices,
	uint32_t count, ANeuralNetworksCompilation **compilation);
int ANeuralNetworksCompilation_setPreference(
	ANeuralNetworksCompilation *compilation, int32_t preference);
int ANeuralNetworksCompilation_finish(ANeuralNetworksCompilation *compilation);
int ANeuralNetworksExecution_create(ANeuralNetworksCompilation *compilation,
				   ANeuralNetworksExecution **execution);
int ANeuralNetworksExecution_setInput(ANeuralNetworksExecution *execution,
				     int32_t index,
				     const ANeuralNetworksOperandType *type,
				     const void *buffer, size_t length);
int ANeuralNetworksExecution_setOutput(ANeuralNetworksExecution *execution,
				      int32_t index,
				      const ANeuralNetworksOperandType *type,
				      void *buffer, size_t length);
int ANeuralNetworksExecution_compute(ANeuralNetworksExecution *execution);
#endif
"""

MOCK = r"""// Generated offline test double. Every NNAPI call is recorded as JSONL.
#include <android/NeuralNetworks.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

struct ANeuralNetworksDevice { const char *name; int32_t type; };
struct ANeuralNetworksModel { uint32_t operands; };
struct ANeuralNetworksCompilation { int unused; };
struct ANeuralNetworksExecution { int unused; };

static struct ANeuralNetworksDevice devices[] = {
	{ "nnapi-reference", 1 },
	{ "other-accelerator", 4 },
	{ "google-edgetpu", 4 },
	{ "google-edgetpu", 4 },
};
static struct ANeuralNetworksModel model_singleton;
static struct ANeuralNetworksCompilation compilation_singleton;
static struct ANeuralNetworksExecution execution_singleton;
static uint8_t weights[4];
static int32_t bias;
static uint8_t input[4];
static uint8_t *output;

static const char *scenario(void)
{
	const char *value = getenv("TPU_CP3A_MOCK_SCENARIO");
	return value ? value : "normal";
}

static int scenario_is(const char *value)
{
	return strcmp(scenario(), value) == 0;
}

static void trace(const char *format, ...)
{
	const char *path = getenv("TPU_CP3A_MOCK_TRACE");
	FILE *stream;
	va_list arguments;

	if (!path)
		_exit(120);
	stream = fopen(path, "a");
	if (!stream)
		_exit(121);
	va_start(arguments, format);
	if (vfprintf(stream, format, arguments) < 0)
		_exit(122);
	va_end(arguments);
	if (fputc('\n', stream) == EOF || fclose(stream) != 0)
		_exit(123);
}

/* JSON byte arrays without depending on a library or locale-specific numbers. */
static void trace_bytes(const char *event, uint32_t index,
			const uint8_t *values, size_t length)
{
	const char *path = getenv("TPU_CP3A_MOCK_TRACE");
	FILE *stream;
	size_t i;

	if (!path)
		_exit(120);
	stream = fopen(path, "a");
	if (!stream)
		_exit(121);
	fprintf(stream, "{\"event\":\"%s\",\"index\":%u,\"bytes\":[",
		event, index);
	for (i = 0; i < length; i++)
		fprintf(stream, "%s%u", i ? "," : "", values[i]);
	fputs("]}\n", stream);
	if (fclose(stream) != 0)
		_exit(123);
}

int ANeuralNetworks_getDeviceCount(uint32_t *count)
{
	trace("{\"event\":\"getDeviceCount\"}");
	if (scenario_is("get_device_count_error"))
		return 1;
	if (scenario_is("excessive_devices")) {
		*count = 65;
		return 0;
	}
	if (scenario_is("missing_device") || scenario_is("cpu_named_google"))
		*count = 2;
	else if (scenario_is("duplicate_device"))
		*count = 4;
	else
		*count = 3;
	return 0;
}

int ANeuralNetworks_getDevice(uint32_t index, ANeuralNetworksDevice **device)
{
	trace("{\"event\":\"getDevice\",\"index\":%u}", index);
	if (scenario_is("null_device") && index == 0) {
		*device = NULL;
		return 0;
	}
	if (scenario_is("cpu_named_google") && index == 1) {
		static struct ANeuralNetworksDevice cpu_google =
			{ "google-edgetpu", 1 };
		*device = &cpu_google;
		return 0;
	}
	*device = &devices[index];
	return 0;
}

int ANeuralNetworksDevice_getName(const ANeuralNetworksDevice *device,
				 const char **name)
{
	*name = device->name;
	trace("{\"event\":\"getName\",\"name\":\"%s\"}", device->name);
	return 0;
}

int ANeuralNetworksDevice_getType(const ANeuralNetworksDevice *device,
				 int32_t *type)
{
	*type = device->type;
	trace("{\"event\":\"getType\",\"name\":\"%s\",\"type\":%d}",
	      device->name, device->type);
	return 0;
}

int ANeuralNetworksModel_create(ANeuralNetworksModel **model)
{
	trace("{\"event\":\"model_create\"}");
	if (scenario_is("model_create_error"))
		return 1;
	if (scenario_is("null_model")) {
		*model = NULL;
		return 0;
	}
	model_singleton.operands = 0;
	*model = &model_singleton;
	return 0;
}

int ANeuralNetworksModel_addOperand(ANeuralNetworksModel *model,
				   const ANeuralNetworksOperandType *type)
{
	const char *path = getenv("TPU_CP3A_MOCK_TRACE");
	FILE *stream;
	uint32_t i;

	if (!path)
		_exit(120);
	stream = fopen(path, "a");
	if (!stream)
		_exit(121);
	fprintf(stream,
		"{\"event\":\"addOperand\",\"index\":%u,\"type\":%d,"
		"\"scale\":%.9g,\"zeroPoint\":%d,\"dimensions\":[",
		model->operands, type->type, (double)type->scale, type->zeroPoint);
	for (i = 0; i < type->dimensionCount; i++)
		fprintf(stream, "%s%u", i ? "," : "", type->dimensions[i]);
	fputs("]}\n", stream);
	if (fclose(stream) != 0)
		_exit(123);
	model->operands++;
	return 0;
}

int ANeuralNetworksModel_setOperandValue(ANeuralNetworksModel *model,
					uint32_t index, const void *buffer,
					size_t length)
{
	(void)model;
	trace_bytes("setOperandValue", index, buffer, length);
	if (index == 1 && length == sizeof(weights))
		memcpy(weights, buffer, sizeof(weights));
	if (index == 2 && length == sizeof(bias))
		memcpy(&bias, buffer, sizeof(bias));
	return 0;
}

int ANeuralNetworksModel_addOperation(ANeuralNetworksModel *model, int32_t type,
				     uint32_t inputCount, const uint32_t *inputs,
				     uint32_t outputCount, const uint32_t *outputs)
{
	(void)model;
	trace("{\"event\":\"addOperation\",\"type\":%d,"
	      "\"inputs\":[%u,%u,%u,%u],\"inputCount\":%u,"
	      "\"outputs\":[%u],\"outputCount\":%u}",
	      type, inputs[0], inputs[1], inputs[2], inputs[3], inputCount,
	      outputs[0], outputCount);
	return 0;
}

int ANeuralNetworksModel_identifyInputsAndOutputs(ANeuralNetworksModel *model,
						 uint32_t inputCount,
						 const uint32_t *inputs,
						 uint32_t outputCount,
						 const uint32_t *outputs)
{
	(void)model;
	trace("{\"event\":\"identify\",\"inputs\":[%u],\"outputs\":[%u],"
	      "\"inputCount\":%u,\"outputCount\":%u}",
	      inputs[0], outputs[0], inputCount, outputCount);
	return 0;
}

int ANeuralNetworksModel_finish(ANeuralNetworksModel *model)
{
	(void)model;
	trace("{\"event\":\"model_finish\"}");
	return 0;
}

int ANeuralNetworksCompilation_createForDevices(
	ANeuralNetworksModel *model, const ANeuralNetworksDevice *const *device_list,
	uint32_t count, ANeuralNetworksCompilation **compilation)
{
	(void)model;
	trace("{\"event\":\"createForDevices\",\"count\":%u,"
	      "\"devices\":[\"%s\"]}", count,
	      count == 1 ? device_list[0]->name : "invalid-count");
	if (scenario_is("compilation_create_error"))
		return 1;
	if (scenario_is("null_compilation")) {
		*compilation = NULL;
		return 0;
	}
	*compilation = &compilation_singleton;
	return 0;
}

int ANeuralNetworksCompilation_setPreference(
	ANeuralNetworksCompilation *compilation, int32_t preference)
{
	(void)compilation;
	trace("{\"event\":\"setPreference\",\"preference\":%d}", preference);
	return 0;
}

int ANeuralNetworksCompilation_finish(ANeuralNetworksCompilation *compilation)
{
	(void)compilation;
	trace("{\"event\":\"compilation_finish\"}");
	return scenario_is("compilation_finish_error") ? 1 : 0;
}

int ANeuralNetworksExecution_create(ANeuralNetworksCompilation *compilation,
				   ANeuralNetworksExecution **execution)
{
	(void)compilation;
	trace("{\"event\":\"execution_create\"}");
	if (scenario_is("execution_create_error"))
		return 1;
	if (scenario_is("null_execution")) {
		*execution = NULL;
		return 0;
	}
	*execution = &execution_singleton;
	return 0;
}

int ANeuralNetworksExecution_setInput(ANeuralNetworksExecution *execution,
				     int32_t index,
				     const ANeuralNetworksOperandType *type,
				     const void *buffer, size_t length)
{
	(void)execution;
	trace_bytes("setInput", (uint32_t)index, buffer, length);
	if (type || length != sizeof(input))
		return 1;
	memcpy(input, buffer, sizeof(input));
	return scenario_is("set_input_error") ? 1 : 0;
}

int ANeuralNetworksExecution_setOutput(ANeuralNetworksExecution *execution,
				      int32_t index,
				      const ANeuralNetworksOperandType *type,
				      void *buffer, size_t length)
{
	(void)execution;
	trace_bytes("setOutput", (uint32_t)index, buffer, length);
	if (type || length != 1)
		return 1;
	output = buffer;
	return scenario_is("set_output_error") ? 1 : 0;
}

int ANeuralNetworksExecution_compute(ANeuralNetworksExecution *execution)
{
	int32_t accumulator = bias;
	const uint8_t *actual_input = input;
	static const uint8_t stale_input[] = { 1, 2, 3, 4 };
	uint32_t i;
	double quantized;

	(void)execution;
	if (scenario_is("stale_input"))
		actual_input = stale_input;
	for (i = 0; i < 4; i++)
		accumulator += (int32_t)actual_input[i] *
			((int32_t)weights[i] - 128);
	quantized = (double)accumulator / 100.0;
	if (quantized < 0.0)
		quantized = 0.0;
	if (quantized > 255.0)
		quantized = 255.0;
	if (output)
		*output = (uint8_t)(quantized + 0.5);
	if (scenario_is("wrong_output_zero"))
		*output = 0;
	if (scenario_is("wrong_output_seven"))
		*output = 7;
	trace("{\"event\":\"compute\",\"accumulator\":%d,\"rawOutput\":%u}",
	      accumulator, output ? *output : 256);
	return scenario_is("compute_error") ? 1 : 0;
}
"""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def scalar_oracle(values: bytes) -> tuple[int, Fraction, int]:
    """Independent exact-rational oracle for the reviewed unsigned graph."""
    weights = (144, 120, 132, 136)
    accumulator = sum(value * (weight - 128)
                      for value, weight in zip(values, weights, strict=True))
    real = Fraction(accumulator, 12800)
    quantized = real / Fraction(1, 128)
    return accumulator, real, max(0, min(255, round(quantized)))


class ScalarClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TEST_OUT.mkdir(parents=True, exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(prefix="work-", dir=TEST_OUT)
        cls.work = Path(cls.temporary.name)
        include = cls.work / "include/android"
        include.mkdir(parents=True)
        (include / "NeuralNetworks.h").write_text(HEADER)
        (cls.work / "mock.c").write_text(MOCK)
        cls.output_dir = cls.work / "output"
        cls.output_path = cls.output_dir / "tpu-output.bin"
        cls.binary = cls.work / "tpu-cp3a-scalar-execution-host-mock"
        output_macro = json.dumps(str(cls.output_path))
        command = [
            os.environ.get("CC", "cc"), "-std=c17", "-O1", "-g0",
            "-Wall", "-Wextra", "-Werror", "-D_GNU_SOURCE", "-fPIE", "-pie",
            "-DTPU_CP3A_SCALAR_EXECUTION_CLIENT=1",
            "-DTPU_CP3A_OFFLINE_TEST=1",
            f"-DTPU_CP3A_TEST_OUTPUT_PATH={output_macro}",
            f"-I{cls.work / 'include'}", str(CLIENT), str(cls.work / "mock.c"),
            "-o", str(cls.binary),
        ]
        subprocess.run(command, check=True, cwd=ROOT)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        if self.output_dir.exists() or self.output_dir.is_symlink():
            if self.output_dir.is_symlink():
                self.output_dir.unlink()
            else:
                shutil.rmtree(self.output_dir)
        self.output_dir.mkdir()
        self.trace_path = self.work / f"trace-{self._testMethodName}.jsonl"
        self.trace_path.unlink(missing_ok=True)

    def run_client(self, scenario="normal"):
        environment = os.environ.copy()
        environment.update({
            "TPU_CP3A_MOCK_SCENARIO": scenario,
            "TPU_CP3A_MOCK_TRACE": str(self.trace_path),
        })
        completed = subprocess.run(
            [str(self.binary)], cwd=ROOT, env=environment,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=5, check=False)
        trace = []
        if self.trace_path.exists():
            trace = [json.loads(line) for line in
                     self.trace_path.read_text().splitlines()]
        return completed, trace

    def assert_rejected(self, scenario, status, compute_count=0):
        completed, trace = self.run_client(scenario)
        self.assertEqual(status, completed.returncode, completed.stderr)
        self.assertFalse(self.output_path.exists() or self.output_path.is_symlink())
        self.assertEqual([], list(self.output_dir.iterdir()))
        self.assertEqual(compute_count, self.events(trace, "compute").__len__())
        for forbidden in ("cache", "fenced", "free"):
            self.assertFalse([event for event in trace
                              if forbidden in event["event"].lower()])
        return completed, trace

    @staticmethod
    def events(trace, name):
        return [event for event in trace if event["event"] == name]

    def test_exact_model_api_sequence_and_output(self):
        completed, trace = self.run_client()
        self.assertEqual(0, completed.returncode, completed.stderr)
        expected_operands = [
            {"type": 5, "scale": 1 / 128, "zeroPoint": 0, "dimensions": [1, 4]},
            {"type": 5, "scale": 0.01, "zeroPoint": 128, "dimensions": [1, 4]},
            {"type": 4, "scale": 1 / 12800, "zeroPoint": 0, "dimensions": [1]},
            {"type": 1, "scale": 0, "zeroPoint": 0, "dimensions": []},
            {"type": 5, "scale": 1 / 128, "zeroPoint": 0, "dimensions": [1, 1]},
        ]
        operands = self.events(trace, "addOperand")
        self.assertEqual(list(range(5)), [event["index"] for event in operands])
        for actual, expected in zip(operands, expected_operands, strict=True):
            self.assertEqual(expected["type"], actual["type"])
            self.assertEqual(expected["dimensions"], actual["dimensions"])
            self.assertEqual(expected["zeroPoint"], actual["zeroPoint"])
            self.assertEqual(struct.pack("<f", expected["scale"]),
                             struct.pack("<f", actual["scale"]))
        values = self.events(trace, "setOperandValue")
        self.assertEqual([1, 2, 3], [event["index"] for event in values])
        self.assertEqual([144, 120, 132, 136], values[0]["bytes"])
        self.assertEqual([0, 0, 0, 0], values[1]["bytes"])
        self.assertEqual([0, 0, 0, 0], values[2]["bytes"])
        self.assertEqual([{
            "event": "addOperation", "type": 9,
            "inputs": [0, 1, 2, 3], "inputCount": 4,
            "outputs": [4], "outputCount": 1,
        }], self.events(trace, "addOperation"))
        self.assertEqual([0], self.events(trace, "identify")[0]["inputs"])
        self.assertEqual([4], self.events(trace, "identify")[0]["outputs"])
        creation = self.events(trace, "createForDevices")
        self.assertEqual([{"event": "createForDevices", "count": 1,
                           "devices": ["google-edgetpu"]}], creation)
        self.assertEqual([0], [event["preference"] for event in
                               self.events(trace, "setPreference")])
        for name in ("model_create", "model_finish", "createForDevices",
                     "setPreference", "compilation_finish", "execution_create",
                     "setInput", "setOutput", "compute"):
            self.assertEqual(1, len(self.events(trace, name)), name)
        self.assertEqual([37, 0, 0, 1], self.events(trace, "setInput")[0]["bytes"])
        self.assertEqual([0xa5], self.events(trace, "setOutput")[0]["bytes"])
        self.assertEqual([600], [event["accumulator"] for event in
                                 self.events(trace, "compute")])
        self.assertEqual([6], [event["rawOutput"] for event in
                               self.events(trace, "compute")])
        ordered = [event["event"] for event in trace]
        self.assertLess(ordered.index("compilation_finish"),
                        ordered.index("execution_create"))
        self.assertLess(ordered.index("execution_create"), ordered.index("setInput"))
        self.assertLess(ordered.index("setInput"), ordered.index("setOutput"))
        self.assertLess(ordered.index("setOutput"), ordered.index("compute"))
        self.assertEqual("compute", ordered[-1])
        self.assertEqual([self.output_path], list(self.output_dir.iterdir()))
        mode = self.output_path.lstat().st_mode
        self.assertTrue(stat.S_ISREG(mode))
        self.assertEqual(0o600, stat.S_IMODE(mode))
        data = self.output_path.read_bytes()
        self.assertEqual(b"\x06", data)
        self.assertEqual(OUTPUT_SHA256, sha256(data))

    def test_independent_arithmetic_and_reference_hashes(self):
        input_bytes = bytes((37, 0, 0, 1))
        self.assertEqual(INPUT_SHA256, sha256(input_bytes))
        accumulator, real, output = scalar_oracle(input_bytes)
        self.assertEqual(600, accumulator)
        self.assertEqual(Fraction(3, 64), real)
        self.assertEqual(6, output)
        self.assertEqual(OUTPUT_SHA256, sha256(bytes((output,))))
        old_accumulator, old_real, old_output = scalar_oracle(bytes((1, 2, 3, 4)))
        self.assertEqual(44, old_accumulator)
        self.assertEqual(Fraction(44, 12800), old_real)
        self.assertEqual(0, old_output)
        self.assertNotEqual(6, old_output)

    def test_compile_time_capture_separation(self):
        include = self.work / "include"
        base = [os.environ.get("CC", "cc"), "-std=c17", "-D_GNU_SOURCE",
                "-fsyntax-only", f"-I{include}", str(CLIENT)]
        missing = subprocess.run(base, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, check=False)
        self.assertNotEqual(0, missing.returncode)
        self.assertIn(b"TPU_CP3A_SCALAR_EXECUTION_CLIENT=1", missing.stderr)
        capture = subprocess.run(
            base + ["-DTPU_CP3A_SCALAR_EXECUTION_CLIENT=1",
                    "-DTPU_CP3A_CAPTURE_ONLY=1"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertNotEqual(0, capture.returncode)
        self.assertIn(b"cannot be built as the capture-only client", capture.stderr)

    def test_current_capture_cannot_import_or_launch_execution(self):
        capture = CAPTURE_CLIENT.read_text()
        runner = CAPTURE_RUNNER.read_text()
        for forbidden in ("ANeuralNetworksExecution_", "setCaching",
                          "prepareFromCache", "computeFenced"):
            self.assertNotIn(forbidden, capture)
        self.assertIn("/mnt/bin/tpu-cp3a-nnapi", runner)
        self.assertNotIn("tpu-cp3a-scalar-execution", runner)

    def test_missing_accelerator_has_no_cpu_fallback(self):
        _, trace = self.assert_rejected("missing_device", 72)
        self.assertFalse(self.events(trace, "model_create"))
        self.assertFalse(self.events(trace, "createForDevices"))

    def test_cpu_with_accelerator_name_is_rejected(self):
        _, trace = self.assert_rejected("cpu_named_google", 72)
        self.assertFalse(self.events(trace, "createForDevices"))

    def test_duplicate_accelerator_is_rejected(self):
        self.assert_rejected("duplicate_device", 71)

    def test_excessive_device_count_is_rejected(self):
        self.assert_rejected("excessive_devices", 66)

    def test_null_device_is_rejected(self):
        self.assert_rejected("null_device", 68)

    def test_compilation_create_error_is_not_retried(self):
        _, trace = self.assert_rejected("compilation_create_error", 86)
        self.assertEqual(1, len(self.events(trace, "createForDevices")))

    def test_null_compilation_is_rejected(self):
        self.assert_rejected("null_compilation", 87)

    def test_failed_cold_prepare_cannot_execute(self):
        _, trace = self.assert_rejected("compilation_finish_error", 89)
        self.assertEqual(1, len(self.events(trace, "compilation_finish")))
        self.assertFalse(self.events(trace, "execution_create"))

    def test_execution_create_error_is_not_retried(self):
        _, trace = self.assert_rejected("execution_create_error", 90)
        self.assertEqual(1, len(self.events(trace, "execution_create")))

    def test_null_execution_is_rejected(self):
        self.assert_rejected("null_execution", 91)

    def test_set_input_error_is_not_retried(self):
        _, trace = self.assert_rejected("set_input_error", 92)
        self.assertEqual(1, len(self.events(trace, "setInput")))
        self.assertFalse(self.events(trace, "setOutput"))

    def test_set_output_error_is_not_retried(self):
        _, trace = self.assert_rejected("set_output_error", 93)
        self.assertEqual(1, len(self.events(trace, "setOutput")))
        self.assertFalse(self.events(trace, "compute"))

    def test_compute_error_has_no_retry_or_output(self):
        _, trace = self.assert_rejected("compute_error", 94, compute_count=1)
        self.assertEqual(1, len(self.events(trace, "compute")))

    def test_stale_input_result_zero_is_rejected(self):
        _, trace = self.assert_rejected("stale_input", 95, compute_count=1)
        self.assertEqual([44], [event["accumulator"] for event in
                                self.events(trace, "compute")])
        self.assertEqual([0], [event["rawOutput"] for event in
                               self.events(trace, "compute")])

    def test_wrong_output_zero_is_rejected(self):
        self.assert_rejected("wrong_output_zero", 95, compute_count=1)

    def test_wrong_output_seven_is_rejected(self):
        self.assert_rejected("wrong_output_seven", 95, compute_count=1)

    def test_existing_output_is_never_replaced(self):
        self.output_path.write_bytes(b"keep")
        completed, trace = self.run_client()
        self.assertEqual(96, completed.returncode, completed.stderr)
        self.assertEqual(b"keep", self.output_path.read_bytes())
        self.assertEqual(1, len(self.events(trace, "compute")))
        self.assertEqual([self.output_path], list(self.output_dir.iterdir()))

    def test_symlink_output_is_never_followed(self):
        target = self.work / "symlink-target"
        target.write_bytes(b"keep")
        self.output_path.symlink_to(target)
        completed, trace = self.run_client()
        self.assertEqual(96, completed.returncode, completed.stderr)
        self.assertTrue(self.output_path.is_symlink())
        self.assertEqual(b"keep", target.read_bytes())
        self.assertEqual(1, len(self.events(trace, "compute")))
        self.assertEqual([self.output_path], list(self.output_dir.iterdir()))


def main():
    TEST_OUT.mkdir(parents=True, exist_ok=True)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ScalarClientTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {
        "ok": result.wasSuccessful(),
        "evidence": "offline host NNAPI mock only; no Android, phone, TPU, DGD0, or registration",
        "hardware_execution": False,
        "runtime_go": False,
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "input_sha256": INPUT_SHA256,
        "cpu_output_sha256": OUTPUT_SHA256,
        "client_sha256": sha256(CLIENT.read_bytes()),
        "capture_client_sha256_at_test": sha256(CAPTURE_CLIENT.read_bytes()),
        "capture_runner_sha256_at_test": sha256(CAPTURE_RUNNER.read_bytes()),
    }
    report_path = TEST_OUT / "offline-results.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(f"OFFLINE RESULTS: {report_path}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
