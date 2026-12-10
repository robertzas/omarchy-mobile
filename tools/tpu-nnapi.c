/* SPDX-License-Identifier: MIT */
/*
 * tpu-nnapi: drive the A17 Darwinn NNAPI HAL through the NNAPI runtime.
 *
 * Enumerates the devices the runtime sees, builds a fully-quantized
 * fully-connected model, calls ANeuralNetworksCompilation_finish (the HAL's
 * prepareModel, the setup producer), and tries one execution.
 *
 * Build (laptop, NDK):
 *   CC=/opt/android-sdk/ndk/28.2.13676358/toolchains/llvm/prebuilt/\
 *      linux-x86_64/bin/aarch64-linux-android35-clang
 *   $CC -O2 -Wall -Wextra -Wno-deprecated-declarations \
 *       -o out/tpu-client/tpu-nnapi tools/tpu-nnapi.c -lneuralnetworks -llog
 *
 * Run inside the vendor chroot with the chain up (tools/tpu-exec.py):
 *   TPU_UID=0 TPU_GID=0 PRELOAD="/system/lib64/liblogstderr.so \
 *     /vendor/lib64/libnometrics.so" /root/tpu-exec.py run /root/tpu-nnapi
 */
#include <android/NeuralNetworks.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef NNAPI_CACHE_DIR
#define NNAPI_CACHE_DIR "/data/vendor/hal_neuralnetworks_darwinn"
#endif

static void fail(const char *what, int rc)
{
	fprintf(stderr, "FAIL %s rc=%d\n", what, rc);
	exit(1);
}

