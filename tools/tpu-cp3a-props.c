// SPDX-License-Identifier: MIT
// Narrow, immutable CP3A property view for the rev220 capture namespace.
// Freestanding: stock bionic and every unlisted property remain absent.
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <time.h>

#if !defined(__aarch64__)
#error "tpu-cp3a-props.c is an aarch64 Android interposer"
#endif

#define PROPERTY_VALUE_MAX 92
#define ARRAY_LENGTH(a) (sizeof(a) / sizeof((a)[0]))

struct capture_property {
	const char *name;
	char value[PROPERTY_VALUE_MAX];
	uint32_t present;
};

static struct capture_property properties[] = {
	{ "ro.board.platform", "gs201", 1 },
	{ "ro.build.id", "CP3A.261005.002.A1", 1 },
	{ "ro.build.version.sdk", "37", 1 },
	{ "ro.build.version.sdk_full", "37.1", 1 },
	{ "ro.build.version.preview_sdk", "0", 1 },
	{ "ro.build.version.codename", "REL", 1 },
	{ "ro.build.version.incremental", "16269273", 1 },
	{ "ro.board.api_level", "202604", 1 },
	{ "vendor.edgetpu.tflite_delegate.force_disable_io_coherency", "0", 1 },
	{ "persist.device_config.nnapi_native.current_feature_level", "7", 1 },
	{ "persist.device_config.nnapi_native.telemetry_enable", "false", 1 },
	{ "hwservicemanager.always_sets_disabled", "true", 1 },
	{ "servicemanager.ready", "true", 1 },
	{ "servicemanager.installed", "true", 1 },
	{ "sys.use_memfd", "true", 1 },
	{ "ro.boot.hw.soc.rev", "", 0 },
};

