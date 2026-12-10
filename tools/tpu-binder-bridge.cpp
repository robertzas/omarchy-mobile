// SPDX-License-Identifier: MIT
// Direct binder service lookup for the DBA client. This bypasses the NDK
// defaultServiceManager shim, which intermittently waits forever in the
// minimal vendor chroot, while using stock libbinder for every transaction.

namespace android {

class RefBase {
 public:
  void incStrong(const void* id) const;
  void decStrong(const void* id) const;
};

// Match android::sp<T>'s one-pointer ABI and ownership operations.
template <typename T>
class sp {
 public:
  sp() : ptr_(nullptr) {}
  sp(const sp& other) : ptr_(other.ptr_) {
    if (ptr_)
      ptr_->incStrong(this);
  }
  sp(sp&& other) noexcept : ptr_(other.ptr_) { other.ptr_ = nullptr; }
  ~sp() {
    if (ptr_)
      ptr_->decStrong(this);
  }
  T* get() const { return ptr_; }
  T* operator->() const { return ptr_; }

 private:
  T* ptr_;
};

class IBinder : public virtual RefBase {};

class ProcessState : public virtual RefBase {
 public:
  static sp<ProcessState> selfOrNull();
  sp<IBinder> getStrongProxyForHandle(int handle);
};

namespace os {
class BpServiceManager {};
}  // namespace os
}  // namespace android

struct AIBinder;

extern AIBinder* AIBinder_fromPlatformBinder(
    const android::sp<android::IBinder>& binder);

namespace {
struct StatusStorage {
  unsigned long data[16];
};

void manager_init(void* self, const android::sp<android::IBinder>& impl) asm(
    "_ZN7android2os16BpServiceManagerC1ERKNS_2spINS_7IBinderEEE");
void manager_init(void* self, const android::sp<android::IBinder>& impl);

StatusStorage manager_check(void* self, const void* name,
                            android::sp<android::IBinder>* out) asm(
    "_ZN7android2os16BpServiceManager12checkServiceERKNSt3__1"
    "12basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEEPNS_2spINS_"
    "7IBinderEEE");
StatusStorage manager_check(void* self, const void* name,
                            android::sp<android::IBinder>* out);

void string_init(void* self, const char* value, unsigned long size) asm(
    "_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE"
    "6__initEPKcm");
void string_init(void* self, const char* value, unsigned long size);

void string_destroy(void* self) asm(
    "_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEED1Ev");
void string_destroy(void* self);
}  // namespace

extern "C" long write(int fd, const void* data, unsigned long size);

static void bridge_mark(char value) {
  write(1, &value, 1);
}

static void bridge_hex(const char* label, const void* value) {
  char text[32];
  static const char digits[] = "0123456789abcdef";
  unsigned long v = (unsigned long)value;
  int i = 0, j;
  while (label[i]) {
    text[i] = label[i];
    i++;
  }
  text[i++] = '=';
  text[i++] = '0';
  text[i++] = 'x';
  for (j = 15; j >= 0; j--) {
    text[i++] = digits[v & 15];
    v >>= 4;
  }
  text[i++] = '\n';
  write(1, text, i);
}

extern "C" AIBinder* AServiceManager_checkService(const char* instance) {
  bridge_mark('A');
  android::sp<android::ProcessState> process = android::ProcessState::selfOrNull();
  bridge_mark('B');
  if (!process.get())
    return nullptr;
  android::sp<android::IBinder> manager_proxy =
      process->getStrongProxyForHandle(0);
  bridge_mark('C');
  bridge_hex("process", process.get());
  bridge_hex("proxy", manager_proxy.get());
  if (!manager_proxy.get())
    return nullptr;

  alignas(16) unsigned char manager[512] = {};
  manager_init(manager, manager_proxy);
  bridge_mark('D');

  alignas(16) unsigned char name[24] = {};
  unsigned long length = 0;
  while (instance[length])
    length++;
  string_init(name, instance, length);
  bridge_mark('E');

  android::sp<android::IBinder> service;
  StatusStorage status = manager_check(manager, name, &service);
  bridge_mark('F');
  (void)status;
  string_destroy(name);
  bridge_mark('G');
  if (!service.get())
    return nullptr;
  return AIBinder_fromPlatformBinder(service);
}
