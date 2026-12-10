// SPDX-License-Identifier: MIT
// Conditional post-DGD0 CP3A scalar client: one cold prepare, one sync execution.
//
// This is a separately named implementation, not part of the rev220 capture.
// Building it is not execution authorization. A future reviewed runner must not
// enter execute_once() until its populated, byte-correlated DGD0 capture, one
// public RegisterGraphByBuffer, preparation/completion identities, and every
// direct-HAL execution gate in post-dgd0-execution-design.txt have passed. The
// current capture has none of those execution gates and cannot launch this file.
#include <android/NeuralNetworks.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <unistd.h>

#if defined(TPU_CP3A_CAPTURE_ONLY)
#error "The scalar execution client cannot be built as the capture-only client"
#endif
#if !defined(TPU_CP3A_SCALAR_EXECUTION_CLIENT) || \
	TPU_CP3A_SCALAR_EXECUTION_CLIENT != 1
#error "Define TPU_CP3A_SCALAR_EXECUTION_CLIENT=1 for this separate client"
#endif

#if defined(TPU_CP3A_OFFLINE_TEST)
#if TPU_CP3A_OFFLINE_TEST != 1 || !defined(TPU_CP3A_TEST_OUTPUT_PATH)
#error "Offline tests require exactly one explicit test output path"
#endif
#define OUTPUT_PATH TPU_CP3A_TEST_OUTPUT_PATH
#else
#ifdef TPU_CP3A_TEST_OUTPUT_PATH
#error "The production output path cannot be overridden"
#endif
#define OUTPUT_PATH "/data/local/tmp/tpu-output.bin"
#endif

#define EXPECTED_OUTPUT ((uint8_t)6)

static void note(const char *message, size_t length)
{
	const char *p = message;

	while (length) {
		ssize_t written = write(STDERR_FILENO, p, length);
		if (written <= 0)
			return;
		p += written;
		length -= (size_t)written;
	}
}

static _Noreturn void fail(const char *message, size_t length, int status)
{
	note(message, length);
	_exit(status);
}

#define FAIL(message, status) fail((message), sizeof(message) - 1, (status))
#define CHECK(call, message, status) do { \
	if ((call) != ANEURALNETWORKS_NO_ERROR) \
		FAIL((message), (status)); \
} while (0)

static int same_name(const char *left, const char *right)
{
	size_t i = 0;

	if (!left)
		return 0;
	while (left[i] && left[i] == right[i])
		i++;
	return left[i] == right[i];
}

