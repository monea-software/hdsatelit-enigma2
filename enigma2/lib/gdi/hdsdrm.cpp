/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsdrm.cpp (RBX2212A): see hdsdrm.h.
 */
#include <lib/gdi/hdsdrm.h>
#include <lib/base/eerror.h>

#if defined(__linux__) && defined(__has_include)
#if __has_include(<drm/drm_mode.h>)
#define HDS_ARE_DRM 1
#endif
#endif

eHdsDrm &eHdsDrm::ecran()
{
	static eHdsDrm e;
	return e;
}

#ifdef HDS_ARE_DRM
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <drm/drm_fourcc.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <vector>

static int cere(int fd, unsigned long ce, void *arg)
{
	int r;
	do
		r = ioctl(fd, ce, arg);
	while (r < 0 && (errno == EINTR || errno == EAGAIN));
	return r;
}

/* value and id of a property of a plane, by name */
int eHdsDrm::proprietate(uint32_t obiect, uint32_t tip, const char *nume, uint64_t &valoare)
{
	struct drm_mode_obj_get_properties g;
	memset(&g, 0, sizeof(g));
	g.obj_id = obiect;
	g.obj_type = tip;
	if (cere(m_fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &g) < 0 || !g.count_props)
		return 0;
	std::vector<uint32_t> id(g.count_props);
	std::vector<uint64_t> val(g.count_props);
	g.props_ptr = (uintptr_t)id.data();
	g.prop_values_ptr = (uintptr_t)val.data();
	if (cere(m_fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &g) < 0)
		return 0;
	for (size_t i = 0; i < id.size() && i < g.count_props; ++i) {
		struct drm_mode_get_property p;
		memset(&p, 0, sizeof(p));
		p.prop_id = id[i];
		if (cere(m_fd, DRM_IOCTL_MODE_GETPROPERTY, &p) < 0)
			continue;
		if (!strncmp(p.name, nume, sizeof(p.name))) {
			valoare = val[i];
			return id[i];
		}
	}
	return 0;
}

/* the lit screen of this card and two of its planes: the primary one (NV12) and an overlay with transparency; the memory that the screen
   shows now (the one of /dev/fb0) gets a second frame buffer, with transparency */
