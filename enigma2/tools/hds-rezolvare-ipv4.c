/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * libhdsrezolvare (NCI1812A, 18.12.2026): IPv4 for the servers of ANY access module when IPv6 has no route.
 *
 * NCam (cs_getIPv6fromHost, hints AF_UNSPEC) walks the getaddrinfo list and keeps the first IPv6 address whatever the
 * order, so /etc/gai.conf cannot change its choice. When IPv6 has no route (the image ships IPv6 off; AS700, Vu+ Duo2,
 * NAT64 without a route) every connection first fails with ENETUNREACH. Our own NCam package fixes this with an object
 * linked through -Wl,--wrap=getaddrinfo (recipes-acces/ncam/files/hds-resolver-route.c, ASR1212M); a module compiled
 * elsewhere does not have it. This library carries the same rule and is put in LD_PRELOAD only for the processes of
 * the module scripts (tools/hds-cam-tranzitie.c); enigma2 and the other programs never load it.
 *
 * The rule of ASR1212M: only for AF_UNSPEC requests whose answer holds both A and AAAA, and only when EVERY AAAA
 * address gets ENETUNREACH, EHOSTUNREACH, EAFNOSUPPORT, EPROTONOSUPPORT or EADDRNOTAVAIL from a non-blocking UDP
 * connect() (a route lookup: nothing is sent or received), the name is asked again for AF_INET only and that list is
 * returned. EADDRNOTAVAIL is new here (NCI1812A): it is what connect() gives when IPv6 is switched off with
 * net.ipv6.conf.*.disable_ipv6 = 1, the factory state of the image (hdsatelit-ipv6), measured on a PC kernel; the list
 * of ASR1212M saw only the NAT64 case (IPv6 on, no route), so in the factory state NCam still took the IPv6 address.
 * IPv6 with a route, IPv6-only names, explicit AF_INET/AF_INET6 requests, unknown errors and a failed second lookup
 * keep the original answer. The libc list is never cut (glibc and musl allocate it differently): it is replaced
 * whole, and only once the A list is there. A statically linked program ignores LD_PRELOAD and is not helped.
 * Our own NCam with the --wrap object still works: its __real_getaddrinfo reaches this function, which already
 * answers with A only, and the wrapper then has nothing left to do.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <netdb.h>
#include <netinet/in.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

typedef int (*getaddrinfo_fn)(const char *, const char *, const struct addrinfo *, struct addrinfo **);

static getaddrinfo_fn real_getaddrinfo(void)
{
	static getaddrinfo_fn cached;
	getaddrinfo_fn f = __atomic_load_n(&cached, __ATOMIC_ACQUIRE);

	if (!f) {
		/* the next definition after this library: libc (or whatever the program put before it) */
		f = (getaddrinfo_fn)dlsym(RTLD_NEXT, "getaddrinfo");
		if (f)
			__atomic_store_n(&cached, f, __ATOMIC_RELEASE);
	}
	return f;
}

static int no_route(int error)
{
	return error == ENETUNREACH || error == EHOSTUNREACH ||
		error == EAFNOSUPPORT || error == EPROTONOSUPPORT || error == EADDRNOTAVAIL;
}

static int ipv6_absent(const struct addrinfo *a)
{
	struct sockaddr_in6 destination;
	int fd, result, error;

	if (!a->ai_addr || a->ai_addrlen < sizeof(destination))
		return 0;
	memcpy(&destination, a->ai_addr, sizeof(destination));
	/* Route lookup only: no send, no receive, no name resolution. */
	if (!destination.sin6_port)
		destination.sin6_port = htons(9);
	fd = socket(AF_INET6, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
	if (fd < 0)
		return no_route(errno);
	result = connect(fd, (const struct sockaddr *)&destination, sizeof(destination));
	error = errno;
	close(fd);
	return result < 0 && no_route(error);
}

__attribute__((visibility("default")))
int getaddrinfo(const char *node, const char *service, const struct addrinfo *hints, struct addrinfo **answer)
{
	getaddrinfo_fn real = real_getaddrinfo();
	struct addrinfo *a, *ipv4 = NULL;
	struct addrinfo wanted;
	int result, saved_errno, have4 = 0, have6 = 0;

	if (!real) {
		errno = ENOSYS;
		return EAI_SYSTEM;
	}
	result = real(node, service, hints, answer);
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
	if (!real(node, service, &wanted, &ipv4) && ipv4) {
		freeaddrinfo(*answer);
		*answer = ipv4;
	} else if (ipv4) {
		freeaddrinfo(ipv4);
	}
	errno = saved_errno;
	return result;
}
