/* HD Satelit Windows (WIN1112C): helperi de socket pentru portul dvbfals (perechi loopback, recv/send cu semantica Linux). Scris de noi. */
#include <winsock2.h>
#include <ws2tcpip.h>
#include <mstcpip.h>
#include <errno.h>
#include <io.h>
#include <string.h>
#include "hdsdvb_sock.h"
#ifndef SIO_UDP_CONNRESET
#define SIO_UDP_CONNRESET _WSAIOW(IOC_VENDOR, 12)
#endif
#undef recv
#undef send

static void winsock_porneste(void)
{
	static int ok;
	if (!ok) { WSADATA d; ok = WSAStartup(MAKEWORD(2, 2), &d) == 0; }
}

static int eroare_win(void)
{
	switch (WSAGetLastError()) {
	case WSAEWOULDBLOCK: return EAGAIN;
	case WSAECONNRESET: case WSAECONNABORTED: return ECONNRESET;
	case WSAENOTCONN: return ENOTCONN;
	case WSAEINTR: return EINTR;
	case WSAEMSGSIZE: return EMSGSIZE;
	default: return EIO;
	}
}

/* datagrame: doua UDP pe 127.0.0.1 conectate intre ele; altfel o pereche TCP */
int hds_pereche_socket(int datagrame, SOCKET s[2])
{
	winsock_porneste();
	struct sockaddr_in a, b;
	int la = sizeof a, lb = sizeof b;
	memset(&a, 0, sizeof a); a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	b = a;
	if (datagrame) {
		SOCKET x = socket(AF_INET, SOCK_DGRAM, 0), y = socket(AF_INET, SOCK_DGRAM, 0);
		if (x == INVALID_SOCKET || y == INVALID_SOCKET) goto rau_u;
		if (bind(x, (struct sockaddr *)&a, sizeof a) || bind(y, (struct sockaddr *)&b, sizeof b)) goto rau_u;
		getsockname(x, (struct sockaddr *)&a, &la);
		getsockname(y, (struct sockaddr *)&b, &lb);
		if (connect(x, (struct sockaddr *)&b, sizeof b) || connect(y, (struct sockaddr *)&a, sizeof a)) goto rau_u;
		{ BOOL nu = FALSE; DWORD r; WSAIoctl(x, SIO_UDP_CONNRESET, &nu, sizeof nu, 0, 0, &r, 0, 0); WSAIoctl(y, SIO_UDP_CONNRESET, &nu, sizeof nu, 0, 0, &r, 0, 0); }
		{ int m = 4 * 1024 * 1024; setsockopt(x, SOL_SOCKET, SO_RCVBUF, (const char *)&m, sizeof m); setsockopt(y, SOL_SOCKET, SO_RCVBUF, (const char *)&m, sizeof m); }
		s[0] = x; s[1] = y;
		return 0;
rau_u:
		if (x != INVALID_SOCKET) closesocket(x);
		if (y != INVALID_SOCKET) closesocket(y);
		return -1;
	}
	SOCKET l = socket(AF_INET, SOCK_STREAM, 0), c = INVALID_SOCKET, d = INVALID_SOCKET;
	if (l == INVALID_SOCKET || bind(l, (struct sockaddr *)&a, sizeof a) || listen(l, 1) || getsockname(l, (struct sockaddr *)&a, &la)) goto rau_t;
	c = socket(AF_INET, SOCK_STREAM, 0);
	if (c == INVALID_SOCKET || connect(c, (struct sockaddr *)&a, sizeof a)) goto rau_t;
	d = accept(l, 0, 0);
	if (d == INVALID_SOCKET) goto rau_t;
	closesocket(l);
	{ int unu = 1; setsockopt(c, IPPROTO_TCP, TCP_NODELAY, (const char *)&unu, sizeof unu); setsockopt(d, IPPROTO_TCP, TCP_NODELAY, (const char *)&unu, sizeof unu); }
	s[0] = c; s[1] = d;
	return 0;
rau_t:
	if (l != INVALID_SOCKET) closesocket(l);
	if (c != INVALID_SOCKET) closesocket(c);
	return -1;
}

int hds_recv(SOCKET s, void *b, int n, int fl)
{
	int real = 0;
	if (fl & MSG_OOB_HDS) real |= MSG_OOB;
	if (fl & MSG_DONTWAIT) {
		WSAPOLLFD p; p.fd = s; p.events = POLLRDNORM; p.revents = 0;
		if (WSAPoll(&p, 1, 0) <= 0) { errno = EAGAIN; return -1; }
	}
	int r = recv(s, (char *)b, n, real);
	if (r < 0) errno = eroare_win();
	return r;
}

int hds_send(SOCKET s, const void *b, int n, int fl)
{
	int real = 0;
	if (fl & MSG_OOB_HDS) real |= MSG_OOB;
	int r = send(s, (const char *)b, n, real);
	if (r < 0) errno = eroare_win();
	return r;
}

int hds_pipe_citeste_nb(int fd, void *b, int n)
{
	HANDLE h = (HANDLE)_get_osfhandle(fd);
	DWORD disp = 0;
	if (h == INVALID_HANDLE_VALUE || !PeekNamedPipe(h, 0, 0, 0, &disp, 0)) { errno = EBADF; return -1; }
	if (!disp) { errno = EAGAIN; return -1; }
	if ((int)disp < n) n = (int)disp;
	return _read(fd, b, n);
}