/* The only execution entry point, and the future debugger-gate handoff. */
static _Noreturn void execute_once(ANeuralNetworksCompilation *compilation)
{
	static const char execute_message[] =
		"CP3A SCALAR CLIENT: one direct synchronous execution\n";
	static const char verified_message[] =
		"CP3A SCALAR CLIENT: compute returned; raw output is 6\n";
	static const uint8_t input[] = { 37, 0, 0, 1 };
	ANeuralNetworksExecution *execution = NULL;
	uint8_t output = 0xa5;
	int fd;
	int rc;

	note(execute_message, sizeof(execute_message) - 1);
	CHECK(ANeuralNetworksExecution_create(compilation, &execution),
	      "CP3A SCALAR FAIL: execution create\n", 90);
	if (!execution)
		FAIL("CP3A SCALAR FAIL: null execution\n", 91);
	CHECK(ANeuralNetworksExecution_setInput(execution, 0, NULL, input,
					      sizeof(input)),
	      "CP3A SCALAR FAIL: execution input\n", 92);
	CHECK(ANeuralNetworksExecution_setOutput(execution, 0, NULL, &output,
					       sizeof(output)),
	      "CP3A SCALAR FAIL: execution output\n", 93);
	rc = ANeuralNetworksExecution_compute(execution);
	if (rc != ANEURALNETWORKS_NO_ERROR)
		FAIL("CP3A SCALAR FAIL: synchronous compute\n", 94);
	if (output != EXPECTED_OUTPUT)
		FAIL("CP3A SCALAR FAIL: raw output is not 6\n", 95);

	/* O_EXCL also rejects a pre-existing symlink. Never replace an artifact. */
	fd = open(OUTPUT_PATH, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
	if (fd < 0)
		FAIL("CP3A SCALAR FAIL: exclusive output create\n", 96);
	if (write(fd, &output, sizeof(output)) != (ssize_t)sizeof(output)) {
		close(fd);
		FAIL("CP3A SCALAR FAIL: one-byte output write\n", 97);
	}
	if (close(fd) != 0)
		FAIL("CP3A SCALAR FAIL: output close\n", 98);
	note(verified_message, sizeof(verified_message) - 1);

	/* No NNAPI destructor, retry, cache, fence, or second execution follows. */
	_exit(0);
}

int main(void)
{
	static const char prepare_message[] =
		"CP3A SCALAR CLIENT: one cold prepare\n";
	static const char return_message[] =
		"CP3A SCALAR CLIENT: prepare returned\n";
	ANeuralNetworksDevice *selected = NULL;
	ANeuralNetworksModel *model = NULL;
	ANeuralNetworksCompilation *compilation = NULL;
	uint32_t input_dimensions[] = { 1, 4 };
	uint32_t weight_dimensions[] = { 1, 4 };
	uint32_t bias_dimensions[] = { 1 };
	uint32_t output_dimensions[] = { 1, 1 };
	ANeuralNetworksOperandType input_type = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 2,
		.dimensions = input_dimensions,
		.scale = 1.0f / 128.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType weight_type = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 2,
		.dimensions = weight_dimensions,
		.scale = 0.01f,
		.zeroPoint = 128,
	};
	ANeuralNetworksOperandType bias_type = {
		.type = ANEURALNETWORKS_TENSOR_INT32,
		.dimensionCount = 1,
		.dimensions = bias_dimensions,
		.scale = 1.0f / 12800.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType activation_type = {
		.type = ANEURALNETWORKS_INT32,
		.dimensionCount = 0,
		.dimensions = NULL,
		.scale = 0.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType output_type = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 2,
		.dimensions = output_dimensions,
		.scale = 1.0f / 128.0f,
		.zeroPoint = 0,
	};
	const uint8_t weights[] = { 144, 120, 132, 136 };
	const int32_t bias = 0;
	const int32_t activation = ANEURALNETWORKS_FUSED_NONE;
	const uint32_t operation_inputs[] = { 0, 1, 2, 3 };
	const uint32_t operation_outputs[] = { 4 };
	const uint32_t model_inputs[] = { 0 };
	const uint32_t model_outputs[] = { 4 };
	const ANeuralNetworksDevice *device_list[1];
	uint32_t count = 0;
	uint32_t i;
	int rc;

	CHECK(ANeuralNetworks_getDeviceCount(&count),
	      "CP3A SCALAR FAIL: getDeviceCount\n", 65);
	if (count > 64)
		FAIL("CP3A SCALAR FAIL: excessive device count\n", 66);
	for (i = 0; i < count; i++) {
		ANeuralNetworksDevice *device = NULL;
		const char *name = NULL;
		int32_t type = -1;

		CHECK(ANeuralNetworks_getDevice(i, &device),
		      "CP3A SCALAR FAIL: getDevice\n", 67);
		if (!device)
			FAIL("CP3A SCALAR FAIL: null device\n", 68);
		CHECK(ANeuralNetworksDevice_getName(device, &name),
		      "CP3A SCALAR FAIL: device name\n", 69);
		CHECK(ANeuralNetworksDevice_getType(device, &type),
		      "CP3A SCALAR FAIL: device type\n", 70);
		if (type == ANEURALNETWORKS_DEVICE_ACCELERATOR &&
		    same_name(name, "google-edgetpu")) {
			if (selected)
				FAIL("CP3A SCALAR FAIL: duplicate google-edgetpu accelerator\n",
				     71);
			selected = device;
		}
	}
	if (!selected)
		FAIL("CP3A SCALAR FAIL: google-edgetpu accelerator absent\n", 72);

	CHECK(ANeuralNetworksModel_create(&model),
	      "CP3A SCALAR FAIL: model create\n", 73);
	if (!model)
		FAIL("CP3A SCALAR FAIL: null model\n", 74);
	CHECK(ANeuralNetworksModel_addOperand(model, &input_type),
	      "CP3A SCALAR FAIL: input operand\n", 75);
	CHECK(ANeuralNetworksModel_addOperand(model, &weight_type),
	      "CP3A SCALAR FAIL: weight operand\n", 76);
	CHECK(ANeuralNetworksModel_addOperand(model, &bias_type),
	      "CP3A SCALAR FAIL: bias operand\n", 77);
	CHECK(ANeuralNetworksModel_addOperand(model, &activation_type),
	      "CP3A SCALAR FAIL: activation operand\n", 78);
	CHECK(ANeuralNetworksModel_addOperand(model, &output_type),
	      "CP3A SCALAR FAIL: output operand\n", 79);
	CHECK(ANeuralNetworksModel_setOperandValue(model, 1, weights,
						 sizeof(weights)),
	      "CP3A SCALAR FAIL: weight value\n", 80);
	CHECK(ANeuralNetworksModel_setOperandValue(model, 2, &bias, sizeof(bias)),
	      "CP3A SCALAR FAIL: bias value\n", 81);
	CHECK(ANeuralNetworksModel_setOperandValue(model, 3, &activation,
						 sizeof(activation)),
	      "CP3A SCALAR FAIL: activation value\n", 82);
	CHECK(ANeuralNetworksModel_addOperation(model,
					      ANEURALNETWORKS_FULLY_CONNECTED,
					      4, operation_inputs, 1,
					      operation_outputs),
	      "CP3A SCALAR FAIL: fully connected operation\n", 83);
	CHECK(ANeuralNetworksModel_identifyInputsAndOutputs(model, 1, model_inputs,
							 1, model_outputs),
	      "CP3A SCALAR FAIL: model inputs/outputs\n", 84);
	CHECK(ANeuralNetworksModel_finish(model),
	      "CP3A SCALAR FAIL: model finish\n", 85);

	device_list[0] = selected;
	CHECK(ANeuralNetworksCompilation_createForDevices(model, device_list, 1,
							&compilation),
	      "CP3A SCALAR FAIL: createForDevices\n", 86);
	if (!compilation)
		FAIL("CP3A SCALAR FAIL: null compilation\n", 87);
	CHECK(ANeuralNetworksCompilation_setPreference(
		      compilation, ANEURALNETWORKS_PREFER_LOW_POWER),
	      "CP3A SCALAR FAIL: preference\n", 88);
	note(prepare_message, sizeof(prepare_message) - 1);
	rc = ANeuralNetworksCompilation_finish(compilation);
	note(return_message, sizeof(return_message) - 1);
	if (rc != ANEURALNETWORKS_NO_ERROR)
		_exit(89);

	execute_once(compilation);
}
