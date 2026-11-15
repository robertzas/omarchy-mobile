/* SPDX-License-Identifier: MIT */
/*
 * tpu-nnapi: drive the A17 Darwinn NNAPI HAL through the NNAPI runtime.
 *
 * Enumerates the devices the runtime sees, builds a small fully-quantized
 * ADD model, calls ANeuralNetworksCompilation_finish (the HAL's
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

static void fail(const char *what, int rc)
{
	fprintf(stderr, "FAIL %s rc=%d\n", what, rc);
	exit(1);
}

int main(void)
{
	ANeuralNetworksDevice *devs[32];
	uint32_t n = 0, i;
	uint32_t dims[4] = { 1, 8, 8, 3 };
	ANeuralNetworksOperandType qt = {
		.type = ANEURALNETWORKS_TENSOR_QUANT8_ASYMM,
		.dimensionCount = 4,
		.dimensions = dims,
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
	uint32_t in0, in1, act, out;
	uint32_t ins[3], outs[1], inputs[2], outputs[1];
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
	rc = ANeuralNetworksModel_addOperand(model, &qt);
	if (rc)
		fail("add in1", rc);
	in1 = 1;
	rc = ANeuralNetworksModel_addOperand(model, &at);
	if (rc)
		fail("add act", rc);
	act = 2;
	rc = ANeuralNetworksModel_addOperand(model, &qt);
	if (rc)
		fail("add out", rc);
	out = 3;
	rc = ANeuralNetworksModel_setOperandValue(model, act, &fused,
						  sizeof(fused));
	if (rc)
		fail("set act", rc);
	ins[0] = in0;
	ins[1] = in1;
	ins[2] = act;
	outs[0] = out;
	rc = ANeuralNetworksModel_addOperation(model, ANEURALNETWORKS_ADD, 3,
					       ins, 1, outs);
	if (rc)
		fail("add op", rc);
	inputs[0] = in0;
	inputs[1] = in1;
	outputs[0] = out;
	rc = ANeuralNetworksModel_identifyInputsAndOutputs(model, 2, inputs, 1,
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
		rc = ANeuralNetworksCompilation_setPreference(
			comp, ANEURALNETWORKS_PREFER_LOW_POWER);
		printf("setPreference rc=%d\n", rc);
		printf("calling Compilation_finish (prepareModel)...\n");
		fflush(stdout);
		rc = ANeuralNetworksCompilation_finish(comp);
		printf("Compilation_finish rc=%d\n", rc);
		fflush(stdout);
	}

	/* The setup is the point; the execution is the bonus first inference. */
	if (rc == ANEURALNETWORKS_NO_ERROR && comp) {
		ANeuralNetworksExecution *ex = NULL;
		static uint8_t a[192], b[192], o[192];

		rc = ANeuralNetworksExecution_create(comp, &ex);
		printf("Execution_create rc=%d\n", rc);
		if (rc == ANEURALNETWORKS_NO_ERROR && ex) {
			unsigned sum = 0;

			memset(a, 1, sizeof(a));
			memset(b, 2, sizeof(b));
			memset(o, 0, sizeof(o));
			rc = ANeuralNetworksExecution_setInput(ex, 0, NULL, a,
							       sizeof(a));
			printf("setInput0 rc=%d\n", rc);
			rc = ANeuralNetworksExecution_setInput(ex, 1, NULL, b,
							       sizeof(b));
			printf("setInput1 rc=%d\n", rc);
			rc = ANeuralNetworksExecution_setOutput(ex, 0, NULL, o,
								sizeof(o));
			printf("setOutput rc=%d\n", rc);
			rc = ANeuralNetworksExecution_compute(ex);
			printf("compute rc=%d\n", rc);
			if (rc == ANEURALNETWORKS_NO_ERROR) {
				for (i = 0; i < sizeof(o); i++)
					sum += o[i];
				printf("out[0..7]=%u %u %u %u %u %u %u %u "
				       "sum=%u (expect 576)\n",
				       o[0], o[1], o[2], o[3], o[4], o[5], o[6],
				       o[7], sum);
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