int main(void)
{
	ANeuralNetworksDevice *devs[32];
	uint32_t n = 0, i;
	uint32_t input_dims[2] = { 1, 192 }, weight_dims[2] = { 1, 192 };
	uint32_t bias_dims[1] = { 1 }, output_dims[2] = { 1, 1 };
	ANeuralNetworksOperandType qt = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 2,
		.dimensions = input_dims,
		.scale = 1.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType wt = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 2,
		.dimensions = weight_dims,
		.scale = 1.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType bt = {
		.type = ANEURALNETWORKS_TENSOR_INT32,
		.dimensionCount = 1,
		.dimensions = bias_dims,
		.scale = 1.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType ot = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 2,
		.dimensions = output_dims,
		.scale = 1.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksOperandType at = {
		.type = ANEURALNETWORKS_INT32,
		.dimensionCount = 0,
		.dimensions = NULL,
		.scale = 0.0f,
		.zeroPoint = 0,
	};
	ANeuralNetworksModel *model = NULL;
	ANeuralNetworksCompilation *comp = NULL;
	uint32_t in0, weights, bias, act, out;
	uint32_t ins[4], outs[1], inputs[1], outputs[1];
	uint8_t weight_values[192] = { [0 ... 191] = 1 };
	int32_t bias_value = 0;
	int32_t fused = ANEURALNETWORKS_FUSED_NONE;
	int chosen = -1;
	int rc;

	rc = ANeuralNetworks_getDeviceCount(&n);
	printf("getDeviceCount rc=%d n=%u\n", rc, n);
	if (rc != ANEURALNETWORKS_NO_ERROR)
		return 2;
	if (n > 32)
		n = 32;
	for (i = 0; i < n; i++) {
		const char *name = NULL;
		int32_t type = -1;
		int64_t level = -1;

		rc = ANeuralNetworks_getDevice(i, &devs[i]);
		if (rc != ANEURALNETWORKS_NO_ERROR) {
			printf("getDevice[%u] rc=%d\n", i, rc);
			devs[i] = NULL;
			continue;
		}
		ANeuralNetworksDevice_getName(devs[i], &name);
		ANeuralNetworksDevice_getType(devs[i], &type);
		ANeuralNetworksDevice_getFeatureLevel(devs[i], &level);
		printf("device[%u] name=%s type=%d level=%ld\n", i,
		       name ? name : "?", type, (long)level);
		if (name && (strstr(name, "darwinn") || strstr(name, "edgetpu") ||
			     strstr(name, "google") || strstr(name, "tpu")))
			chosen = (int)i;
	}
	if (chosen < 0) {
		for (i = 0; i < n; i++) {
			int32_t type = -1;

			if (!devs[i])
				continue;
			ANeuralNetworksDevice_getType(devs[i], &type);
			if (type == ANEURALNETWORKS_DEVICE_ACCELERATOR) {
				chosen = (int)i;
				break;
			}
		}
	}
	if (chosen < 0) {
		printf("NO ACCELERATOR DEVICE (the HAL is not registered)\n");
		return 3;
	}
	{
		const char *name = NULL;

		ANeuralNetworksDevice_getName(devs[chosen], &name);
		printf("chosen device[%d] %s\n", chosen, name ? name : "?");
	}
	fflush(stdout);

	rc = ANeuralNetworksModel_create(&model);
	if (rc)
		fail("model_create", rc);
	rc = ANeuralNetworksModel_addOperand(model, &qt);
	if (rc)
		fail("add in0", rc);
	in0 = 0;
	rc = ANeuralNetworksModel_addOperand(model, &wt);
	if (rc)
		fail("add weights", rc);
	weights = 1;
	rc = ANeuralNetworksModel_addOperand(model, &bt);
	if (rc)
		fail("add bias", rc);
	bias = 2;
	rc = ANeuralNetworksModel_addOperand(model, &at);
	if (rc)
		fail("add act", rc);
	act = 3;
	rc = ANeuralNetworksModel_addOperand(model, &ot);
	if (rc)
		fail("add out", rc);
	out = 4;
	rc = ANeuralNetworksModel_setOperandValue(model, weights, weight_values,
						  sizeof(weight_values));
	if (rc)
		fail("set weights", rc);
	rc = ANeuralNetworksModel_setOperandValue(model, bias, &bias_value,
						  sizeof(bias_value));
	if (rc)
		fail("set bias", rc);
	rc = ANeuralNetworksModel_setOperandValue(model, act, &fused,
						  sizeof(fused));
	if (rc)
		fail("set act", rc);
	ins[0] = in0;
	ins[1] = weights;
	ins[2] = bias;
	ins[3] = act;
	outs[0] = out;
	rc = ANeuralNetworksModel_addOperation(model,
					       ANEURALNETWORKS_FULLY_CONNECTED, 4,
					       ins, 1, outs);
	if (rc)
		fail("fully connected op", rc);
	inputs[0] = in0;
	outputs[0] = out;
	rc = ANeuralNetworksModel_identifyInputsAndOutputs(model, 1, inputs, 1,
							   outputs);
	if (rc)
		fail("identify", rc);
	rc = ANeuralNetworksModel_finish(model);
	if (rc)
		fail("model_finish", rc);
	printf("model ok\n");
	fflush(stdout);

	{
		const ANeuralNetworksDevice *dev_list[1] = { devs[chosen] };

		rc = ANeuralNetworksCompilation_createForDevices(model, dev_list,
								 1, &comp);
	}
	printf("createForDevices rc=%d\n", rc);
	if (rc == ANEURALNETWORKS_NO_ERROR && comp) {
		uint8_t token[32] = { 0x6f, 0x6d, 0x61, 0x72, 0x63, 0x68, 0x79,
				      0x2d, 0x66, 0x63, 0x2d, 0x31 };

		rc = ANeuralNetworksCompilation_setPreference(
			comp, ANEURALNETWORKS_PREFER_LOW_POWER);
		printf("setPreference rc=%d\n", rc);
		rc = ANeuralNetworksCompilation_setCaching(comp, NNAPI_CACHE_DIR,
							token);
		printf("setCaching(%s) rc=%d\n", NNAPI_CACHE_DIR, rc);
		printf("calling Compilation_finish (prepareModel)...\n");
		fflush(stdout);
		rc = ANeuralNetworksCompilation_finish(comp);
		printf("Compilation_finish rc=%d\n", rc);
		fflush(stdout);
	}

	/* The setup is the point; the execution is the bonus first inference. */
	if (rc == ANEURALNETWORKS_NO_ERROR && comp) {
		ANeuralNetworksExecution *ex = NULL;
		static uint8_t a[192], o[1];

		rc = ANeuralNetworksExecution_create(comp, &ex);
		printf("Execution_create rc=%d\n", rc);
		if (rc == ANEURALNETWORKS_NO_ERROR && ex) {
			memset(a, 1, sizeof(a));
			memset(o, 0, sizeof(o));
			rc = ANeuralNetworksExecution_setInput(ex, 0, NULL, a,
							       sizeof(a));
			printf("setInput0 rc=%d\n", rc);
			rc = ANeuralNetworksExecution_setOutput(ex, 0, NULL, o,
								sizeof(o));
			printf("setOutput rc=%d\n", rc);
			rc = ANeuralNetworksExecution_compute(ex);
			printf("compute rc=%d\n", rc);
			if (rc == ANEURALNETWORKS_NO_ERROR) {
				printf("out=%u (expect 6)\n", o[0]);
				if (o[0] == 6)
					printf("INFERENCE PASS\n");
				else
					return 4;
			}
			ANeuralNetworksExecution_free(ex);
		}
	}

	if (comp)
		ANeuralNetworksCompilation_free(comp);
	ANeuralNetworksModel_free(model);
	/* The runtime owns the device handles; there is no free call. */
	return 0;
}
