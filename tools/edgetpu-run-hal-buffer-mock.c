// SPDX-License-Identifier: MIT
// Host-only mock for the R30 HAL buffer-registration sequence. This never
// opens a device: it includes the client to exercise its actual helper.
#define EDGETPU_RUN_HOST_TEST
#define main edgetpu_run_program_main
#include "edgetpu-run.c"
#undef main

#define VD ((void *)0x1000UL)
#define FACTORY ((void *)0x2000UL)
#define MEMORY0 ((void *)0x3000UL)
#define MEMORY1 ((void *)0x4000UL)
#define OPTIONS ((void *)0x5000UL)
#define BUFFER ((DarwinnApi2Buffer *)0x6000UL)
#define GRAPH ((void *)0x7000UL)

enum {
  GET_FACTORY,
  GET_SUPPORTED,
  IS_REPLICATED0,
  IS_REPLICATED1,
  ALLOCATE_OPTIONS,
  ALLOCATE_BUFFER,
  COPY_FROM,
  REGISTER_GRAPH,
  FREE_BUFFER,
  FREE_OPTIONS,
  FREE_MEMORY0,
  FREE_MEMORY1,
  FREE_SUPPORTED,
  NUM_INPUTS,
  NUM_OUTPUTS
};

static void *supported_values[2];
static int events[32];
static int nevents;
static int bad;
static int fail_copy;
static int fail_register;
static const void *expected_model;

static void event(int e) {
  if (nevents >= (int)(sizeof(events) / sizeof(events[0])))
    bad = 1;
  else
    events[nevents++] = e;
}

static void expect(int condition) {
  if (!condition) bad = 1;
}

void *DarwinnApi2_VirtualDevice_GetBufferFactory(void *vd) {
  event(GET_FACTORY);
  expect(vd == VD);
  return FACTORY;
}

long DarwinnApi2_BufferFactory_GetSupportedOptions(void *factory,
                                                   void ***supported,
                                                   int *count) {
  event(GET_SUPPORTED);
  expect(factory == FACTORY);
  supported_values[0] = MEMORY0;
  supported_values[1] = MEMORY1;
  *supported = supported_values;
  *count = 2;
  return 0;
}

int DarwinnApi2_MemoryOptions_IsReplicated(void *memory) {
  if (memory == MEMORY0) {
    event(IS_REPLICATED0);
    return 0;
  }
  event(IS_REPLICATED1);
  expect(memory == MEMORY1);
  return 1;
}

int DarwinnApi2_MemoryOptions_GetLocation(void *memory) {
  (void)memory;
  return 0;
}

int DarwinnApi2_MemoryOptions_IsCoherent(void *memory) {
  (void)memory;
  return 0;
}

int DarwinnApi2_MemoryOptions_IsCached(void *memory) {
  (void)memory;
  return 1;
}

void *DarwinnApi2_AllocateBufferOptions(int replicated, int device) {
  event(ALLOCATE_OPTIONS);
  expect(replicated == 1);
  expect(device == -1);
  return OPTIONS;
}

long DarwinnApi2_BufferFactory_AllocateBuffer(void *factory, void *memory,
                                              void *options, size_t size,
                                              DarwinnApi2Buffer **buffer) {
  event(ALLOCATE_BUFFER);
  expect(factory == FACTORY);
  expect(size == 4);
  expect(memory == MEMORY1);
  expect(options == OPTIONS);
  *buffer = BUFFER;
  return 0;
}

long DarwinnApi2_Buffer_CopyFrom(DarwinnApi2Buffer *buffer, const void *src,
                                 size_t size, size_t offset) {
  event(COPY_FROM);
  expect(buffer == BUFFER);
  expect(src == expected_model);
  expect(size == 4);
  expect(offset == 0);
  return fail_copy ? -22 : 0;
}

long DarwinnApi2_VirtualDevice_RegisterGraphByBuffer(
    void *vd, DarwinnApi2Buffer *buffer, DarwinnApi2Buffer *external,
    int num_interpreters, int skip_parameter_registration, void **graph) {
  event(REGISTER_GRAPH);
  expect(vd == VD);
  expect(buffer == BUFFER);
  expect(external == 0);
  expect(num_interpreters == 1);
  expect(skip_parameter_registration == 0);
  if (!fail_register) *graph = GRAPH;
  return fail_register ? -5 : 0;
}