static long syscall4(long number, long arg0, long arg1, long arg2, long arg3)
{
	register long x8 __asm__("x8") = number;
	register long x0 __asm__("x0") = arg0;
	register long x1 __asm__("x1") = arg1;
	register long x2 __asm__("x2") = arg2;
	register long x3 __asm__("x3") = arg3;

	__asm__ volatile("svc #0" : "+r"(x0)
			 : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory");
	return x0;
}

static size_t string_length(const char *string)
{
	size_t length = 0;

	while (string[length])
		length++;
	return length;
}

static void copy_string(char *destination, const char *source, size_t capacity)
{
	size_t i = 0;

	if (!capacity)
		return;
	while (source[i] && i + 1 < capacity) {
		destination[i] = source[i];
		i++;
	}
	destination[i] = '\0';
}

static int same_string(const char *left, const char *right)
{
	size_t i = 0;

	while (left[i] && left[i] == right[i])
		i++;
	return left[i] == right[i];
}

static struct capture_property *lookup(const char *name)
{
	size_t i;

	if (!name)
		return NULL;
	for (i = 0; i < ARRAY_LENGTH(properties); i++) {
		if (properties[i].present && same_string(name, properties[i].name))
			return &properties[i];
	}
	return NULL;
}

static struct capture_property *from_handle(const void *handle)
{
	size_t i;

	for (i = 0; i < ARRAY_LENGTH(properties); i++) {
		if (handle == &properties[i] && properties[i].present)
			return &properties[i];
	}
	return NULL;
}

static int value_character_valid(char c)
{
	return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') ||
	       (c >= 'a' && c <= 'z') || c == '.' || c == '_' || c == '-';
}

/* Map only the live kernel's androidboot value. Missing, duplicate, truncated,
 * or malformed values leave ro.boot.hw.soc.rev absent. */
__attribute__((constructor)) static void map_live_soc_revision(void)
{
	static const char key[] = "androidboot.hw.soc.rev=";
	struct capture_property *revision = &properties[ARRAY_LENGTH(properties) - 1];
	char command_line[4096];
	long descriptor;
	long count;
	size_t i;
	unsigned found = 0;
	int valid = 1;

	descriptor = syscall4(56, -100, (long)"/proc/cmdline", 0, 0);
	if (descriptor < 0)
		return;
	count = syscall4(63, descriptor, (long)command_line,
			 sizeof(command_line) - 1, 0);
	(void)syscall4(57, descriptor, 0, 0, 0);
	if (count <= 0 || (unsigned long)count >= sizeof(command_line) - 1)
		return;
	command_line[count] = '\0';

	for (i = 0; command_line[i]; i++) {
		size_t key_index = 0;
		size_t start;
		size_t end;
		size_t j;

		if (i && command_line[i - 1] != ' ' && command_line[i - 1] != '\n')
			continue;
		while (key_index < sizeof(key) - 1 &&
		       command_line[i + key_index] == key[key_index])
			key_index++;
		if (key_index != sizeof(key) - 1)
			continue;
		start = i + key_index;
		end = start;
		while (command_line[end] && command_line[end] != ' ' &&
		       command_line[end] != '\n')
			end++;
		found++;
		if (found != 1 || end == start || end - start >= PROPERTY_VALUE_MAX) {
			valid = 0;
			continue;
		}
		for (j = start; j < end; j++) {
			if (!value_character_valid(command_line[j]))
				valid = 0;
		}
		for (j = 0; j < end - start; j++)
			revision->value[j] = command_line[start + j];
		revision->value[end - start] = '\0';
	}
	if (found == 1 && valid)
		revision->present = 1;
}

static void log_property_name_kind(const char *kind, const char *name)
{
	static const char prefix[] = "CP3A PROP ";

	syscall4(64, 2, (long)prefix, string_length(prefix), 0);
	syscall4(64, 2, (long)kind, string_length(kind), 0);
	if (name)
		syscall4(64, 2, (long)name, string_length(name), 0);
	syscall4(64, 2, (long)"\n", 1, 0);
}

int __system_property_get(const char *name, char *value)
{
	struct capture_property *property = lookup(name);
	size_t length;

	if (!value)
		return 0;
	log_property_name_kind("get=", name);
	if (!property) {
		value[0] = '\0';
		return 0;
	}
	copy_string(value, property->value, PROPERTY_VALUE_MAX);
	length = string_length(property->value);
	return (int)length;
}

const void *__system_property_find(const char *name)
{
	log_property_name_kind("find=", name);
	return lookup(name);
}

const void *__system_property_find_nth(unsigned index)
{
	size_t i;

	for (i = 0; i < ARRAY_LENGTH(properties); i++) {
		if (!properties[i].present)
			continue;
		if (!index)
			return &properties[i];
		index--;
	}
	return NULL;
}

int __system_property_read(const void *handle, char *name, char *value)
{
	struct capture_property *property = from_handle(handle);

	if (!property)
		return 0;
	if (name)
		copy_string(name, property->name, 32);
	if (value)
		copy_string(value, property->value, PROPERTY_VALUE_MAX);
	return (int)string_length(property->value);
}

void __system_property_read_callback(const void *handle,
	void (*callback)(void *, const char *, const char *, uint32_t), void *cookie)
{
	struct capture_property *property = from_handle(handle);

	if (property && callback)
		callback(cookie, property->name, property->value, 0);
}

int __system_property_foreach(void (*callback)(const void *, void *), void *cookie)
{
	size_t i;

	if (!callback)
		return -1;
	for (i = 0; i < ARRAY_LENGTH(properties); i++) {
		if (properties[i].present)
			callback(&properties[i], cookie);
	}
	return 0;
}

uint32_t __system_property_serial(const void *handle)
{
	(void)from_handle(handle);
	return 0;
}

uint32_t __system_property_area_serial(void)
{
	return 0;
}

bool __system_property_wait(const void *handle, uint32_t old_serial,
			    uint32_t *new_serial, const struct timespec *timeout)
{
	struct timespec request;
	struct timespec remaining;

	if (!new_serial)
		return false;
	{
		struct capture_property *property = from_handle(handle);
		log_property_name_kind("wait=", property ? property->name : "absent");
		if (property) {
			*new_serial = 0;
			return true;
		}
	}
	if (old_serial != 0) {
		*new_serial = 0;
		return true;
	}
	if (!timeout) {
		for (;;)
			(void)syscall4(34, 0, 0, 0, 0); /* pause: nothing can change */
	}
	if (timeout->tv_sec < 0 || timeout->tv_nsec < 0 ||
	    timeout->tv_nsec >= 1000000000L)
		return false;
	request = *timeout;
	for (;;) {
		long rc;

		remaining = (struct timespec){ 0, 0 };
		rc = syscall4(35, (long)&request, (long)&remaining, 0, 0);
		if (rc == 0)
			break;
		if (rc != -4) /* -EINTR: preserve the unslept timeout */
			break;
		request = remaining;
	}
	*new_serial = old_serial;
	return false;
}

uint32_t __system_property_wait_any(uint32_t old_serial)
{
	/* This immutable view has no property service and never changes serials. */
	return old_serial;
}

int __system_property_set(const char *name, const char *value)
{
	(void)name;
	(void)value;
	return -1;
}

int __system_property_update(void *handle, const char *value, unsigned length)
{
	(void)handle;
	(void)value;
	(void)length;
	return -1;
}

int __system_property_add(const char *name, unsigned name_length,
			  const char *value, unsigned value_length)
{
	(void)name;
	(void)name_length;
	(void)value;
	(void)value_length;
	return -1;
}

int __system_property_area_init(void)
{
	return -1;
}

int __system_property_set_filename(const char *unused)
{
	(void)unused;
	return -1;
}
