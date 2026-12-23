/* HD Satelit Windows (WIN1112C): compatibilitate pentru portul dvbfals/legatura (tunere virtuale /dev/dvb) la Windows.
 * Inclus fortat dupa hdswin.h. Scris de noi. */
#ifndef HDSDVB_WIN_H
#define HDSDVB_WIN_H
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <io.h>
#include <sys/stat.h>
#ifndef SOCK_CLOEXEC
#define SOCK_CLOEXEC 0
#endif
#ifndef SOCK_NONBLOCK
#define SOCK_NONBLOCK 0
#endif
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif
#ifndef MSG_DONTWAIT
#define MSG_DONTWAIT 0
#endif
#ifndef ETIMEDOUT
#define ETIMEDOUT 110
#endif
#ifndef EHOSTUNREACH
#define EHOSTUNREACH 113
#endif
#ifndef ECONNRESET
#define ECONNRESET 104
#endif
#ifndef ENOTCONN
#define ENOTCONN 107
#endif
#ifndef EOPNOTSUPP
#define EOPNOTSUPP 95
#endif
#ifndef ENODEV
#define ENODEV 19
#endif
#ifndef EBUSY
#define EBUSY 16
#endif
#include <linux/ioctl.h>
#ifndef _IOC_NR
#define _IOC_NR(n) (((n) >> _IOC_NRSHIFT) & ((1 << _IOC_NRBITS) - 1))
#endif
#ifndef _IOC_TYPE
#define _IOC_TYPE(n) (((n) >> _IOC_TYPESHIFT) & ((1 << _IOC_TYPEBITS) - 1))
#endif
#ifndef localtime_r
#define localtime_r(t, r) (localtime_s((r), (t)) ? NULL : (r))
#endif

#endif