bool eHdsDrm::cauta(int w, int h, int pas)
{
	struct drm_set_client_cap cap = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };
	if (cere(m_fd, DRM_IOCTL_SET_CLIENT_CAP, &cap) < 0)
		return false;

	struct drm_mode_card_res res;
	memset(&res, 0, sizeof(res));
	if (cere(m_fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0 || !res.count_crtcs || !res.count_connectors)
		return false;
	std::vector<uint32_t> crtc(res.count_crtcs), con(res.count_connectors);
	res.count_fbs = res.count_encoders = 0;
	res.crtc_id_ptr = (uintptr_t)crtc.data();
	res.connector_id_ptr = (uintptr_t)con.data();
	if (cere(m_fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0)
		return false;

	int nr = -1;
	uint32_t fb0 = 0;
	for (size_t i = 0; i < crtc.size() && nr < 0; ++i) {
		struct drm_mode_crtc c;
		memset(&c, 0, sizeof(c));
		c.crtc_id = crtc[i];
		if (cere(m_fd, DRM_IOCTL_MODE_GETCRTC, &c) < 0 || !c.mode_valid)
			continue;
		if (c.mode.hdisplay != w || c.mode.vdisplay != h)
			continue;
		m_crtc = c.crtc_id;
		m_w = c.mode.hdisplay;
		m_h = c.mode.vdisplay;
		m_hz = c.mode.vrefresh;
		fb0 = c.fb_id;
		nr = i;
	}
	if (nr < 0)
		return false;
	m_nr_crtc = nr;

	for (size_t i = 0; i < con.size(); ++i) {
		uint64_t leg = 0;
		if (proprietate(con[i], DRM_MODE_OBJECT_CONNECTOR, "CRTC_ID", leg) && leg == m_crtc)
			m_conector = con[i];
	}
	if (!m_conector) { /* CRTC_ID is seen only by atomic clients: ask the encoder */
		for (size_t i = 0; i < con.size() && !m_conector; ++i) {
			struct drm_mode_get_connector k;
			struct drm_mode_modeinfo unul;
			memset(&k, 0, sizeof(k));
			k.connector_id = con[i];
			k.count_modes = 1; /* one place: the list as the kernel knows it, without reading the EDID again */
			k.modes_ptr = (uintptr_t)&unul;
			if (cere(m_fd, DRM_IOCTL_MODE_GETCONNECTOR, &k) < 0 || !k.encoder_id)
				continue;
			struct drm_mode_get_encoder e;
			memset(&e, 0, sizeof(e));
			e.encoder_id = k.encoder_id;
			if (!cere(m_fd, DRM_IOCTL_MODE_GETENCODER, &e) && e.crtc_id == m_crtc)
				m_conector = con[i];
		}
	}

	struct drm_mode_get_plane_res pr;
	memset(&pr, 0, sizeof(pr));
	if (cere(m_fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &pr) < 0 || !pr.count_planes)
		return false;
	std::vector<uint32_t> plan(pr.count_planes);
	pr.plane_id_ptr = (uintptr_t)plan.data();
	if (cere(m_fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &pr) < 0)
		return false;
	for (size_t i = 0; i < plan.size(); ++i) {
		struct drm_mode_get_plane p;
		memset(&p, 0, sizeof(p));
		p.plane_id = plan[i];
		if (cere(m_fd, DRM_IOCTL_MODE_GETPLANE, &p) < 0 || !(p.possible_crtcs & (1u << nr)))
			continue;
		std::vector<uint32_t> f(p.count_format_types);
		p.format_type_ptr = (uintptr_t)f.data();
		if (cere(m_fd, DRM_IOCTL_MODE_GETPLANE, &p) < 0)
			continue;
		bool nv12 = false, argb = false;
		for (size_t j = 0; j < f.size(); ++j) {
			nv12 |= f[j] == DRM_FORMAT_NV12;
			argb |= f[j] == DRM_FORMAT_ARGB8888;
		}
		uint64_t tip = 0;
		if (!proprietate(p.plane_id, DRM_MODE_OBJECT_PLANE, "type", tip))
			continue;
		if (tip == 1 && nv12 && !m_plan_video) /* DRM_PLANE_TYPE_PRIMARY */
			m_plan_video = p.plane_id;
		else if (tip == 0 && argb && !m_plan_meniu) /* DRM_PLANE_TYPE_OVERLAY */
			m_plan_meniu = p.plane_id;
	}
	if (!m_plan_video || !m_plan_meniu)
		return false;

	struct drm_mode_fb_cmd2 f;
	memset(&f, 0, sizeof(f));
	f.fb_id = fb0;
	if (cere(m_fd, DRM_IOCTL_MODE_GETFB2, &f) < 0 || !f.handles[0] || (int)f.pitches[0] != pas || (int)f.width != w || (int)f.height != h ||
		(f.pixel_format != DRM_FORMAT_XRGB8888 && f.pixel_format != DRM_FORMAT_ARGB8888)) {
		eWarning("[eHdsDrm] the screen does not show the memory of /dev/fb0 (%ux%u, stride %u)", f.width, f.height, f.pitches[0]);
		return false;
	}
	struct drm_gem_close g;
	memset(&g, 0, sizeof(g));
	g.handle = f.handles[0];
	f.pixel_format = DRM_FORMAT_ARGB8888;
	f.flags = 0;
	int r = cere(m_fd, DRM_IOCTL_MODE_ADDFB2, &f);
	struct drm_mode_map_dumb md;
	memset(&md, 0, sizeof(md));
	md.handle = f.handles[0];
	if (r >= 0 && !cere(m_fd, DRM_IOCTL_MODE_MAP_DUMB, &md)) {
		void *p = mmap(nullptr, (size_t)pas * h, PROT_READ | PROT_WRITE, MAP_SHARED, m_fd, md.offset);
		m_mem0 = p == MAP_FAILED ? nullptr : (uint8_t *)p;
		m_pas0 = pas;
	}
	cere(m_fd, DRM_IOCTL_GEM_CLOSE, &g);
	if (r < 0)
		return false;
	m_meniu = f.fb_id;
	return true;
}

bool eHdsDrm::faTampon(Tampon &t, uint32_t w, uint32_t h, bool nv12)
{
	struct drm_mode_create_dumb c;
	memset(&c, 0, sizeof(c));
	c.width = nv12 ? (w + 15) & ~15u : w;
	c.height = nv12 ? h * 3 / 2 : h;
	c.bpp = nv12 ? 8 : 32;
	if (cere(m_fd, DRM_IOCTL_MODE_CREATE_DUMB, &c) < 0)
		return false;
	t.maner = c.handle;
	t.pas = c.pitch;
	t.marime = c.size;
	t.w = w;
	t.h = h;
	struct drm_mode_fb_cmd2 f;
	memset(&f, 0, sizeof(f));
	f.width = w;
	f.height = h;
	f.pixel_format = nv12 ? DRM_FORMAT_NV12 : DRM_FORMAT_ARGB8888;
	f.handles[0] = c.handle;
	f.pitches[0] = c.pitch;
	if (nv12) {
		f.handles[1] = c.handle;
		f.pitches[1] = c.pitch;
		f.offsets[1] = c.pitch * h;
	}
	struct drm_mode_map_dumb m;
	memset(&m, 0, sizeof(m));
	m.handle = c.handle;
	if (cere(m_fd, DRM_IOCTL_MODE_ADDFB2, &f) < 0 || cere(m_fd, DRM_IOCTL_MODE_MAP_DUMB, &m) < 0) {
		t.fb = f.fb_id;
		stergeTampon(t);
		return false;
	}
	t.fb = f.fb_id;
	void *p = mmap(nullptr, t.marime, PROT_READ | PROT_WRITE, MAP_SHARED, m_fd, m.offset);
	if (p == MAP_FAILED) {
		stergeTampon(t);
		return false;
	}
	t.mem = (uint8_t *)p;
	return true;
}

void eHdsDrm::stergeTampon(Tampon &t)
{
	if (t.mem)
		munmap(t.mem, t.marime);
	if (t.fb)
		cere(m_fd, DRM_IOCTL_MODE_RMFB, &t.fb);
	if (t.maner) {
		struct drm_mode_destroy_dumb d = { t.maner };
		cere(m_fd, DRM_IOCTL_MODE_DESTROY_DUMB, &d);
	}
	t = Tampon();
}

/* only the boxes this was measured on: the video layer below the menu layer, and a decoder that gives linear NV12 */
static bool placaCunoscuta()
{
	char t[256];
	int fd = open("/proc/device-tree/compatible", O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return false;
	ssize_t n = read(fd, t, sizeof(t) - 1);
	close(fd);
	for (ssize_t i = 0; i < n; ++i)
		if (!t[i])
			t[i] = ' ';
	t[n > 0 ? n : 0] = 0;
	return strstr(t, "rockchip,rk3318") || strstr(t, "rockchip,rk3328");
}

bool eHdsDrm::deschide(int w, int h, int pas)
{
	if (activ())
		return true;
	if (!placaCunoscuta())
		return false;
	for (int i = 0; i < 4; ++i) {
		std::string cale = "/dev/dri/card" + std::to_string(i);
		m_fd = open(cale.c_str(), O_RDWR | O_CLOEXEC);
		if (m_fd < 0)
			continue;
		cere(m_fd, DRM_IOCTL_SET_MASTER, nullptr);
		m_crtc = m_conector = m_plan_video = m_plan_meniu = 0;
		if (cauta(w, h, pas) && faTampon(m_negru, m_w, m_h, false)) {
			memset(m_negru.mem, 0, m_negru.marime);
			/* black below and the menu above it, in one change, or the screen would be black for a moment. Black: the start picture has no
			   transparency byte, over itself it would be twice as bright */
			const Dreptunghi tot = { 0, 0, m_w, m_h };
			m_atomic = pregatesteAtomic();
			const bool deodata = m_atomic && aplica(m_negru.fb, &tot, &tot, m_meniu, true);
			if (!deodata)
				faraImagine();
			struct drm_mode_set_plane s;
			memset(&s, 0, sizeof(s));
			s.plane_id = m_plan_meniu;
			s.crtc_id = m_crtc;
			s.fb_id = m_meniu;
			s.crtc_w = m_w;
			s.crtc_h = m_h;
			s.src_w = (uint32_t)m_w << 16;
			s.src_h = (uint32_t)m_h << 16;
			if (deodata || !cere(m_fd, DRM_IOCTL_MODE_SETPLANE, &s)) {
				const char *pagini = getenv("HDS_ECRAN_PAGINI");
				if (m_atomic && m_mem0 && (!pagini || *pagini != '1') && (!faTampon(m_pag[0], m_w, m_h, false) || !faTampon(m_pag[1], m_w, m_h, false))) {
					eWarning("[eHdsDrm] no memory for the pages of the menu: %m");
					stergeTampon(m_pag[0]);
				}
				eWarning("[eHdsDrm] %s: %dx%d@%d, picture on plane %u, menu (fb0) on plane %u, %s", cale.c_str(), m_w, m_h, m_hz, m_plan_video, m_plan_meniu,
					m_pag[1].mem ? "three pages" : "one page");
				return true;
			}
			eWarning("[eHdsDrm] %s: the menu layer does not start: %m", cale.c_str());
		}
		stergeTampon(m_negru);
		if (m_mem0)
			munmap(m_mem0, (size_t)m_pas0 * h);
		m_mem0 = nullptr;
		m_meniu = 0;
		close(m_fd); /* the kernel puts the frame buffer back on the screen */
		m_fd = -1;
	}
	eWarning("[eHdsDrm] no video layer on this screen: pictures are decoded and drawn by the processor, as before");
	return false;
}

bool eHdsDrm::faCadru(const Cadru &c, bool campuri, uint32_t fb[3])
{
	fb[0] = fb[1] = fb[2] = 0;
	if (m_fd < 0)
		return false;
	struct drm_prime_handle p;
	memset(&p, 0, sizeof(p));
	p.fd = c.fd;
	std::lock_guard<std::mutex> l(m_lacat); /* one handle per buffer in this file: made, used and closed without another thread in between */
	if (cere(m_fd, DRM_IOCTL_PRIME_FD_TO_HANDLE, &p) < 0)
		return false;
	for (int i = 0; i < (campuri ? 3 : 1); ++i) {
		/* a field is every second line: twice the stride, half the height, the lower one starts a line later; the chip stretches it back, so
		   an interlaced channel is shown as 50 fields a second without any work of the processor */
		int m = i ? 2 : 1;
		struct drm_mode_fb_cmd2 f;
		memset(&f, 0, sizeof(f));
		f.width = c.w;
		f.height = c.h / m;
		f.pixel_format = DRM_FORMAT_NV12;
		for (int k = 0; k < 2; ++k) {
			f.handles[k] = p.handle;
			f.pitches[k] = c.pas[k] * m;
			f.offsets[k] = c.loc[k] + (i == 2 ? c.pas[k] : 0);
		}
		if (cere(m_fd, DRM_IOCTL_MODE_ADDFB2, &f) < 0) {
			if (!i)
				break;
			continue;
		}
		fb[i] = f.fb_id;
	}
	struct drm_gem_close g;
	memset(&g, 0, sizeof(g));
	g.handle = p.handle;
	cere(m_fd, DRM_IOCTL_GEM_CLOSE, &g); /* the frame buffers keep the memory */
	return fb[0] != 0;
}

void eHdsDrm::stergeCadru(uint32_t fb[3])
{
	for (int i = 0; i < 3; ++i)
		if (fb[i] && m_fd >= 0)
			cere(m_fd, DRM_IOCTL_MODE_RMFB, &fb[i]);
	fb[0] = fb[1] = fb[2] = 0;
}

/* the numbers of the properties used in an atomic change: all of them, or only the calls of before */
bool eHdsDrm::pregatesteAtomic()
{
	struct drm_set_client_cap cap = { DRM_CLIENT_CAP_ATOMIC, 1 };
	if (cere(m_fd, DRM_IOCTL_SET_CLIENT_CAP, &cap) < 0)
		return false;
	uint64_t v;
	static const char *const s[4] = { "SRC_X", "SRC_Y", "SRC_W", "SRC_H" }, *const e[4] = { "CRTC_X", "CRTC_Y", "CRTC_W", "CRTC_H" };
	bool bun = true;
	for (int k = 0; k < 2; ++k) {
		Proprietati &p = k ? m_p_meniu : m_p_video;
		const uint32_t plan = k ? m_plan_meniu : m_plan_video;
		bun &= (p.fb = proprietate(plan, DRM_MODE_OBJECT_PLANE, "FB_ID", v)) != 0;
		bun &= (p.crtc = proprietate(plan, DRM_MODE_OBJECT_PLANE, "CRTC_ID", v)) != 0;
		for (int i = 0; i < 4; ++i) {
			bun &= (p.sursa[i] = proprietate(plan, DRM_MODE_OBJECT_PLANE, s[i], v)) != 0;
			bun &= (p.ecran[i] = proprietate(plan, DRM_MODE_OBJECT_PLANE, e[i], v)) != 0;
		}
	}
	return bun;
}

/* one change of the screen, at one vertical blanking: a picture of the film, a page of the menu, or both */
bool eHdsDrm::aplica(uint32_t fb_video, const Dreptunghi *sursa, const Dreptunghi *ecran, uint32_t fb_meniu, bool pornire)
{
	uint32_t ob[2], cate[2], pr[20];
	uint64_t val[20];
	int no = 0, n = 0;
	const Dreptunghi tot = { 0, 0, m_w, m_h };
	auto pune = [&](uint32_t plan, const Proprietati &p, uint32_t fb, const Dreptunghi *s, const Dreptunghi *e) {
		const int de_la = n;
		if (fb) { /* 0 = the same picture, in another place */
			pr[n] = p.fb;
			val[n++] = fb;
		}
		if (s) {
			const int sv[4] = { s->x, s->y, s->w, s->h }, ev[4] = { e->x, e->y, e->w, e->h };
			if (fb) {
				pr[n] = p.crtc;
				val[n++] = m_crtc;
			}
			for (int i = 0; i < 4; ++i) {
				pr[n] = p.sursa[i];
				val[n++] = (uint64_t)(uint32_t)sv[i] << 16;
				pr[n] = p.ecran[i];
				val[n++] = (uint64_t)(int64_t)ev[i];
			}
		}
		ob[no] = plan;
		cate[no++] = n - de_la;
	};
	if (sursa)
		pune(m_plan_video, m_p_video, fb_video, sursa, ecran);
	if (fb_meniu)
		pune(m_plan_meniu, m_p_meniu, fb_meniu, pornire ? &tot : nullptr, &tot);
	struct drm_mode_atomic a;
	memset(&a, 0, sizeof(a));
	a.count_objs = no;
	a.objs_ptr = (uintptr_t)ob;
	a.count_props_ptr = (uintptr_t)cate;
	a.props_ptr = (uintptr_t)pr;
	a.prop_values_ptr = (uintptr_t)val;
	return !cere(m_fd, DRM_IOCTL_MODE_ATOMIC, &a);
}

bool eHdsDrm::pagini(uint8_t *mem[PAGINI], int pas[PAGINI]) const
{
	if (!m_pag[1].mem)
		return false;
	mem[0] = m_mem0;
	pas[0] = m_pas0;
	for (int i = 1; i < PAGINI; ++i) {
		mem[i] = m_pag[i - 1].mem;
		pas[i] = m_pag[i - 1].pas;
	}
	return true;
}

void eHdsDrm::asteaptaStingerea()
{
	union drm_wait_vblank v;
	memset(&v, 0, sizeof(v));
	v.request.type = (enum drm_vblank_seq_type)(_DRM_VBLANK_RELATIVE | (m_nr_crtc << _DRM_VBLANK_HIGH_CRTC_SHIFT));
	v.request.sequence = 1;
	if (m_fd < 0 || cere(m_fd, DRM_IOCTL_WAIT_VBLANK, &v) < 0)
		usleep(16000);
}

int eHdsDrm::panaLaStingere()
{
	union drm_wait_vblank v;
	memset(&v, 0, sizeof(v));
	v.request.type = (enum drm_vblank_seq_type)(_DRM_VBLANK_RELATIVE | (m_nr_crtc << _DRM_VBLANK_HIGH_CRTC_SHIFT));
	const int pas = 1000000 / (m_hz > 0 ? m_hz : 60);
	struct timespec t;
	if (m_fd < 0 || cere(m_fd, DRM_IOCTL_WAIT_VBLANK, &v) < 0 || clock_gettime(CLOCK_MONOTONIC, &t) < 0)
		return pas;
	int64_t trecut = (t.tv_sec - (int64_t)v.reply.tval_sec) * 1000000 + t.tv_nsec / 1000 - v.reply.tval_usec;
	return trecut < 0 || trecut > pas ? pas : (int)(pas - trecut) + 500;
}

void eHdsDrm::fereastra(const Dreptunghi *r)
{
	std::lock_guard<std::mutex> l(m_lacat_pagina);
	Dreptunghi n = { 0, 0, 0, 0 };
	if (r) {
		n.x = r->x < 0 ? 0 : r->x & ~1;
		n.y = r->y < 0 ? 0 : r->y;
		n.w = (r->x + r->w > m_w ? m_w - n.x : r->x + r->w - n.x) & ~1;
		n.h = r->y + r->h > m_h ? m_h - n.y : r->y + r->h - n.y;
		if (n.w < 16 || n.h < 16)
			n = Dreptunghi{ 0, 0, 0, 0 };
	}
	if (!memcmp(&n, &m_fereastra_noua, sizeof(n)))
		return;
	m_fereastra_noua = n;
	++m_cereri;
	m_ora_cererii = std::chrono::steady_clock::now();
}

unsigned eHdsDrm::cereri()
{
	std::lock_guard<std::mutex> l(m_lacat_pagina);
	return m_cereri;
}

/* with m_lacat_pagina: the last rectangle asked for is used from now on, if the page that goes to the screen was drawn after the request */
bool eHdsDrm::puneFereastra(unsigned cereri)
{
	if (m_cereri_puse == m_cereri || (int)(cereri - m_cereri) < 0)
		return false;
	m_cereri_puse = m_cereri;
	m_fereastra = m_fereastra_noua;
	return true;
}

/* where the picture goes: its own proportions on the whole screen, then all of that, black bars too, made as small as the window */
void eHdsDrm::aseaza(Dreptunghi &sursa, Dreptunghi &ecran, uint64_t lat, uint64_t ina) const
{
	Dreptunghi r = { 0, 0, m_w, m_h };
	if (!lat || !ina) {
		ecran = r;
		return;
	}
	if (lat * r.h > ina * r.w) {
		int h = (int)(ina * r.w / lat) & ~1;
		if (r.h - h > 8) { /* a few lines of difference (1088/1080, 16:9 written in round numbers) are not bars */
			r.y = (r.h - h) / 2;
			r.h = h;
		}
	} else {
		int w = (int)(lat * r.h / ina) & ~1;
		if (r.w - w > 16) {
			r.x = (r.w - w) / 2;
			r.w = w;
		}
	}
	if (m_fereastra.w) {
		const Dreptunghi &f = m_fereastra;
		int x1 = f.x + (r.x + r.w) * f.w / m_w, y1 = f.y + (r.y + r.h) * f.h / m_h;
		r.x = f.x + r.x * f.w / m_w;
		r.y = f.y + r.y * f.h / m_h;
		r.w = (x1 - r.x) & ~1;
		r.h = y1 - r.y;
		/* the chip makes a picture at most 8 times smaller: of a larger one only the middle is seen */
		if (sursa.w > r.w * 8) {
			sursa.x += (sursa.w - r.w * 8) / 2 & ~1;
			sursa.w = r.w * 8;
		}
		if (sursa.h > r.h * 8) {
			sursa.y += (sursa.h - r.h * 8) / 2 & ~1;
			sursa.h = r.h * 8;
		}
	}
	ecran = r;
}

bool eHdsDrm::arataPagina(int nr, unsigned cereri)
{
	if (!m_pag[1].fb)
		return false;
	const uint32_t fb = nr ? m_pag[nr - 1].fb : m_meniu;
	{
		std::unique_lock<std::mutex> l(m_lacat_pagina);
		auto acum = std::chrono::steady_clock::now();
		/* with a picture at every blanking a change of our own would take the place of one of them */
		if (acum - m_ultima_poza < std::chrono::milliseconds(30) && m_ultima_poza - m_penultima_poza < std::chrono::milliseconds(26)) {
			m_ceruta = nr;
			m_ceruta_cereri = cereri;
			if (m_luata.wait_for(l, std::chrono::milliseconds(45), [this] { return m_ceruta < 0; }))
				return true;
			m_ceruta = -1;
		}
	}
	std::lock_guard<std::mutex> e(m_lacat_ecran);
	bool mutata;
	{
		std::lock_guard<std::mutex> l(m_lacat_pagina);
		mutata = puneFereastra(cereri);
	}
	if (mutata && m_lat) {
		Dreptunghi sursa = m_sursa, ecran;
		aseaza(sursa, ecran, m_lat, m_ina);
		if (aplica(0, &sursa, &ecran, fb))
			return true;
		eWarning("[eHdsDrm] the picture does not go into %d,%d %dx%d: %m", ecran.x, ecran.y, ecran.w, ecran.h);
	}
	return aplica(0, nullptr, nullptr, fb);
}

bool eHdsDrm::arata(uint32_t fb, const Dreptunghi &sursa, uint64_t lat, uint64_t ina)
{
	std::lock_guard<std::mutex> ec(m_lacat_ecran);
	int pagina;
	{
		std::lock_guard<std::mutex> l(m_lacat_pagina);
		pagina = m_atomic ? m_ceruta : -1;
		if (pagina >= 0)
			puneFereastra(m_ceruta_cereri);
		if (std::chrono::steady_clock::now() - m_ora_cererii > std::chrono::milliseconds(150))
			puneFereastra(m_cereri);
	}
	Dreptunghi s = sursa, e;
	aseaza(s, e, lat, ina);
	if (m_atomic) {
		bool bun = aplica(fb, &s, &e, pagina < 0 ? 0 : pagina ? m_pag[pagina - 1].fb : m_meniu);
		if (bun) {
			m_sursa = sursa;
			m_lat = lat;
			m_ina = ina;
		}
		std::lock_guard<std::mutex> l(m_lacat_pagina);
		if (lat) {
			m_penultima_poza = m_ultima_poza;
			m_ultima_poza = std::chrono::steady_clock::now();
		}
		if (bun && pagina >= 0 && m_ceruta == pagina) {
			m_ceruta = -1;
			m_luata.notify_all();
		}
		if (bun)
			return true;
	}
	return punePlan(fb, s, e);
}

/* the call of before the atomic ones */
bool eHdsDrm::punePlan(uint32_t fb, const Dreptunghi &sursa, const Dreptunghi &ecran)
{
	struct drm_mode_set_plane s;
	memset(&s, 0, sizeof(s));
	s.plane_id = m_plan_video;
	s.crtc_id = m_crtc;
	s.fb_id = fb;
	s.crtc_x = ecran.x;
	s.crtc_y = ecran.y;
	s.crtc_w = ecran.w;
	s.crtc_h = ecran.h;
	s.src_x = (uint32_t)sursa.x << 16;
	s.src_y = (uint32_t)sursa.y << 16;
	s.src_w = (uint32_t)sursa.w << 16;
	s.src_h = (uint32_t)sursa.h << 16;
	return !cere(m_fd, DRM_IOCTL_MODE_SETPLANE, &s);
}

void eHdsDrm::faraImagine()
{
	if (m_fd < 0)
		return;
	Dreptunghi tot = { 0, 0, m_w, m_h };
	if (m_negru.fb)
		arata(m_negru.fb, tot, 0, 0);
}

void eHdsDrm::potriveste(int fps_n, int fps_d)
{
	if (m_fd < 0 || fps_n <= 0 || fps_d <= 0 || !m_conector || !m_negru.fb)
		return;
	double fps = (double)fps_n / fps_d;
	int vrem = (fps > 24.5 && fps < 25.5) || (fps > 49 && fps < 51) ? 50 : fps > 29 ? 60 : 0;
	if (!vrem || m_hz == vrem || (vrem == 60 && m_hz == 59))
		return;
	std::vector<struct drm_mode_modeinfo> moduri(128);
	struct drm_mode_get_connector k;
	memset(&k, 0, sizeof(k));
	k.connector_id = m_conector;
	k.count_modes = moduri.size();
	k.modes_ptr = (uintptr_t)moduri.data();
	if (cere(m_fd, DRM_IOCTL_MODE_GETCONNECTOR, &k) < 0)
		return;
	for (size_t i = 0; i < k.count_modes && i < moduri.size(); ++i) {
		const struct drm_mode_modeinfo &m = moduri[i];
		if (m.hdisplay != m_w || m.vdisplay != m_h || (m.flags & DRM_MODE_FLAG_INTERLACE) || (int)m.vrefresh != vrem)
			continue;
		struct drm_mode_crtc c;
		memset(&c, 0, sizeof(c));
		c.crtc_id = m_crtc;
		c.fb_id = m_negru.fb;
		c.set_connectors_ptr = (uintptr_t)&m_conector;
		c.count_connectors = 1;
		c.mode = m;
		c.mode_valid = 1;
		if (!cere(m_fd, DRM_IOCTL_MODE_SETCRTC, &c)) {
			m_hz = vrem;
			eWarning("[eHdsDrm] screen at %d Hz for %d/%d pictures a second", m_hz, fps_n, fps_d);
		} else
			eWarning("[eHdsDrm] %d Hz refused: %m", vrem);
		return;
	}
}

#else /* no DRM headers (Windows): never active */
bool eHdsDrm::deschide(int, int, int) { return false; }
bool eHdsDrm::cauta(int, int, int) { return false; }
int eHdsDrm::proprietate(uint32_t, uint32_t, const char *, uint64_t &) { return 0; }
bool eHdsDrm::faCadru(const Cadru &, bool, uint32_t fb[3]) { fb[0] = fb[1] = fb[2] = 0; return false; }
void eHdsDrm::stergeCadru(uint32_t[3]) {}
bool eHdsDrm::arata(uint32_t, const Dreptunghi &, uint64_t, uint64_t) { return false; }
void eHdsDrm::fereastra(const Dreptunghi *) {}
unsigned eHdsDrm::cereri() { return 0; }
void eHdsDrm::faraImagine() {}
bool eHdsDrm::faTampon(Tampon &, uint32_t, uint32_t, bool) { return false; }
void eHdsDrm::stergeTampon(Tampon &) {}
void eHdsDrm::potriveste(int, int) {}
bool eHdsDrm::arataPagina(int, unsigned) { return false; }
bool eHdsDrm::pagini(uint8_t *[PAGINI], int [PAGINI]) const { return false; }
void eHdsDrm::asteaptaStingerea() {}
int eHdsDrm::panaLaStingere() { return 20000; }
bool eHdsDrm::pregatesteAtomic() { return false; }
bool eHdsDrm::aplica(uint32_t, const Dreptunghi *, const Dreptunghi *, uint32_t, bool) { return false; }
#endif
