// SPDX-License-Identifier: MIT
// CP3A rev220 capture-only NNAPI client: one cold prepare, never an execution.
#include <android/NeuralNetworks.h>
#include <stdint.h>
#include <unistd.h>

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

int main(void)
{
	static const char prepare_message[] = "REV220 CLIENT: one cold prepare\n";
	static const char return_message[] = "REV220 CLIENT: prepare returned\n";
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
	      "REV220 FAIL: getDeviceCount\n", 65);
	if (count > 64)
		FAIL("REV220 FAIL: excessive device count\n", 66);
	for (i = 0; i < count; i++) {
		ANeuralNetworksDevice *device = NULL;
		const char *name = NULL;
		int32_t type = -1;

		CHECK(ANeuralNetworks_getDevice(i, &device),
		      "REV220 FAIL: getDevice\n", 67);
		if (!device)
			FAIL("REV220 FAIL: null device\n", 68);
		CHECK(ANeuralNetworksDevice_getName(device, &name),
		      "REV220 FAIL: device name\n", 69);
		CHECK(ANeuralNetworksDevice_getType(device, &type),
		      "REV220 FAIL: device type\n", 70);
		if (type == ANEURALNETWORKS_DEVICE_ACCELERATOR &&
		    same_name(name, "google-edgetpu")) {
			if (selected)
				FAIL("REV220 FAIL: duplicate google-edgetpu accelerator\n",
				     71);
			selected = device;
		}
	}
	if (!selected)
		FAIL("REV220 FAIL: google-edgetpu accelerator absent\n", 72);

	CHECK(ANeuralNetworksModel_create(&model),
	      "REV220 FAIL: model create\n", 73);
	if (!model)
		FAIL("REV220 FAIL: null model\n", 74);
	CHECK(ANeuralNetworksModel_addOperand(model, &input_type),
	      "REV220 FAIL: input operand\n", 75);
	CHECK(ANeuralNetworksModel_addOperand(model, &weight_type),
	      "REV220 FAIL: weight operand\n", 76);
	CHECK(ANeuralNetworksModel_addOperand(model, &bias_type),
	      "REV220 FAIL: bias operand\n", 77);
	CHECK(ANeuralNetworksModel_addOperand(model, &activation_type),
	      "REV220 FAIL: activation operand\n", 78);
	CHECK(ANeuralNetworksModel_addOperand(model, &output_type),
	      "REV220 FAIL: output operand\n", 79);
	CHECK(ANeuralNetworksModel_setOperandValue(model, 1, weights,
						 sizeof(weights)),
	      "REV220 FAIL: weight value\n", 80);
	CHECK(ANeuralNetworksModel_setOperandValue(model, 2, &bias, sizeof(bias)),
	      "REV220 FAIL: bias value\n", 81);
	CHECK(ANeuralNetworksModel_setOperandValue(model, 3, &activation,
						 sizeof(activation)),
	      "REV220 FAIL: activation value\n", 82);
	CHECK(ANeuralNetworksModel_addOperation(model,
					      ANEURALNETWORKS_FULLY_CONNECTED,
					      4, operation_inputs, 1,
					      operation_outputs),
	      "REV220 FAIL: fully connected operation\n", 83);
	CHECK(ANeuralNetworksModel_identifyInputsAndOutputs(model, 1, model_inputs,
							 1, model_outputs),
	      "REV220 FAIL: model inputs/outputs\n", 84);
	CHECK(ANeuralNetworksModel_finish(model),
	      "REV220 FAIL: model finish\n", 85);

	device_list[0] = selected;
	CHECK(ANeuralNetworksCompilation_createForDevices(model, device_list, 1,
							&compilation),
	      "REV220 FAIL: createForDevices\n", 86);
	if (!compilation)
		FAIL("REV220 FAIL: null compilation\n", 87);
	CHECK(ANeuralNetworksCompilation_setPreference(
		      compilation, ANEURALNETWORKS_PREFER_LOW_POWER),
	      "REV220 FAIL: preference\n", 88);
	note(prepare_message, sizeof(prepare_message) - 1);
	rc = ANeuralNetworksCompilation_finish(compilation);
	note(return_message, sizeof(return_message) - 1);

	/* No destructors, cache recovery, second prepare, or execution follows. */
	_exit(rc == ANEURALNETWORKS_NO_ERROR ? 0 : 89);
}
