/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-3.0-only
 * HD Satelit route check shared with the image's NCam recipe (ASR1212M).
 * Only linked into binaries that request --wrap=getaddrinfo.
 */
#define _GNU_SOURCE
#include <sys/socket.h>
#include <netinet/in.h>
#include <netdb.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>

extern int __real_getaddrinfo(const char *, const char *, const struct addrinfo *, struct addrinfo **);

static int fara_ruta(int error)
{
    return error == ENETUNREACH || error == EHOSTUNREACH ||
        error == EAFNOSUPPORT || error == EPROTONOSUPPORT;
}

static int ipv6_absent(const struct addrinfo *a)
{
    struct sockaddr_in6 destination;
    int fd, result, error;
    if (!a->ai_addr || a->ai_addrlen < sizeof(destination))
        return 0;
    memcpy(&destination, a->ai_addr, sizeof(destination));
    /* UDP route lookup only. No send, receive or DNS query. */
    if (!destination.sin6_port)
        destination.sin6_port = htons(9);
    fd = socket(AF_INET6, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0)
        return fara_ruta(errno);
    result = connect(fd, (const struct sockaddr *)&destination, sizeof(destination));
    error = errno;
    close(fd);
    return result < 0 && fara_ruta(error);
}

int __wrap_getaddrinfo(const char *node, const char *service,
        const struct addrinfo *hints, struct addrinfo **answer)
{
    struct addrinfo *a, *ipv4 = NULL;
    struct addrinfo wanted;
    int result, saved_errno, have4 = 0, have6 = 0;
    result = __real_getaddrinfo(node, service, hints, answer);
    saved_errno = errno;
    if (result || !answer || !*answer || !node || !hints || hints->ai_family != AF_UNSPEC)
        return result;
    for (a = *answer; a; a = a->ai_next) {
        have4 |= a->ai_family == AF_INET;
        have6 |= a->ai_family == AF_INET6;
    }
    if (!have4 || !have6)
        return result;
    for (a = *answer; a; a = a->ai_next)
        if (a->ai_family == AF_INET6 && !ipv6_absent(a)) {
            errno = saved_errno;
            return result;
        }
    wanted = *hints;
    wanted.ai_family = AF_INET;
    /* Lista libc ramane intreaga pana avem o alternativa A valida. Nu taiem
     * its nodes: list allocation differs between C libraries.
     */
    if (!__real_getaddrinfo(node, service, &wanted, &ipv4) && ipv4) {
        freeaddrinfo(*answer);
        *answer = ipv4;
    } else if (ipv4) {
        freeaddrinfo(ipv4);
    }
    errno = saved_errno;
    return result;
}
