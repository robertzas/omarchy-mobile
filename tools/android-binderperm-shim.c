/* SPDX-License-Identifier: MIT */
/*
 * Why: the system_ext EdgeTPU app service links the system libsensor.so, whose
 * android::IPermissionController::asInterface symbol the vendor libbinder does
 * not export. Preloaded into the app service, this definition lets it load and
 * register on vndbinder, where the vendor Tachyon service can reach it.
 *
 * The app service's own getEdgeTpuFd path does not use this permission
 * controller; it is only a link-time dependency of libsensor.so. Returning a
 * null sp is therefore enough for the service to start.
 */
namespace android {

class IBinder;

template <typename T>
class sp {
 public:
  T *m_ptr;
};

class IPermissionController {
 public:
  static sp<IPermissionController> asInterface(const sp<IBinder> &obj);
};

sp<IPermissionController> IPermissionController::asInterface(
    const sp<IBinder> &obj) {
  (void)obj;
  sp<IPermissionController> out;
  out.m_ptr = 0;
  return out;
}

}  // namespace android