void DarwinnApi2_Buffer_Free(DarwinnApi2Buffer *buffer) {
  event(FREE_BUFFER);
  expect(buffer == BUFFER);
}

void DarwinnApi2_BufferOptions_Free(void *options) {
  event(FREE_OPTIONS);
  expect(options == OPTIONS);
}

void DarwinnApi2_MemoryOptions_Free(void *memory) {
  if (memory == MEMORY0)
    event(FREE_MEMORY0);
  else {
    event(FREE_MEMORY1);
    expect(memory == MEMORY1);
  }
}

void DarwinnApi2_BufferFactory_FreeSupportedOptions(void **supported) {
  event(FREE_SUPPORTED);
  expect(supported == supported_values);
}

int DarwinnApi2_Graph_NumInputTensors(void *graph) {
  event(NUM_INPUTS);
  expect(graph == GRAPH);
  return 1;
}

int DarwinnApi2_Graph_NumOutputTensors(void *graph) {
  event(NUM_OUTPUTS);
  expect(graph == GRAPH);
  return 1;
}

static int check_sequence(const int *wanted, int count) {
  int i;

  if (nevents != count) return 0;
  for (i = 0; i < count; i++)
    if (events[i] != wanted[i]) return 0;
  return 1;
}

static void reset_mock(const void *model) {
  nevents = 0;
  bad = 0;
  fail_copy = 0;
  fail_register = 0;
  expected_model = model;
}

#define CHECK(condition)                       \
  do {                                         \
    if (!(condition)) {                        \
      put("mock check failed at line ");      \
      putdec(__LINE__);                        \
      put("\n");                              \
      return 1;                                \
    }                                          \
  } while (0)

static int success_case(void) {
  static const unsigned char model[4] = {1, 2, 3, 4};
  static const int wanted[] = {
      GET_FACTORY, GET_SUPPORTED, IS_REPLICATED0, IS_REPLICATED1,
      ALLOCATE_OPTIONS, ALLOCATE_BUFFER, COPY_FROM, REGISTER_GRAPH,
      FREE_BUFFER, NUM_INPUTS, NUM_OUTPUTS, FREE_OPTIONS, FREE_MEMORY0,
      FREE_MEMORY1, FREE_SUPPORTED};
  int rc;

  reset_mock(model);
  rc = hal_register_graph_by_buffer(VD, model, sizeof(model), 0);
  CHECK(rc == 0);
  CHECK(!bad);
  CHECK(check_sequence(wanted, sizeof(wanted) / sizeof(wanted[0])));
  return 0;
}

static int copy_failure_case(void) {
  static const unsigned char model[4] = {1, 2, 3, 4};
  static const int wanted[] = {
      GET_FACTORY, GET_SUPPORTED, IS_REPLICATED0, IS_REPLICATED1,
      ALLOCATE_OPTIONS, ALLOCATE_BUFFER, COPY_FROM, FREE_BUFFER,
      FREE_OPTIONS, FREE_MEMORY0, FREE_MEMORY1, FREE_SUPPORTED};
  int rc;

  reset_mock(model);
  fail_copy = 1;
  rc = hal_register_graph_by_buffer(VD, model, sizeof(model), 0);
  CHECK(rc != 0);
  CHECK(!bad);
  CHECK(check_sequence(wanted, sizeof(wanted) / sizeof(wanted[0])));
  return 0;
}

static int register_failure_case(void) {
  static const unsigned char model[4] = {1, 2, 3, 4};
  static const int wanted[] = {
      GET_FACTORY, GET_SUPPORTED, IS_REPLICATED0, IS_REPLICATED1,
      ALLOCATE_OPTIONS, ALLOCATE_BUFFER, COPY_FROM, REGISTER_GRAPH,
      FREE_BUFFER, FREE_OPTIONS, FREE_MEMORY0, FREE_MEMORY1,
      FREE_SUPPORTED};
  int rc;

  reset_mock(model);
  fail_register = 1;
  rc = hal_register_graph_by_buffer(VD, model, sizeof(model), 0);
  CHECK(rc != 0);
  CHECK(!bad);
  CHECK(check_sequence(wanted, sizeof(wanted) / sizeof(wanted[0])));
  return 0;
}

int main(void) {
  if (success_case() || copy_failure_case() || register_failure_case()) return 1;
  put("hal buffer mock: PASS\n");
  return 0;
}
