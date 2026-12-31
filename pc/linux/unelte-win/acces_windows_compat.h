/* SAL annotations in upstream's older WinSCard declarations have no ABI effect. */
#include <poll.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <errno.h>
#include <unistd.h>
#if defined(__CYGWIN__)
/* Linux's default dual-stack listener is explicit on Windows. The module can
 * still override IPV6_V6ONLY afterwards when a user selected IPv6 only. */
static inline int hds_windows_socket(int domain, int type, int protocol)
{
    int fd = socket(domain, type, protocol);
    if (fd >= 0 && domain == AF_INET6)
    {
        int zero = 0;
        if (setsockopt(fd, IPPROTO_IPV6, IPV6_V6ONLY, &zero, sizeof(zero)))
        {
            int saved = errno;
            close(fd);
            errno = saved;
            return -1;
        }
    }
    return fd;
}
#define socket(domain, type, protocol) hds_windows_socket(domain, type, protocol)

/* FWL1312A: Windows asks "Allow access?" the first time a program listens on a
 * network card. Unless the user enabled "Network access to the program"
 * (the launcher then sets HDS_ACCES_RETEA=1), every listener that would bind to
 * all interfaces (web panel, monitor, cccam/newcamd/camd servers, stream relay)
 * binds to 127.0.0.1 instead, so Windows never asks. Only TCP: a UDP bind with a
 * fixed port is also how a reader with "lport" talks to a remote server, and it
 * must keep leaving through the network card (UDP servers such as [monitor] or
 * [cs357x] are off by default and stay as the user wrote them). Port 0 binds
 * (outgoing client sockets) and explicit addresses stay unchanged. */
#include <stdlib.h>
#include <string.h>
static inline int hds_windows_local(int fd)
{
    const char *retea = getenv("HDS_ACCES_RETEA");
    int tip = 0;
    socklen_t lung = sizeof(tip);
    if (retea && retea[0] == '1' && retea[1] == 0)
        return 0;
    return getsockopt(fd, SOL_SOCKET, SO_TYPE, &tip, &lung) == 0 && tip == SOCK_STREAM;
}
static inline int hds_windows_bind(int fd, const struct sockaddr *addr, socklen_t len)
{
    if (addr && hds_windows_local(fd))
    {
        if (addr->sa_family == AF_INET && len >= (socklen_t)sizeof(struct sockaddr_in))
        {
            struct sockaddr_in a;
            memcpy(&a, addr, sizeof(a));
            if (a.sin_port && a.sin_addr.s_addr == htonl(INADDR_ANY))
            {
                a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
                return bind(fd, (const struct sockaddr *)&a, sizeof(a));
            }
        }
        else if (addr->sa_family == AF_INET6 && len >= (socklen_t)sizeof(struct sockaddr_in6))
        {
            struct sockaddr_in6 a;
            memcpy(&a, addr, sizeof(a));
            if (a.sin6_port && IN6_IS_ADDR_UNSPECIFIED(&a.sin6_addr))
            {
                /* ::ffff:127.0.0.1 on the dual-stack socket keeps 127.0.0.1
                 * clients (HD Satelit) working; fall back to ::1 if refused. */
                memset(&a.sin6_addr, 0, sizeof(a.sin6_addr));
                a.sin6_addr.s6_addr[10] = 0xff;
                a.sin6_addr.s6_addr[11] = 0xff;
                a.sin6_addr.s6_addr[12] = 127;
                a.sin6_addr.s6_addr[15] = 1;
                if (bind(fd, (const struct sockaddr *)&a, sizeof(a)) == 0)
                    return 0;
                a.sin6_addr = in6addr_loopback;
                return bind(fd, (const struct sockaddr *)&a, sizeof(a));
            }
        }
    }
    return bind(fd, addr, len);
}
#define bind(fd, addr, len) hds_windows_bind(fd, addr, len)
#endif
#ifndef POLLRDHUP
#define POLLRDHUP POLLHUP
#endif
#ifndef __reserved
#define __reserved
#endif
#ifndef __out_ecount_opt
#define __out_ecount_opt(x)
#endif
#ifndef __in_ecount_opt
#define __in_ecount_opt(x)
#endif
#ifndef __out_bcount_opt
#define __out_bcount_opt(x)
#endif
#ifndef __nullnullterminated
#define __nullnullterminated
#endif

#if defined(__CYGWIN__)
/* Native supervisor uses the HDS root as cwd; retain Linux paths elsewhere. */
#define HDS_LANG_DIR "usr/share/oscam-retuned/limbi"
#define HDS_HELP_DIR "usr/share/oscam-retuned/ajutor"
#define HDS_CPL_DIR "usr/share/oscam-retuned/completare"
#endif
