/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/base/eerror.h>
#include <lib/base/hdsjurnal.h>
#include <lib/base/filepush.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/pmt.h>
#include <lib/dvb/sec.h>
#include <lib/dvb/specs.h>
#include <lib/dvb/hdscedare.h>
#include <lib/dvb/hdsunicable.h>
#include <lib/dvb/hdsvtuner.h>

#include <algorithm>
#include <vector>

#include <errno.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#if defined(__sh__)
#include <linux/dvb/dmx.h>

static void hdsSparkPrimeDemux()
{
	for (int nr = 0; nr < 2; ++nr)
	{
		char path[64];
		snprintf(path, sizeof(path), "/dev/dvb/adapter0/demux%d", nr);
		int fd = open(path, O_RDWR | O_CLOEXEC);
		if (fd < 0)
		{
			eDebug("[hdsdemux] prime demux%d: open failed (%m)", nr);
			continue;
		}
		dmx_pes_filter_params pes = {};
		pes.pid = 0x1fff;
		pes.input = DMX_IN_FRONTEND;
		pes.output = DMX_OUT_DECODER;
		pes.pes_type = DMX_PES_VIDEO0;
		pes.flags = DMX_IMMEDIATE_START;
		int res = ioctl(fd, DMX_SET_PES_FILTER, &pes);
		eDebug("[hdsdemux] prime demux%d: PES result=%d errno=%d", nr, res, res < 0 ? errno : 0);
		res = ioctl(fd, DMX_STOP);
		eDebug("[hdsdemux] prime demux%d: STOP result=%d errno=%d", nr, res, res < 0 ? errno : 0);
		close(fd);
	}
}
#endif

DEFINE_REF(eDVBRegisteredFrontend);
DEFINE_REF(eDVBRegisteredDemux);

DEFINE_REF(eDVBAllocatedFrontend);

namespace {
struct HdsFbcChain {
	eDVBRegisteredFrontend *get(eDVBRegisteredFrontend *n, int key) {
		long value = -1; n->m_frontend->getData(key, value);
		return value == -1 ? 0 : (eDVBRegisteredFrontend*)value;
	}
	eDVBRegisteredFrontend *prev(eDVBRegisteredFrontend *n) { return get(n, eDVBFrontend::LINKED_PREV_PTR); }
	eDVBRegisteredFrontend *next(eDVBRegisteredFrontend *n) { return get(n, eDVBFrontend::LINKED_NEXT_PTR); }
	void prev(eDVBRegisteredFrontend *n, eDVBRegisteredFrontend *v) { n->m_frontend->setData(eDVBFrontend::LINKED_PREV_PTR, v ? (long)v : -1); }
	void next(eDVBRegisteredFrontend *n, eDVBRegisteredFrontend *v) { n->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, v ? (long)v : -1); }
	void root(eDVBRegisteredFrontend *n, int slot) { n->m_frontend->hdsFbcRootSlot = slot; }
	int slot(eDVBRegisteredFrontend *n) { return n->m_frontend->getSlotID(); }
};
struct HdsFbcProc {
	bool read(int id, int key, int &value) {
		char path[100]; if (id < 0 || id >= 64) return false;
		snprintf(path, sizeof(path), "/proc/stb/frontend/%d/%s", id, key ? "fbc_link" : "fbc_connect");
		FILE *f = fopen(path, "r"); if (!f) return false;
		bool ok = fscanf(f, "%d", &value) == 1; fclose(f); return ok;
	}
	bool write(int id, int key, int value) {
		char path[100]; if (id < 0 || id >= 64) return false;
		snprintf(path, sizeof(path), "/proc/stb/frontend/%d/%s", id, key ? "fbc_link" : "fbc_connect");
		FILE *f = fopen(path, "w"); if (!f) return false;
		bool ok = fprintf(f, "%d", value) > 0;
		return fclose(f) == 0 && ok;
	}
};
}

eDVBAllocatedFrontend::eDVBAllocatedFrontend(eDVBRegisteredFrontend *fe, eDVBRegisteredFrontend *root, int root_index): m_fe(fe), m_hds_root(0)
{
	if (root) {
		HdsFbcProc io; HdsFbcChain chain;
		if ((!fe->m_frontend->is_simulate() && !hdsfbclease::route(io, fe->m_frontend->getDVBID(), root_index, m_hds_route))
			|| !hdsfbclease::attach(fe, root, chain)) {
			hdsfbclease::restore(io, fe->m_frontend->getDVBID(), m_hds_route);
			if (m_hds_route.saved) fe->m_frontend->hdsFbcAutoMask = 0;
			m_fe = 0;
			eWarning("[HdsFbc] allocation route refused: slot=%d root=%d", chain.slot(fe), chain.slot(root));
			return;
		}
		m_hds_root = root;
		eDebug("[HdsFbc] lease: slot=%d root=%d input=%d", chain.slot(fe), chain.slot(root), root_index);
	}
	m_fe->inc_use();
}

eDVBAllocatedFrontend::~eDVBAllocatedFrontend()
{
	if (!m_fe) return;
	if (m_hds_raw)
		get().hdsRawReleased(hdsjurnal::monotonMs());
	if (m_hds_root) {
		HdsFbcProc io; HdsFbcChain chain;
		m_fe->m_frontend->hdsFbcLeaseStop();
		hdsfbclease::detach(m_fe, chain);
		if (!hdsfbclease::restore(io, m_fe->m_frontend->getDVBID(), m_hds_route)) {
			m_fe->m_frontend->hdsFbcAutoMask = 0;
			eWarning("[HdsFbc] lease restore failed: slot=%d, automatic routing disabled", chain.slot(m_fe));
		}
		eDebug("[HdsFbc] released: slot=%d root=%d", chain.slot(m_fe), chain.slot(m_hds_root));
	}
	m_fe->dec_use();
}

DEFINE_REF(eDVBAllocatedDemux);

eDVBAllocatedDemux::eDVBAllocatedDemux(eDVBRegisteredDemux *demux): m_demux(demux)
{
	m_demux->m_inuse++;
}

eDVBAllocatedDemux::~eDVBAllocatedDemux()
{
	if (!--m_demux->m_inuse) m_demux->m_hds_speech = false;
}

DEFINE_REF(eDVBResourceManager);

eDVBResourceManager *eDVBResourceManager::instance;

RESULT eDVBResourceManager::getInstance(ePtr<eDVBResourceManager> &ptr)
{
	if (instance)
	{
		ptr = instance;
		return 0;
	}
	return -1;
}

int eDVBResourceManager::adapterForDemux(const iDVBDemux *demux)
{
	// Demux numbers are local to each adapter. Match the actual device without downcasting.
	if (instance && demux)
		for (auto i = instance->m_demux.begin(); i != instance->m_demux.end(); ++i)
			if (i->m_demux == demux)
				return i->m_demux->getAdapterNumber();
	return -1;
}

ePtr<eDVBResourceManager> NewResourceManagerPtr(void)
{
	ePtr<eDVBResourceManager> ptr;
	eDVBResourceManager::getInstance(ptr);
	return ptr;
}

eDVBResourceManager::eDVBResourceManager()
	:m_releaseCachedChannelTimer(eTimer::create(eApp)), m_zap_query(0)
{
	avail = 1;
	busy = 0;
	m_sec = new eDVBSatelliteEquipmentControl(m_frontend, m_simulate_frontend);

	if (!instance)
		instance = this;

		/* search available adapters... */

		// add linux devices
#if defined(__sh__)
	hdsSparkPrimeDemux();
#endif
		/* vtuner bridge (lib/dvb/hdsvtuner.cpp, as in enigma2 OE-Alliance): first USB tuners (adapter1..N), linked to vtuner, which
		   create virtual frontends on adapter0; only then adapter0, with the board's frontends and the virtual ones.
		   Without a stick in the port, the order and adapters remain as before (adapter0, then 1..N which are not USB). */
#if HDS_CALCULATOR
	/* LNX3112A: a computer has no board and no vtuner. Every card or stick is an adapter of the kernel with its own frontends and demux, so each of them is used
	   as it is, also when adapter0 is missing (a stick taken out and put back can come as adapter1). */
	for (int num_adapter = 0; num_adapter < 32; ++num_adapter)
		if (eDVBAdapterLinux::exist(num_adapter))
			addAdapter(new eDVBAdapterLinux(num_adapter));
#else
	if (eDVBAdapterLinux::exist(0))
	{
		std::vector<int> other_adapters;
		for (int num_adapter = 1; eDVBAdapterLinux::exist(num_adapter); num_adapter++)
		{
			if (eDVBAdapterLinux::isusb(num_adapter))
				addAdapter(new eDVBUsbAdapter(num_adapter));
			else
				other_adapters.push_back(num_adapter);
		}
		addAdapter(new eDVBAdapterLinux(0));
		for (size_t k = 0; k < other_adapters.size(); ++k)
			addAdapter(new eDVBAdapterLinux(other_adapters[k]));
	}
#endif
	eDVBUsbAdapter::scrieLista();

	int fd = open("/proc/stb/info/model", O_RDONLY);
	char tmp[255];
	int rd = fd >= 0 ? read(fd, tmp, 255) : 0;
	if (fd >= 0)
		close(fd);

	if (!strncmp(tmp, "dm7025\n", rd))
		m_boxtype = DM7025;
	else if (!strncmp(tmp, "dm8000\n", rd))
		m_boxtype = DM8000;
	else if (!strncmp(tmp, "dm800\n", rd))
		m_boxtype = DM800;
	else if (!strncmp(tmp, "dm500hd\n", rd))
		m_boxtype = DM500HD;
	else if (!strncmp(tmp, "dm800se\n", rd))
		m_boxtype = DM800SE;
	else if (!strncmp(tmp, "dm7020hd\n", rd))
		m_boxtype = DM7020HD;
	else {
		eDebug("boxtype detection via /proc/stb/info not possible... use fallback via demux count!\n");
		if (m_demux.size() == 3)
			m_boxtype = DM800;
		else if (m_demux.size() < 5)
			m_boxtype = DM7025;
		else
			m_boxtype = DM8000;
	}

	eDebug("found %zd adapter, %zd frontends(%zd sim) and %zd demux, boxtype %d",
		m_adapter.size(), m_frontend.size(), m_simulate_frontend.size(), m_demux.size(), m_boxtype);
#if HDS_CALCULATOR
	eDebug("[hdsdemux] demux choice for a computer: a tuner shares its demux, playback takes the last free one (boxtype not used)");
#endif
#if HAVE_HISILICON || defined(__sh__)
#if defined(__sh__)
	eDebug("[hdsdemux] demux choice for spark: tuners from the first free demux, playback from the last (boxtype not used)");
#else
	eDebug("[hdsdemux] demux choice for HiSilicon: tuners from the first free demux, playback from the last (boxtype not used)");
#endif
#endif

	eDVBCAService::registerChannelCallback(this);

	CONNECT(m_releaseCachedChannelTimer->timeout, eDVBResourceManager::releaseCachedChannel);
}

void eDVBResourceManager::feStateChanged()
{
	int mask=0;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_frontend.begin()); i != m_frontend.end(); ++i)
		if (i->m_inuse)
			mask |= ( 1 << i->m_frontend->getSlotID() );
	/* emit */ frontendUseMaskChanged(mask);
}

DEFINE_REF(eDVBAdapterLinux);
eDVBAdapterLinux::eDVBAdapterLinux(int nr, bool scan): m_nr(nr)
{
	if (scan)
		scanDevices();
}

void eDVBAdapterLinux::scanDevices()
{
		// scan frontends
	int num_fe = 0;
#if HDS_CALCULATOR
	/* the frontends of the computer are counted over all the adapters, in the same order as NimManager.hdsNimuriPC: on two cards both are frontend0 */
	static int s_hds_total_fe = 0;
	const int hds_first_fe = s_hds_total_fe;
#endif

	eDebug("scanning for frontends..");
	while (1)
	{
		char filename[128];
#if HAVE_DVB_API_VERSION < 3
		struct stat s;
		sprintf(filename, "/dev/dvb/card%d/frontend%d", m_nr, num_fe);
		if (stat(filename, &s))
			break;
#else
		/* node in /dev or entry in /sys: the virtual frontend created just now by vtuner (USB bridge) might not
		   have the node yet */
		if (!hdsvtuner::frontendExista("", m_nr, num_fe))
			break;
		sprintf(filename, "/dev/dvb/adapter%d/frontend%d", m_nr, num_fe);
#endif
		eDVBFrontend *fe;
			/* vtuner bridge: the virtual frontend is tuned via the real USB frontend */
		const char *device = NULL;
		std::map<std::string, std::string>::iterator mapped = mappedFrontendName.find(filename);
		if (mapped != mappedFrontendName.end())
		{
			device = mapped->second.c_str();
			eDebug("frontend %d de pe adapter%d: tunerul USB %s", num_fe, m_nr, device);
		}

		{
			int ok = 0;
			fe = new eDVBFrontend(m_nr, num_fe, ok, true, NULL, device);
#if HDS_CALCULATOR
			fe->setHdsNumar(hds_first_fe + num_fe);
#endif
			if (ok)
				m_simulate_frontend.push_back(ePtr<eDVBFrontend>(fe));
		}

		{
			int ok = 0;
			fe = new eDVBFrontend(m_nr, num_fe, ok, false, fe, device);
#if HDS_CALCULATOR
			fe->setHdsNumar(hds_first_fe + num_fe);
#endif
			if (ok)
				m_frontend.push_back(ePtr<eDVBFrontend>(fe));
		}
		++num_fe;
	}
#if HDS_CALCULATOR
	s_hds_total_fe += num_fe;
#endif
		/* vtuner bridge: the board's vtuner driver put the virtual frontend on a different index than expected */
	for (std::map<std::string, std::string>::iterator m = mappedFrontendName.begin(); m != mappedFrontendName.end(); ++m)
	{
		int a = -1, f = -1;
		if (sscanf(m->first.c_str(), "/dev/dvb/adapter%d/frontend%d", &a, &f) == 2 && a == m_nr && f >= num_fe)
			eWarning("[eDVBUsbAdapter] frontend-ul virtual %s nu a aparut (adapter%d are %d frontend-uri); tunerul USB %s nu se foloseste",
				m->first.c_str(), m_nr, num_fe, m->second.c_str());
	}

		// scan demux
	int num_demux = 0;
	while (1)
	{
		struct stat s;
		char filename[128];
#if HAVE_DVB_API_VERSION < 3
		sprintf(filename, "/dev/dvb/card%d/demux%d", m_nr, num_demux);
#else
		sprintf(filename, "/dev/dvb/adapter%d/demux%d", m_nr, num_demux);
#endif
		if (stat(filename, &s))
			break;
		ePtr<eDVBDemux> demux;

		demux = new eDVBDemux(m_nr, num_demux);
		m_demux.push_back(demux);

		++num_demux;
	}
}

int eDVBAdapterLinux::getNumDemux()
{
	return m_demux.size();
}

RESULT eDVBAdapterLinux::getDemux(ePtr<eDVBDemux> &demux, int nr)
{
	eSmartPtrList<eDVBDemux>::iterator i(m_demux.begin());
	while (nr && (i != m_demux.end()))
	{
		--nr;
		++i;
	}

	if (i != m_demux.end())
		demux = *i;
	else
		return -1;

	return 0;
}

int eDVBAdapterLinux::getNumFrontends()
{
	return m_frontend.size();
}

RESULT eDVBAdapterLinux::getFrontend(ePtr<eDVBFrontend> &fe, int nr, bool simulate)
{
	eSmartPtrList<eDVBFrontend>::iterator i(simulate ? m_simulate_frontend.begin() : m_frontend.begin());
	while (nr && (i != m_frontend.end()))
	{
		--nr;
		++i;
	}

	if (i != m_frontend.end())
		fe = *i;
	else
		return -1;

	return 0;
}

int eDVBAdapterLinux::exist(int nr)
{
	struct stat s;
	char filename[128];
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d", nr);
#else
	sprintf(filename, "/dev/dvb/adapter%d", nr);
#endif
	if (!stat(filename, &s))
		return 1;
	return 0;
}

eDVBResourceManager::~eDVBResourceManager()
{
	if (instance == this)
		instance = 0;
}

void eDVBResourceManager::addAdapter(iDVBAdapter *adapter)
{
	int num_fe = adapter->getNumFrontends();
	int num_demux = adapter->getNumDemux();

	m_adapter.push_back(adapter);

	int i;
	for (i=0; i<num_demux; ++i)
	{
		ePtr<eDVBDemux> demux;
		if (!adapter->getDemux(demux, i))
			m_demux.push_back(new eDVBRegisteredDemux(demux, adapter));
	}

	ePtr<eDVBRegisteredFrontend> prev_dvbt_frontend;
	for (i=0; i<num_fe; ++i)
	{
		ePtr<eDVBFrontend> frontend;
		if (!adapter->getFrontend(frontend, i))
		{
			int frontendType=0;
			frontend->getFrontendType(frontendType);
			eDVBRegisteredFrontend *new_fe = new eDVBRegisteredFrontend(frontend, adapter);
			CONNECT(new_fe->stateChanged, eDVBResourceManager::feStateChanged);
			m_frontend.push_back(new_fe);
			frontend->setSEC(m_sec);
			// we must link all dvb-t frontends ( for active antenna voltage )
			if (frontendType == iDVBFrontend::feTerrestrial)
			{
				if (prev_dvbt_frontend)
				{
					prev_dvbt_frontend->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, (long)new_fe);
					frontend->setData(eDVBFrontend::LINKED_PREV_PTR, (long)&(*prev_dvbt_frontend));
				}
				prev_dvbt_frontend = new_fe;
			}
		}
	}

	prev_dvbt_frontend = 0;
	for (i=0; i<num_fe; ++i)
	{
		ePtr<eDVBFrontend> frontend;
		if (!adapter->getFrontend(frontend, i, true))
		{
			int frontendType=0;
			frontend->getFrontendType(frontendType);
			eDVBRegisteredFrontend *new_fe = new eDVBRegisteredFrontend(frontend, adapter);
//			CONNECT(new_fe->stateChanged, eDVBResourceManager::feStateChanged);
			m_simulate_frontend.push_back(new_fe);
			frontend->setSEC(m_sec);
			// we must link all dvb-t frontends ( for active antenna voltage )
			if (frontendType == iDVBFrontend::feTerrestrial)
			{
				if (prev_dvbt_frontend)
				{
					prev_dvbt_frontend->m_frontend->setData(eDVBFrontend::LINKED_NEXT_PTR, (long)new_fe);
					frontend->setData(eDVBFrontend::LINKED_PREV_PTR, (long)&(*prev_dvbt_frontend));
				}
				prev_dvbt_frontend = new_fe;
			}
		}
	}

}

PyObject *eDVBResourceManager::setFrontendSlotInformations(ePyObject list)
{
	if (!PyList_Check(list))
	{
		PyErr_SetString(PyExc_Exception, "eDVBResourceManager::setFrontendSlotInformations argument should be a python list");
		return NULL;
	}
	unsigned int assigned=0;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_frontend.begin()); i != m_frontend.end(); ++i)
	{
		int pos=0;
		while (pos < PyList_Size(list)) {
			ePyObject obj = PyList_GET_ITEM(list, pos++);
			if (!i->m_frontend->setSlotInfo(obj))
				continue;
			++assigned;
			break;
		}
	}
	if (assigned != m_frontend.size()) {
		char blasel[256];
		snprintf(blasel, sizeof(blasel), "eDVBResourceManager::setFrontendSlotInformations .. assigned %u socket informations, but %zu registered frontends!",
			assigned, m_frontend.size());
		PyErr_SetString(PyExc_Exception, blasel);
		return NULL;
	}
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_simulate_frontend.begin()); i != m_simulate_frontend.end(); ++i)
	{
		int pos=0;
		while (pos < PyList_Size(list)) {
			ePyObject obj = PyList_GET_ITEM(list, pos++);
			if (!i->m_frontend->setSlotInfo(obj))
				continue;
			break;
		}
	}
	Py_RETURN_NONE;
}

void eDVBResourceManager::setHdsTipuriAlese(int slot, int masca)
{
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_frontend.begin()); i != m_frontend.end(); ++i)
		if (i->m_frontend->getSlotID() == slot)
			i->m_frontend->setHdsTipuriAlese(masca);
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_simulate_frontend.begin()); i != m_simulate_frontend.end(); ++i)
		if (i->m_frontend->getSlotID() == slot)
			i->m_frontend->setHdsTipuriAlese(masca);
}

void eDVBResourceManager::setHdsFbcAuto(int slot, int roots)
{
	for (int simulation = 0; simulation < 2; ++simulation) {
		eSmartPtrList<eDVBRegisteredFrontend> &all = simulation ? m_simulate_frontend : m_frontend;
		for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(all.begin()); i != all.end(); ++i)
			if (i->m_frontend->getSlotID() == slot)
				i->m_frontend->hdsFbcAutoMask = roots > 0 ? roots : 0;
	}
}

bool eDVBResourceManager::hdsFbcAutoOcupat()
{
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_frontend.begin()); i != m_frontend.end(); ++i)
		if (i->m_inuse && i->m_frontend->hdsFbcRootSlot >= 0) return true;
	return false;
}

int eDVBResourceManager::hdsFbcScor(eDVBRegisteredFrontend *frontend, ePtr<iDVBFrontendParameters> &feparm, bool simulate, eDVBRegisteredFrontend *&root, int &root_index)
{
	eSmartPtrList<eDVBRegisteredFrontend> &frontends = simulate ? m_simulate_frontend : m_frontend;
	int c = frontend->m_frontend->isCompatibleWith(feparm);
	root = 0;
	root_index = -1;
	if (!frontend->m_inuse && frontend->m_frontend->hdsFbcAutoMask) {
		c = 0;
		HdsFbcChain chain;
		// canAllocateChannel temporarily lowers the use count of the current zap service.
		const int old_root = frontend->m_frontend->hdsFbcRootSlot;
		eDVBRegisteredFrontend *old_prev = chain.prev(frontend), *old_next = chain.next(frontend);
		if (old_root >= 0) hdsfbclease::detach(frontend, chain);
		int first = frontend->m_frontend->getDVBID(), count = 0;
		for (eSmartPtrList<eDVBRegisteredFrontend>::iterator r(frontends.begin()); r != frontends.end(); ++r)
			if (frontend->m_frontend->hdsSameFbcSet(*r->m_frontend)) {
				first = std::min(first, r->m_frontend->getDVBID()); ++count;
			}
		for (eSmartPtrList<eDVBRegisteredFrontend>::iterator r(frontends.begin()); count == 8 && r != frontends.end(); ++r) {
			int slot = r->m_frontend->getSlotID();
			if (slot < 0 || slot >= 31 || !(frontend->m_frontend->hdsFbcAutoMask & (1 << slot))
				|| !frontend->m_frontend->hdsSameFbcSet(*r->m_frontend)) continue;
			if (!hdsfbclease::attach(frontend, (eDVBRegisteredFrontend*)*r, chain)) continue;
			int score = frontend->m_frontend->isCompatibleWith(feparm);
			hdsfbclease::detach(frontend, chain);
			if (score > c) { c = score; root = *r; root_index = r->m_frontend->getDVBID() - first; }
		}
		if (old_root >= 0) {
			chain.prev(frontend, old_prev); chain.next(frontend, old_next); chain.root(frontend, old_root);
			if (old_prev) chain.next(old_prev, frontend);
			if (old_next) chain.prev(old_next, frontend);
		}
	}

	return c;
}

RESULT eDVBResourceManager::allocateFrontend(ePtr<eDVBAllocatedFrontend> &fe, ePtr<iDVBFrontendParameters> &feparm, bool simulate)
{
	eSmartPtrList<eDVBRegisteredFrontend> &frontends = simulate ? m_simulate_frontend : m_frontend;
	ePtr<eDVBRegisteredFrontend> best;
	eDVBRegisteredFrontend *best_root = 0;
	int best_root_index = -1;
	int bestval = 0;
	int foundone = 0;
	bool best_preferred = false;
	const int preferred_tuner = getPreferredTuner();
	eDVBFrontendParametersSatellite sat;
	eDVBSatelliteEquipmentControl *sec = frontends.size() > 1 && !feparm->getDVBS(sat)
		? eDVBSatelliteEquipmentControl::getInstance() : 0;
	bool best_move = false, any_move = false;
	int busy = 0, available = 0;
	unsigned int busy_mask = 0;

	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(frontends.begin()); i != frontends.end(); ++i)
	{
		eDVBRegisteredFrontend *root = 0;
		int root_index = -1;
		int c = hdsFbcScor(*i, feparm, simulate, root, root_index);

		if (c)	/* if we have at least one frontend which is compatible with the source, flag this. */
			foundone = 1;

		const int slot = i->m_frontend->getSlotID();
		if (i->m_inuse)
		{
			++busy;
			if (slot >= 0 && slot < 32)
				busy_mask |= 1U << slot;
			continue;
		}
		if (c <= 0)
			continue;

		++available;
		const bool preferred = slot == preferred_tuner;
		bool move = false;
		if (sec)
		{
			// Recreate the temporary link used for scoring, never a hardware lease.
			HdsFbcChain chain;
			eDVBRegisteredFrontend *candidate = *i;
			const int input = root ? chain.slot(root) : slot;
			if (input >= 0 && input < 32 && (!root || hdsfbclease::attach(candidate, root, chain)))
			{
				move = sec->hdsMayMove(sat, i->m_frontend, 1U << input);
				if (root)
					hdsfbclease::detach(candidate, chain);
			}
		}
		any_move |= move;
		// Prefer a stationary route. Keep the existing preference and score within each group.
		const bool better = preferred != best_preferred ? preferred : c > bestval;
		if (!best || (move != best_move ? !move : better))
		{
			bestval = c;
			best = i;
			best_root = root;
			best_root_index = root_index;
			best_preferred = preferred;
			best_move = move;
		}
	}

	if (best)
	{
		fe = new eDVBAllocatedFrontend(best, best_root, best_root_index);
		if (fe->hdsReady())
		{
			if (!simulate && sec)
			{
				const int slot = best->m_frontend->getSlotID();
				const char *reason = available == 1 ? "unic" : best_preferred ? "preferat" : "scor";
				if (any_move && !best_move)
					reason = "evita_rotirea";
				hdsjurnal::scrief("zap", hdsjurnal::INFO, "alocare",
					"slot=%d intrare=%d sat=%d motiv=%s preferat=%d scor=%d libere_compatibile=%d ocupate=%d masca_ocupate=0x%x",
					slot, best_root ? best_root->m_frontend->getSlotID() : slot,
					sat.orbital_position, reason, preferred_tuner, bestval, available, busy, busy_mask);
			}
			return 0;
		}
		fe = 0;
		return errAllSourcesBusy;
	}

	fe = 0;

	if (foundone)
		return errAllSourcesBusy;
	else
		return errNoSourceFound;
}

RESULT eDVBResourceManager::allocateFrontendByIndex(ePtr<eDVBAllocatedFrontend> &fe, int slot_index)
{
	int err = errNoSourceFound;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_frontend.begin()); i != m_frontend.end(); ++i)
		if (!i->m_inuse && i->m_frontend->getSlotID() == slot_index)
		{
			if (i->m_frontend->hdsFbcAutoMask) { fe = 0; return errAllSourcesBusy; }
			// check if another slot linked to this is in use
			long tmp;
			i->m_frontend->getData(eDVBFrontend::SATPOS_DEPENDS_PTR, tmp);
			if ( tmp != -1 )
			{
				eDVBRegisteredFrontend *satpos_depends_to_fe = (eDVBRegisteredFrontend *)tmp;
				if (satpos_depends_to_fe->m_inuse)
				{
					eDebug("another satpos depending frontend is in use.. so allocateFrontendByIndex not possible!");
					err = errAllSourcesBusy;
					goto alloc_fe_by_id_not_possible;
				}
			}
			else // check linked tuners
			{
				i->m_frontend->getData(eDVBFrontend::LINKED_NEXT_PTR, tmp);
				while ( tmp != -1 )
				{
					eDVBRegisteredFrontend *next = (eDVBRegisteredFrontend *) tmp;
					if (next->m_inuse)
					{
						eDebug("another linked frontend is in use.. so allocateFrontendByIndex not possible!");
						err = errAllSourcesBusy;
						goto alloc_fe_by_id_not_possible;
					}
					next->m_frontend->getData(eDVBFrontend::LINKED_NEXT_PTR, tmp);
				}
				i->m_frontend->getData(eDVBFrontend::LINKED_PREV_PTR, tmp);
				while ( tmp != -1 )
				{
					eDVBRegisteredFrontend *prev = (eDVBRegisteredFrontend *) tmp;
					if (prev->m_inuse)
					{
						eDebug("another linked frontend is in use.. so allocateFrontendByIndex not possible!");
						err = errAllSourcesBusy;
						goto alloc_fe_by_id_not_possible;
					}
					prev->m_frontend->getData(eDVBFrontend::LINKED_PREV_PTR, tmp);
				}
			}
			fe = new eDVBAllocatedFrontend(i);
			return 0;
		}
alloc_fe_by_id_not_possible:
	fe = 0;
	return err;
}

#define capHoldDecodeReference 64

/* LNX3112A (31.12.2026): the computer (HDS_CALCULATOR) uses the same rule. There is no /proc/stb/info/model there and the empty text counted as DM7025, whose rule wants
 * two demuxes for one live channel: a card of the kernel has a single one, so the guide and the stream of port 8001 worked and the decoder got no demux (no picture at all).
 * On Windows the virtual tuner has several, and there the playback next to a live channel got none (SoftCSA had the key and no loop). */
#if HAVE_HISILICON || defined(__sh__) || HDS_CALCULATOR
// ==== HDS_DEMUX_HISI_INCEPUT ====
// Demux choice on HiSilicon boxes. The driver has one TS buffer and one dvr device per demux; DMX_SET_SOURCE with a
// dvr source attaches the RAM port of that same demux. There may be fewer ca devices than demuxes (3 demux and 2 ca
// on u57). Everything between these two marks has no side effects and uses only the standard library, so it is built
// and tested alone on a PC (teste/test_demux_hisilicon.py). eDVBResourceManager::allocateDemux does what it decides.
#include <vector>

namespace hdsdemux
{
	struct Slot
	{
		bool inUse;             // held by at least one channel
		bool onRequestAdapter;  // on the adapter serving the request: the one of the frontend, or for playback the
		                        // adapter of the first demux, which has the decoders
		int source;             // while in use: DVB id of the frontend feeding it, or -1 for a dvr source
	};

	// Index of the demux to use, or -1 when none fits. 'shared' is set when the demux is already in use and is taken
	// as it is, without setting its source again.
	//  - with a frontend (live picture, recording, PiP, stream, scan): a demux in use on the same adapter and fed by
	//    the same frontend is shared; otherwise the first free demux on that adapter;
	//  - without a frontend (playback of a recording, of a file or of the timeshift buffer): the free demux with the
	//    highest index on that adapter. A demux in use is never shared here, since every playback writes its own
	//    stream into the dvr device of its demux. Starting from the end keeps the first demuxes, which have the ca
	//    devices, for tuners.
	inline int choose(const std::vector<Slot> &slots, bool withFrontend, int frontendSource, bool &shared)
	{
		shared = false;
		const int count = (int)slots.size();
		if (!withFrontend)
		{
			for (int k = count - 1; k >= 0; --k)
				if (slots[k].onRequestAdapter && !slots[k].inUse)
					return k;
			return -1;
		}
		int firstFree = -1;
		for (int k = 0; k < count; ++k)
		{
			if (!slots[k].onRequestAdapter)
				continue;
			if (slots[k].inUse)
			{
				if (frontendSource >= 0 && slots[k].source == frontendSource)
				{
					shared = true;
					return k;
				}
			}
			else if (firstFree < 0)
				firstFree = k;
		}
		return firstFree;
	}
}
// ==== HDS_DEMUX_HISI_SFARSIT ====

#endif
RESULT eDVBResourceManager::allocateDemux(eDVBRegisteredFrontend *fe, ePtr<eDVBAllocatedDemux> &demux, int &cap)
{
	// Main-loop priority handover: close passive PES readers before examining allocation state.
	hdsReleaseSpeech();
		/* find first unused demux which is on same adapter as frontend (or any, if PVR)
		   never use the first one unless we need a decoding demux. */

	eDebug("allocate demux");
	eSmartPtrList<eDVBRegisteredDemux>::iterator i(m_demux.begin());

	int n=0;

	if (i == m_demux.end())
		return -1;

	ePtr<eDVBRegisteredDemux> unused;

#if HAVE_HISILICON || defined(__sh__) || HDS_CALCULATOR
	cap |= capHoldDecodeReference; // this is checked in eDVBChannel::getDemux
	{
		std::vector<hdsdemux::Slot> slots;
		std::vector<eDVBRegisteredDemux *> registered;
		/* playback stays on the adapter of the first demux: the decoder opens video%d on the adapter of its demux */
		iDVBAdapter *adapter = fe ? fe->m_adapter : i->m_adapter;
		for (; i != m_demux.end(); ++i, ++n)
		{
			hdsdemux::Slot slot;
			slot.inUse = i->m_inuse > 0;
			slot.onRequestAdapter = !i->m_hds_speech && i->m_adapter == adapter;
			slot.source = slot.inUse ? i->m_demux->getSource() : -1;
			slots.push_back(slot);
			registered.push_back(i);
		}
		bool shared = false;
		int k = hdsdemux::choose(slots, fe != 0, fe ? fe->m_frontend->getDVBID() : -1, shared);
		if (k < 0)
			eDebug("[hdsdemux] none of the %d demux is free for %s", n, fe ? "a tuner" : "playback");
		else
		{
			uint8_t number = 0;
			registered[k]->m_demux->getCADemuxID(number);
			eDebug("[hdsdemux] demux%d for %s%s", number, fe ? "a tuner" : "playback", shared ? ", shared" : "");
			if (shared)
			{
				demux = new eDVBAllocatedDemux(registered[k]);
				return 0;
			}
			unused = registered[k];
		}
	}
#else
	if (m_boxtype == DM800) // dm800
	{
		cap |= capHoldDecodeReference; // this is checked in eDVBChannel::getDemux
		for (; i != m_demux.end(); ++i, ++n)
		{
			if (i->m_hds_speech) continue;
			if (!i->m_inuse)
			{
				if (!unused)
					unused = i;
			}
			else
			{
				if (fe)
				{
					if (i->m_adapter == fe->m_adapter && 
					    i->m_demux->getSource() == fe->m_frontend->getDVBID())
					{
						demux = new eDVBAllocatedDemux(i);
						return 0;
					}
				}
				else if (i->m_demux->getSource() == -1) // PVR
				{
					demux = new eDVBAllocatedDemux(i);
					return 0;
				}
			}
		}
	}
	else if (m_boxtype == DM7025) // ATI
	{
		/* FIXME: hardware demux policy */
		if (!(cap & iDVBChannel::capDecode))
		{
			if (m_demux.size() > 2)  /* assumed to be true, otherwise we have lost anyway */
			{
				++i, ++n;
				++i, ++n;
			}
		}

		for (; i != m_demux.end(); ++i, ++n)
		{
			if (i->m_hds_speech) continue;
			int is_decode = n < 2;

			int in_use = is_decode ? (i->m_demux->getRefCount() != 2) : i->m_inuse;

			if ((!in_use) && ((!fe) || (i->m_adapter == fe->m_adapter)))
			{
				if ((cap & iDVBChannel::capDecode) && !is_decode)
					continue;
				unused = i;
				break;
			}
		}
	}
	else if (m_boxtype == DM8000 || m_boxtype == DM500HD || m_boxtype == DM800SE || m_boxtype == DM7020HD)
	{
		cap |= capHoldDecodeReference; // this is checked in eDVBChannel::getDemux
		for (; i != m_demux.end(); ++i, ++n)
		{
			if (i->m_hds_speech) continue;
			if (fe)
			{
				if (!i->m_inuse)
				{
					if (!unused)
						unused = i;
				}
				else if (i->m_adapter == fe->m_adapter &&
				    i->m_demux->getSource() == fe->m_frontend->getDVBID())
				{
					demux = new eDVBAllocatedDemux(i);
					return 0;
				}
			}
			else if (n == 4) // always use demux4 for PVR (demux 4 can not descramble...)
			{
				if (i->m_inuse) {
					demux = new eDVBAllocatedDemux(i);
					return 0;
				}
				unused = i;
			}
		}
	}
#endif

#if HAVE_HDS_AMLOGIC
	/* GT Media and Amlogic TV boxes (AML1312A, 13.12.2026): USB and SAT>IP tuners arrive via gtx_vtuner, which assigns them the
	   software demux on adapter 0 (/sys/class/misc/vtunerN/route). Amlogic demuxes reject a virtual frontend source
	   (DMX_SET_SOURCE: ENODEV), and the rejection is ignored downstream, so without this the external tuner receives a data-less
	   demux; likewise, a vtuner's demux isn't assigned to another frontend. Without vtuners (empty routes) nothing changes. */
	{
		std::vector<std::pair<int, int> > rute = hdsvtuner::ruteVtuner("");
		if (!rute.empty())
		{
			int fe_id = fe ? fe->m_frontend->getDVBID() : -1;
			uint8_t id = 0;
			int al_lui = fe ? hdsvtuner::demuxPentruFrontend(rute, fe_id, -1) : -1;
			if (al_lui >= 0)
			{
				unused = 0;
				for (i = m_demux.begin(); i != m_demux.end(); ++i)
				{
					if (i->m_hds_speech || i->m_adapter != fe->m_adapter || i->m_demux->getCADemuxID(id) || id != al_lui)
						continue;
					if (i->m_inuse)
					{
						demux = new eDVBAllocatedDemux(i);
						return 0;
					}
					unused = i;
					break;
				}
				eDebug("[eDVBResourceManager] frontend%d (vtuner): demux%d%s", fe_id, al_lui, unused ? "" : " ocupat sau lipsa");
			}
			else if (unused && !unused->m_demux->getCADemuxID(id) && hdsvtuner::demuxPentruFrontend(rute, fe_id, id) == -2)
			{
				unused = 0;
				for (i = m_demux.begin(); i != m_demux.end(); ++i)
				{
					if (i->m_inuse || i->m_hds_speech || (fe && i->m_adapter != fe->m_adapter) || i->m_demux->getCADemuxID(id))
						continue;
					if (hdsvtuner::demuxPentruFrontend(rute, fe_id, id) == -2)
						continue;
					unused = i;
					break;
				}
			}
		}
	}
#endif

	if (unused)
	{
		demux = new eDVBAllocatedDemux(unused);
		if (fe)
			demux->get().setSourceFrontend(fe->m_frontend->getDVBID());
		else
		{
#if HDS_PVR_DVR_PE_DEMUX
			/* GigaBlue gb7252 (DVR1, 26.11.2026): playback writes into dvr<N> of the chosen demux (eDVBDemux::openDVR),
			   and this Broadcom driver gives demux<N> the data of dvr<N> only with the source DMX_SOURCE_DVR0 + N; with
			   DVR0 (what every other board gets) the decoder receives nothing and the last live picture stays. If the
			   driver refuses the number, DVR0 as before. SCB0212A (02.12.2026): the driver reads a number below its
			   /proc/stb/frontend/dvr_source_offset (18 there) as a tuner, so DVR0 = 16 was a tuner; setSourcePVR now counts
			   the dvr from the offset, while DVR0 + 4 = 20 for demux4 stays the number AS240 measured. */
			uint8_t nr = 0;
			demux->get().getCADemuxID(nr);
			int res = demux->get().setSourcePVR(nr);
			if (res != 0)
			{
				eDebug("[eDVBResourceManager] DMX_SET_SOURCE dvr%d on demux%d refused (%d), dvr0 as before", nr, nr, res);
				demux->get().setSourcePVR(0);
			}
			else
				eDebug("[eDVBResourceManager] playback on demux%d from dvr%d", nr, nr);
#else
			demux->get().setSourcePVR(0);
#endif
		}
		return 0;
	}

	eDebug("demux not found");
	return -1;
}

RESULT eDVBResourceManager::setChannelList(iDVBChannelList *list)
{
	m_list = list;
	return 0;
}

RESULT eDVBResourceManager::getChannelList(ePtr<iDVBChannelList> &list)
{
	list = m_list;
	if (list)
		return 0;
	else
		return -ENOENT;
}

#define eDebugNoSimulate(x...) \
	do { \
		if (!simulate) \
			eDebug(x); \
	} while(0)
//		else
//		{
//			eDebugNoNewLine("SIMULATE:");
//			eDebug(x);
//		}


RESULT eDVBResourceManager::allocateChannel(const eDVBChannelID &channelid, eUsePtr<iDVBChannel> &channel, bool simulate)
{
		/* first, check if a channel is already existing. */
	std::list<active_channel> &active_channels = simulate ? m_active_simulate_channels : m_active_channels;

	if (!simulate && m_cached_channel)
	{
		eDVBChannel *cache_chan = (eDVBChannel*)&(*m_cached_channel);
		// A same-service restart must allocate a fresh route after SEC rejection.
		// Keep the channel while any other service still owns it.
		if(channelid==cache_chan->getChannelID() &&
			!(cache_chan->m_hds_sec_rejected && cache_chan->getUseCount() == 1))
		{
			eDebug("use cached_channel");
			channel = m_cached_channel;
			return 0;
		}
		m_cached_channel_state_changed_conn.disconnect();
		m_cached_channel=0;
		m_releaseCachedChannelTimer->stop();
	}

	eDebugNoSimulate("allocate channel.. %04x:%04x", channelid.transport_stream_id.get(), channelid.original_network_id.get());
	for (std::list<active_channel>::iterator i(active_channels.begin()); i != active_channels.end(); ++i)
	{
		eDebugNoSimulate("available channel.. %04x:%04x", i->m_channel_id.transport_stream_id.get(), i->m_channel_id.original_network_id.get());
		if (i->m_channel_id == channelid)
		{
			eDebugNoSimulate("found shared channel..");
			channel = i->m_channel;
			return 0;
		}
	}

	/* no currently available channel is tuned to this channelid. create a new one, if possible. */

	if (!m_list)
	{
		eDebugNoSimulate("no channel list set!");
		return errNoChannelList;
	}

	ePtr<iDVBFrontendParameters> feparm;
	if (m_list->getChannelFrontendData(channelid, feparm))
	{
		eDebugNoSimulate("channel not found!");
		return errChannelNotInList;
	}

	/* allocate a frontend. */

	ePtr<eDVBAllocatedFrontend> fe;

	int err = allocateFrontend(fe, feparm, simulate);
	if (err)
		return err;

	RESULT res;
	ePtr<eDVBChannel> ch = new eDVBChannel(this, fe);

	res = ch->setChannel(channelid, feparm);
	if (res)
	{
		channel = 0;
		return errChidNotFound;
	}

	if (simulate)
		channel = ch;
	else
	{
		m_cached_channel = channel = ch;
		m_cached_channel_state_changed_conn =
			CONNECT(ch->m_stateChanged,eDVBResourceManager::DVBChannelStateChanged);
	}

	return 0;
}

void eDVBResourceManager::DVBChannelStateChanged(iDVBChannel *chan)
{
	int state=0;
	chan->getState(state);
	switch (state)
	{
		case iDVBChannel::state_release:
		case iDVBChannel::state_ok:
		{
			eDebug("stop release channel timer");
			m_releaseCachedChannelTimer->stop();
			break;
		}
		case iDVBChannel::state_last_instance:
		{
			eDebug("start release channel timer");
			m_releaseCachedChannelTimer->start(3000, true);
			break;
		}
		default: // ignore all other events
			break;
	}
}

void eDVBResourceManager::releaseCachedChannel()
{
	eDebug("release cached channel (timer timeout)");
	m_cached_channel=0;
}

RESULT eDVBResourceManager::allocateRawChannel(eUsePtr<iDVBChannel> &channel, int slot_index)
{
	ePtr<eDVBAllocatedFrontend> fe;

	if (m_cached_channel)
	{
		m_cached_channel_state_changed_conn.disconnect();
		m_cached_channel=0;
		m_releaseCachedChannelTimer->stop();
	}

	int err = allocateFrontendByIndex(fe, slot_index);
	if (err)
		return err;

	fe->m_hds_raw = true;
	channel = new eDVBChannel(this, fe);
	return 0;
}


RESULT eDVBResourceManager::allocatePVRChannel(eUsePtr<iDVBPVRChannel> &channel)
{
	ePtr<eDVBAllocatedDemux> demux;

	if (m_cached_channel && m_releaseCachedChannelTimer->isActive())
	{
		m_cached_channel_state_changed_conn.disconnect();
		m_cached_channel=0;
		m_releaseCachedChannelTimer->stop();
	}

	channel = new eDVBChannel(this, 0);
	return 0;
}

RESULT eDVBResourceManager::addChannel(const eDVBChannelID &chid, eDVBChannel *ch)
{
	ePtr<iDVBFrontend> fe;
	if (!ch->getFrontend(fe))
	{
		eDVBFrontend *frontend = (eDVBFrontend*)&(*fe);
		if (frontend->is_simulate())
			m_active_simulate_channels.push_back(active_channel(chid, ch));
		else
		{
			m_active_channels.push_back(active_channel(chid, ch));
			/* emit */ m_channelAdded(ch);
		}
	}
	return 0;
}

RESULT eDVBResourceManager::removeChannel(eDVBChannel *ch)
{
	ePtr<iDVBFrontend> fe;
	if (!ch->getFrontend(fe))
	{
		eDVBFrontend *frontend = (eDVBFrontend*)&(*fe);
		std::list<active_channel> &active_channels = frontend->is_simulate() ? m_active_simulate_channels : m_active_channels;
		int cnt = 0;
		for (std::list<active_channel>::iterator i(active_channels.begin()); i != active_channels.end();)
		{
			if (i->m_channel == ch)
			{
				i = active_channels.erase(i);
				++cnt;
			} else
				++i;
		}
		ASSERT(cnt == 1);
		if (cnt == 1)
			return 0;
	}
	return -ENOENT;
}

RESULT eDVBResourceManager::connectChannelAdded(const sigc::slot<void(eDVBChannel*)> &channelAdded, ePtr<eConnection> &connection)
{
	connection = new eConnection((eDVBResourceManager*)this, m_channelAdded.connect(channelAdded));
	return 0;
}

int eDVBResourceManager::canAllocateFrontend(ePtr<iDVBFrontendParameters> &feparm, bool simulate)
{
	eSmartPtrList<eDVBRegisteredFrontend> &frontends = simulate ? m_simulate_frontend : m_frontend;
	ePtr<eDVBRegisteredFrontend> best;
	int bestval = 0;

	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(frontends.begin()); i != frontends.end(); ++i)
		if (!i->m_inuse)
		{
			eDVBRegisteredFrontend *root = 0;
			int root_index = -1;
			int c = hdsFbcScor(*i, feparm, simulate, root, root_index);
			if (c > bestval)
				bestval = c;
		}
	return bestval;
}

int tuner_type_channel_default(ePtr<iDVBChannelList> &channellist, const eDVBChannelID &chid)
{
	if (channellist)
	{
		ePtr<iDVBFrontendParameters> feparm;
		if (!channellist->getChannelFrontendData(chid, feparm))
		{
			int system;
			if (!feparm->getSystem(system))
			{
				switch(system)
				{
					case iDVBFrontend::feSatellite:
						return 50000;
					case iDVBFrontend::feCable:
						return 40000;
					case iDVBFrontend::feTerrestrial:
					case iDVBFrontend::feATSC:  // ATSC (antena) are prioritatea terestrului
						return 30000;
					default:
						break;
				}
			}
		}
	}
	return 0;
}

/* HDSatelit: lowers once, for one question of canAllocateChannel, the use counter of the frontend of `channel`; the
   counter is added to `lowered`, which the caller puts back. false when the channel has no registered frontend */
static bool lowerFrontendUse(eSmartPtrList<eDVBRegisteredFrontend> &frontends, eDVBChannel *channel, std::vector<int*> &lowered)
{
	ePtr<iDVBFrontend> fe;
	if (channel->getFrontend(fe))
		return false;
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator ii(frontends.begin()); ii != frontends.end(); ++ii)
	{
		if ( &(*fe) == &(*ii->m_frontend) )
		{
			if (std::find(lowered.begin(), lowered.end(), &ii->m_inuse) == lowered.end())
			{
				--ii->m_inuse;
				lowered.push_back(&ii->m_inuse);
			}
			return true;
		}
	}
	return false;
}

int eDVBResourceManager::canAllocateChannel(const eDVBChannelID &channelid, const eDVBChannelID& ignore, bool simulate)
{
	std::list<active_channel> &active_channels = simulate ? m_active_simulate_channels : m_active_channels;
	int ret=0;
	if (!simulate && m_cached_channel)
	{
		eDVBChannel *cache_chan = (eDVBChannel*)&(*m_cached_channel);
		if(channelid==cache_chan->getChannelID())
			return tuner_type_channel_default(m_list, channelid);
	}

		/* first, check if a channel is already existing. */
//	eDebug("allocate channel.. %04x:%04x", channelid.transport_stream_id.get(), channelid.original_network_id.get());
	for (std::list<active_channel>::iterator i(active_channels.begin()); i != active_channels.end(); ++i)
	{
//		eDebug("available channel.. %04x:%04x", i->m_channel_id.transport_stream_id.get(), i->m_channel_id.original_network_id.get());
		if (i->m_channel_id == channelid)
		{
//			eDebug("found shared channel..");
			return tuner_type_channel_default(m_list, channelid);
		}
	}

	/* the use counters of the frontends taken as free for this question, put back at the end */
	std::vector<int*> lowered;
	eSmartPtrList<eDVBRegisteredFrontend> &frontends = simulate ? m_simulate_frontend : m_frontend;
	bool zap = m_zap_query > 0;
	bool cached_channel_lowered = false;

	for (std::list<active_channel>::iterator i(active_channels.begin()); i != active_channels.end(); ++i)
	{
//		eDebug("available channel.. %04x:%04x", i->m_channel_id.transport_stream_id.get(), i->m_channel_id.original_network_id.get());
		eDVBChannel *channel = (eDVBChannel*) &(*i->m_channel);
		bool cached = channel == &(*m_cached_channel);
		// one eUsePtr<iDVBChannel> is used in eDVBServicePMTHandler
		// another on eUsePtr<iDVBChannel> is used in the eDVBScan instance used in eDVBServicePMTHandler (for SDT scan)
		// so we must check here if usecount is 3 (when the channel is equal to the cached channel)
		// or 2 when the cached channel is not equal to the compared channel
		// HDSatelit: in a zap query the uses that give way to a zap are left out, and a channel held only by them is
		// free as well (lib/dvb/hdscedare.h); without a zap query only the ignored channel, as before
		if (hdscedare::tunerFree(i->m_channel_id == ignore, channel->getUseCount(), channel->getYieldingUseCount(), cached, zap)
			&& lowerFrontendUse(frontends, channel, lowered) && cached)
			cached_channel_lowered = true;
	}

	if (!cached_channel_lowered && m_cached_channel)
	{
		eDVBChannel *channel = (eDVBChannel*) &(*m_cached_channel);
		if (channel->getUseCount() == 1)
			lowerFrontendUse(frontends, channel, lowered);
	}

	ePtr<iDVBFrontendParameters> feparm;

	if (!m_list)
		eDebug("no channel list set!");
	else if (m_list->getChannelFrontendData(channelid, feparm))
		eDebug("channel not found!");
	else
		ret = canAllocateFrontend(feparm, simulate);

	for (std::vector<int*>::iterator it(lowered.begin()); it != lowered.end(); ++it)
		++(**it);

	return ret;
}

PyObject *eDVBResourceManager::getChannelUseCounts()
{
	ePyObject list = PyList_New(0);
	for (std::list<active_channel>::iterator i(m_active_channels.begin()); i != m_active_channels.end(); ++i)
	{
		eDVBChannel *channel = i->m_channel;
		ePyObject tuple = PyTuple_New(6);
		PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(i->m_channel_id.transport_stream_id.get()));
		PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(i->m_channel_id.original_network_id.get()));
		PyTuple_SET_ITEM(tuple, 2, PyLong_FromUnsignedLong((unsigned int)i->m_channel_id.dvbnamespace.get()));
		PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(channel->getUseCount()));
		PyTuple_SET_ITEM(tuple, 4, PyLong_FromLong(channel->getYieldingUseCount()));
		PyTuple_SET_ITEM(tuple, 5, PyBool_FromLong(channel == &(*m_cached_channel)));
		PyList_Append(list, tuple);
		Py_DECREF(tuple);
	}
	return list;
}

bool eDVBResourceManager::canMeasureFrontendInputPower()
{
	for (eSmartPtrList<eDVBRegisteredFrontend>::iterator i(m_frontend.begin()); i != m_frontend.end(); ++i)
	{
		return i->m_frontend->readInputpower() >= 0;
	}
	return false;
}

class eDVBChannelFilePush: public eFilePushThread
{
public:
	eDVBChannelFilePush() { setIFrameSearch(0); setTimebaseChange(0); }
	void setIFrameSearch(int enabled) { m_iframe_search = enabled; m_iframe_state = 0; }

			/* "timebase change" is for doing trickmode playback at an exact speed, even when pictures are skipped. */
			/* you need to set it to 1/16 if you want 16x playback, for example. you need video master sync. */
	void setTimebaseChange(int ratio) { m_timebase_change = ratio; } /* 16bit fixpoint, 0 for disable */
protected:
	int m_iframe_search, m_iframe_state, m_pid;
	int m_timebase_change;
	int filterRecordData(const unsigned char *data, int len, size_t &current_span_remaining);
};

int eDVBChannelFilePush::filterRecordData(const unsigned char *_data, int len, size_t &current_span_remaining)
{
#if 0
	if (m_timebase_change)
	{
		eDebug("timebase change: %d", m_timebase_change);
		int offset;
		for (offset = 0; offset < len; offset += 188)
		{
			unsigned char *pkt = (unsigned char*)_data + offset;
			if (pkt[1] & 0x40) /* pusi */
			{
				if (pkt[3] & 0x20) // adaption field present?
					pkt += pkt[4] + 4 + 1;  /* skip adaption field and header */
				else
					pkt += 4; /* skip header */
				if (pkt[0] || pkt[1] || (pkt[2] != 1))
				{
					eWarning("broken startcode");
					continue;
				}

				pts_t pts = 0;

				if (pkt[7] & 0x80) // PTS present?
				{
					pts  = ((unsigned long long)(pkt[ 9]&0xE))  << 29;
					pts |= ((unsigned long long)(pkt[10]&0xFF)) << 22;
					pts |= ((unsigned long long)(pkt[11]&0xFE)) << 14;
					pts |= ((unsigned long long)(pkt[12]&0xFF)) << 7;
					pts |= ((unsigned long long)(pkt[13]&0xFE)) >> 1;

#if 0
					off_t off = 0;
					RESULT r = m_tstools.fixupPTS(off, pts);
					if (r)
						eWarning("fixup PTS while trickmode playback failed.\n");
#endif

					int sec = pts / 90000;
					int frm = pts % 90000;
					int min = sec / 60;
					sec %= 60;
					int hr = min / 60;
					min %= 60;
					int d = hr / 24;
					hr %= 24;

//					eDebug("original, fixed pts: %016llx %d:%02d:%02d:%02d:%05d", pts, d, hr, min, sec, frm);

					pts += 0x80000000LL;
					pts *= m_timebase_change;
					pts >>= 16;

					sec = pts / 90000;
					frm = pts % 90000;
					min = sec / 60;
					sec %= 60;
					hr = min / 60;
					min %= 60;
					d = hr / 24;
					hr %= 24;

//					eDebug("new pts (after timebase change): %016llx %d:%02d:%02d:%02d:%05d", pts, d, hr, min, sec, frm);

					pkt[9] &= ~0xE;
					pkt[10] = 0;
					pkt[11] &= ~1;
					pkt[12] = 0;
					pkt[13] &= ~1;

					pkt[9]  |= (pts >> 29) & 0xE;
					pkt[10] |= (pts >> 22) & 0xFF;
					pkt[11] |= (pts >> 14) & 0xFE;
					pkt[12] |= (pts >> 7) & 0xFF;
					pkt[13] |= (pts << 1) & 0xFE;
				}
			}
		}
	}
#endif

#if 0
	if (!m_iframe_search)
		return len;

	unsigned char *data = (unsigned char*)_data; /* remove that const. we know what we are doing. */

//	eDebug("filterRecordData, size=%d (mod 188=%d), first byte is %02x", len, len %188, data[0]);

	unsigned char *d = data;
	while ((d + 3 < data + len) && (d = (unsigned char*)memmem(d, data + len - d, "\x00\x00\x01", 3)))
	{
		int offset = d - data;
		int ts_offset = offset - offset % 188; /* offset to the start of TS packet */
		unsigned char *ts = data + ts_offset;
		int pid = ((ts[1] << 8) | ts[2]) & 0x1FFF;

		if ((d[3] == 0 || d[3] == 0x09 && d[-1] == 0 && (ts[1] & 0x40)) && (m_pid == pid))  /* picture start */
		{
			int picture_type = (d[3]==0 ? (d[5] >> 3) & 7 : (d[4] >> 5) + 1);
			d += 4;

//			eDebug("%d-frame at %d, offset in TS packet: %d, pid=%04x", picture_type, offset, offset % 188, pid);

			if (m_iframe_state == 1)
			{
					/* we are allowing data, and stop allowing data on the next frame.
					   we now found a frame. so stop here. */
				memset(data + offset, 0, 188 - (offset%188)); /* zero out rest of TS packet */
				current_span_remaining = 0;
				m_iframe_state = 0;
				unsigned char *fts = ts + 188;
				while (fts < (data + len))
				{
					fts[1] |= 0x1f;
					fts[2] |= 0xff; /* drop packet */
					fts += 188;
				}

				return len; // ts_offset + 188; /* deliver this packet, but not more. */
			} else
			{
				if (picture_type != 1) /* we are only interested in I frames */
					continue;

				unsigned char *fts = data;
				while (fts < ts)
				{
					fts[1] |= 0x1f;
					fts[2] |= 0xff; /* drop packet */

					fts += 188;
				}

				m_iframe_state = 1;
			}
		} else if ((d[3] & 0xF0) == 0xE0) /* video stream */
		{
				/* verify that this is actually a PES header, not just some ES data */
			if (ts[1] & 0x40) /* PUSI set */
			{
				int payload_start = 4;
				if (ts[3] & 0x20) /* adaptation field present */
					payload_start += ts[4] + 1; /* skip AF */
				if (payload_start == (offset%188)) /* the 00 00 01 should be directly at the payload start, otherwise it's not a PES header */
				{
					if (m_pid != pid)
					{
						eDebug("now locked to pid %04x (%02x %02x %02x %02x)", pid, ts[0], ts[1], ts[2], ts[3]);
						m_pid = pid;
					}
				}
			}
//			m_pid = 0x6e;
			d += 4;
		} else
			d += 4; /* ignore */
	}

	if (m_iframe_state == 1)
		return len;
	else
		return 0; /* we need find an iframe first */
#else
	return len;
#endif
}

DEFINE_REF(eDVBChannel);

eDVBChannel::eDVBChannel(eDVBResourceManager *mgr, eDVBAllocatedFrontend *frontend): m_state(state_idle), m_mgr(mgr), m_yielding_use_count(0), m_hds_unicable_reacordari(0), m_hds_reacordare(eTimer::create(eApp)), m_hds_reacordari(0)
{
	CONNECT(m_hds_reacordare->timeout, eDVBChannel::hdsReincearcaAcordarea);
	m_frontend = frontend;

	m_pvr_thread = 0;
	m_pvr_fd_dst = -1;

	m_skipmode_n = m_skipmode_m = m_skipmode_frames = 0;

	if (m_frontend)
		m_frontend->get().connectStateChange(sigc::mem_fun(*this, &eDVBChannel::frontendStateChanged), m_conn_frontendStateChanged);
}

eDVBChannel::~eDVBChannel()
{
	m_hds_reacordare->stop();
	if (m_frontend)
		m_frontend->get().m_hds_reincercare_s = 0;
	if (m_channel_id)
		m_mgr->removeChannel(this);

	stopFile();
}

void eDVBChannel::frontendStateChanged(iDVBFrontend*fe)
{
	int state, ourstate = 0;

		/* if we are already in shutdown, don't change state. */
	if (m_state == state_release)
		return;

	if (fe->getState(state))
		return;

	if (state == iDVBFrontend::stateLock || state == iDVBFrontend::stateTuning)
		m_hds_sec_rejected = false;
	if (state == iDVBFrontend::stateLock)
	{
		m_hds_reacordare->stop();
		m_hds_reacordari = 0;
		m_frontend->get().m_hds_reincercare_s = 0;
		eDebug("OURSTATE: ok");
		m_hds_unicable_reacordari = 0;
		ourstate = state_ok;
	} else if (state == iDVBFrontend::stateTuning)
	{
		eDebug("OURSTATE: tuning");
		ourstate = state_tuning;
	} else if (state == iDVBFrontend::stateLostLock)
	{
			/* on managed channels, we try to retune in order to re-acquire lock. */
		if (m_current_frontend_parameters)
		{
			eDebug("OURSTATE: lost lock, trying to retune");
			// A tuning refusal does not start the wait clock.
			ourstate = m_frontend->get().tune(*m_current_frontend_parameters)
				? state_failed : state_tuning;
		} else
			/* on unmanaged channels, we don't do this. the client will do this. */
		{
			eDebug("OURSTATE: lost lock, unavailable now.");
			ourstate = state_unavailable;
		}
	} else if (state == iDVBFrontend::stateFailed)
	{
		/* UNI1 (lib/dvb/hdsunicable.h): on Unicable/JESS, the command may be lost on the cable (another receiver
		   on the same converter, LNB still busy); a failed managed tune is retried once, with the command sent again,
		   like retuning after the signal loss above (without "tune failed" to the service while retrying) */
		/* only when the current tune is satellite: SATCR left over from a Unicable tune does not matter on cable/terrestrial */
		int hds_tip = -1;
		bool hds_satelit = m_current_frontend_parameters && !m_current_frontend_parameters->getSystem(hds_tip)
			&& hds_tip == iDVBFrontend::feSatellite;
		long hds_satcr = -1;
		if (hds_satelit)
			fe->getData(eDVBFrontend::SATCR, hds_satcr);
		if (hdsunicable::reacordeazaDupaEsec(hds_satelit, hds_satcr, m_current_frontend_parameters, m_hds_unicable_reacordari))
		{
			++m_hds_unicable_reacordari;
			eDebug("OURSTATE: failed, Unicable retune %d", m_hds_unicable_reacordari);
			ourstate = m_frontend->get().tune(*m_current_frontend_parameters)
				? state_failed : state_tuning;
		}
		else
		{
			eDebug("OURSTATE: failed");
			ourstate = state_failed;
		}
	} else
		eFatal("state unknown");

	if (ourstate == state_failed)
		hdsPlanificaReacordare();
	if (ourstate != m_state)
	{
		m_state = ourstate;
		m_stateChanged(this);
	}
}

/* Managed channel only: search and antenna screens decide their own steps. After a long loss, the driver
   may give up on the search. The clock resumes tuning without stopping consumers and without moving the antenna. */
void eDVBChannel::hdsPlanificaReacordare()
{
	if (!m_frontend || !m_current_frontend_parameters || !m_channel_id ||
		m_state == state_release || hdsNumaiInMemorie() || m_hds_reacordare->isActive() ||
		!m_frontend->get().hdsComandaAcceptata())
		return;
	const int pauze[] = { 5000, 15000, 30000, 60000 };
	// Keep the long outage recovery window (590 seconds plus tuning time).
	// A failed satellite channel must not keep driving the switch indefinitely.
	const int maxRetries = 12;
	int system;
	if (m_hds_reacordari >= maxRetries && !m_current_frontend_parameters->getSystem(system) && system == iDVBFrontend::feSatellite)
	{
		if (m_frontend->get().m_hds_reincercare_s != -1)
			hdsjurnal::scrief("tuner", hdsjurnal::INFO, "recuperare", "slot=%d no satellite lock after %d retries",
				m_frontend->get().getSlotID(), m_hds_reacordari);
		m_frontend->get().m_hds_reincercare_s = -1;
		return;
	}
	int ms = pauze[m_hds_reacordari < 3 ? m_hds_reacordari : 3];
	m_frontend->get().m_hds_reincercare_s = ms / 1000;
	if (m_hds_reacordari < maxRetries)
		++m_hds_reacordari;
	hdsjurnal::scrief("tuner", hdsjurnal::INFO, "recuperare", "slot=%d acordarea nu a prins; reincearc in %d s, fara comanda de motor",
		m_frontend->get().getSlotID(), ms / 1000);
	m_hds_reacordare->start(ms, true);
}

void eDVBChannel::hdsReincearcaAcordarea()
{
	if (m_frontend)
		m_frontend->get().m_hds_reincercare_s = 0;
	if (!m_frontend || !m_current_frontend_parameters || !m_channel_id || hdsNumaiInMemorie() ||
		(m_state != state_failed && m_state != state_last_instance))
		return;
	int stare;
	// A synchronous refusal leaves the frontend in LostLock, without a tune timeout.
	if (m_frontend->get().getState(stare) ||
		(stare != iDVBFrontend::stateFailed && stare != iDVBFrontend::stateLostLock))
		return;
	ePtr<eDVBChannel> tine = this;
	// canTune needs the root switch state to validate a shared route.
	// Force a DiSEqC reset only when no other frontend uses the chain.
	auto idleChainEnd = [this](int direction) -> eDVBFrontend *
	{
		eDVBFrontend *fe = &m_frontend->get();
		while (true)
		{
			long link = -1;
			fe->getData(direction, link);
			if (link == -1)
				return fe;
			auto *peer = reinterpret_cast<eDVBRegisteredFrontend *>(link);
			if (peer->m_inuse)
				return nullptr;
			fe = peer->m_frontend;
		}
	};
	eDVBFrontend *root = idleChainEnd(eDVBFrontend::LINKED_PREV_PTR);
	if (root && idleChainEnd(eDVBFrontend::LINKED_NEXT_PTR))
	{
		root->setData(eDVBFrontend::CSW, -1);
		root->setData(eDVBFrontend::UCSW, -1);
		root->setData(eDVBFrontend::TONEBURST, -1);
	}
	eDVBFrontendParametersSatellite sat;
	eDVBFrontendParameters fara_motor;
	const iDVBFrontendParameters *parametri = m_current_frontend_parameters;
	bool antena_fixa = false;
	const bool satelit = !parametri->getDVBS(sat);
	if (satelit)
	{
		// The no-motion flag also excludes fixed LNBs. Use the same route as a normal zap.
		eDVBSatelliteEquipmentControl *sec = eDVBSatelliteEquipmentControl::getInstance();
		eDVBFrontend &fe_acord = m_frontend->get();
		int masca = 1 << (fe_acord.hdsFbcRootSlot >= 0 ? fe_acord.hdsFbcRootSlot : fe_acord.getSlotID());
		if (!sec || sec->hdsSatelitCuMotor(sat, &fe_acord, masca))
		{
			fara_motor.setDVBS(sat, true);
			parametri = &fara_motor;
		}
		else
			antena_fixa = true;
	}
	// Try port selection on the live bus once. Later retries keep the full reset.
	m_frontend->get().m_hds_direct_retry = antena_fixa && m_hds_reacordari == 1;
	if (antena_fixa)
		hdsjurnal::scrief("tuner", hdsjurnal::INFO, "recuperare", "slot=%d reiau acordarea aceluiasi transponder (antena fixa, fara motor)",
			m_frontend->get().getSlotID());
	else
		hdsjurnal::scrief("tuner", hdsjurnal::INFO, "recuperare", "slot=%d reiau acordarea aceluiasi transponder, fara comanda de motor",
			m_frontend->get().getSlotID());
	int res = m_frontend->get().tune(*parametri);
	if (res)
	{
		// SEC returns -1 before issuing a tune command. errno would describe an unrelated call.
		hdsjurnal::scrief("tuner", hdsjurnal::AVERT, "recuperare", "slot=%d reacordare refuzata, cod=%d%s",
			m_frontend->get().getSlotID(), res, satelit && res == -1 ? " (SEC: no usable LNB route)" : "");
		hdsPlanificaReacordare();
		// A synchronous SEC refusal produces no frontend state change. Notify live
		// playback once, leaving the native retry timer in charge of shared channels.
		if (res == -1 && antena_fixa && !m_hds_sec_rejected && m_mgr)
		{
			long satcr = -1;
			m_frontend->get().getData(eDVBFrontend::SATCR, satcr);
			bool cached = m_mgr->m_cached_channel.operator->() == this;
			if (satcr == -1 && hdscedare::liveOnly(getUseCount(), 0, cached, false))
			{
				m_hds_sec_rejected = true;
				m_mgr->hdsSecRejected(m_frontend->get().getSlotID());
			}
		}
	}
}

bool eDVBChannel::hdsNumaiInMemorie()
{
	return m_use_count == 1 && m_mgr && m_mgr->m_cached_channel.operator->() == this;
}

void eDVBChannel::pvrEvent(int event)
{
	switch (event)
	{
	case eFilePushThread::evtEOF:
		eDebug("eDVBChannel: End of file!");
		m_event(this, evtEOF);
		break;
	case eFilePushThread::evtUser: /* start */
		eDebug("SOF");
		m_event(this, evtSOF);
		break;
	}
}

void eDVBChannel::cueSheetEvent(int event)
{
		/* we might end up here if playing failed or stopped, but the client hasn't (yet) noted. */
	if (!m_pvr_thread)
		return;
	switch (event)
	{
	case eCueSheet::evtSeek:
		eDebug("seek.");
		flushPVR(m_cue->m_decoding_demux);
		break;
	case eCueSheet::evtSkipmode:
	{
		{
			m_cue->m_lock.WrLock();
			m_cue->m_seek_requests.push_back(std::pair<int, pts_t>(1, 0)); /* resync */
			m_cue->m_lock.Unlock();
			eRdLocker l(m_cue->m_lock);
			if (m_cue->m_skipmode_ratio)
			{
				int bitrate = m_tstools.calcBitrate(); /* in bits/s */
				eDebug("skipmode ratio is %lld:90000, bitrate is %d bit/s", (long long)m_cue->m_skipmode_ratio, bitrate);
						/* i agree that this might look a bit like black magic. */
				m_skipmode_n = 512*1024; /* must be 1 iframe at least. */
				m_skipmode_m = bitrate / 8 / 90000 * m_cue->m_skipmode_ratio / 8;
				m_skipmode_frames = m_cue->m_skipmode_ratio / 90000;
				m_skipmode_frames_remainder = 0;

				if (m_cue->m_skipmode_ratio < 0)
					m_skipmode_m -= m_skipmode_n;

				eDebug("resolved to: %d %d", m_skipmode_m, m_skipmode_n);

				if (abs(m_skipmode_m) < abs(m_skipmode_n))
				{
					eWarning("something is wrong with this calculation");
					m_skipmode_frames = m_skipmode_n = m_skipmode_m = 0;
				}
			} else
			{
				eDebug("skipmode ratio is 0, normal play");
				m_skipmode_frames = m_skipmode_n = m_skipmode_m = 0;
			}
		}
		m_pvr_thread->setIFrameSearch(m_skipmode_n != 0);
		if (m_cue->m_skipmode_ratio != 0)
			m_pvr_thread->setTimebaseChange(0x10000 * 9000 / (m_cue->m_skipmode_ratio / 10)); /* negative values are also ok */
		else
			m_pvr_thread->setTimebaseChange(0); /* normal playback */
		eDebug("flush pvr");
		flushPVR(m_cue->m_decoding_demux);
		eDebug("done");
		break;
	}
	case eCueSheet::evtSpanChanged:
	{
		m_source_span.clear();
		for (std::list<std::pair<pts_t, pts_t> >::const_iterator i(m_cue->m_spans.begin()); i != m_cue->m_spans.end(); ++i)
		{
			off_t offset_in, offset_out;
			pts_t pts_in = i->first, pts_out = i->second;
			if (m_tstools.getOffset(offset_in, pts_in, -1) || m_tstools.getOffset(offset_out, pts_out, 1))
			{
				eDebug("span translation failed.\n");
				continue;
			}
			eDebug("source span: %llx .. %llx, translated to %llx..%llx", (unsigned long long)pts_in, (unsigned long long)pts_out, (unsigned long long)offset_in, (unsigned long long)offset_out);
			m_source_span.push_back(std::pair<off_t, off_t>(offset_in, offset_out));
		}
		break;
	}
	}
}

	/* align toward zero */
static inline long long align(long long x, int align)
{
	int sign = x < 0;

	if (sign)
		x = -x;

	x -= x % align;

	if (sign)
		x = -x;

	return x;
}

	/* align toward zero */
static inline long long align_with_len(long long x, int align, size_t &len)
{
	int sign = x < 0;

	if (sign)
		x = -x;

	x -= x % align;
	len += x % align;

	if (sign)
		x = -x;

	return x;
}

	/* remember, this gets called from another thread. */
void eDVBChannel::getNextSourceSpan(off_t current_offset, size_t bytes_read, off_t &start, size_t &size)
{
	const int blocksize = 188;
	unsigned int max = align(10*1024*1024, blocksize);
	current_offset = align(current_offset, blocksize);

	if (!m_cue)
	{
		eDebug("no cue sheet. forcing normal play");
		start = current_offset;
		size = max;
		return;
	}

	if (m_skipmode_n)
	{
		eDebug("skipmode %d:%d (x%d)", m_skipmode_m, m_skipmode_n, m_skipmode_frames);
		max = align(m_skipmode_n, blocksize);
	}

	eDebug("getNextSourceSpan, current offset is %08llx, m_skipmode_m = %d!", (unsigned long long)current_offset, m_skipmode_m);
	int frame_skip_success = 0;

	if (m_skipmode_m)
	{
		int frames_to_skip = m_skipmode_frames + m_skipmode_frames_remainder;
		eDebug("we are at %llx, and we try to skip %d+%d frames from here", (unsigned long long)current_offset, m_skipmode_frames, m_skipmode_frames_remainder);
		size_t iframe_len;
		off_t iframe_start = current_offset;
		int frames_skipped = frames_to_skip;
		if (!m_tstools.findNextPicture(iframe_start, iframe_len, frames_skipped))
		{
			m_skipmode_frames_remainder = frames_to_skip - frames_skipped;
			eDebug("successfully skipped %d (out of %d, rem now %d) frames.", frames_skipped, frames_to_skip, m_skipmode_frames_remainder);
			current_offset = align_with_len(iframe_start, blocksize, iframe_len);
			max = align(iframe_len + 187, blocksize);
			frame_skip_success = 1;
		} else
		{
			m_skipmode_frames_remainder = 0;
			eDebug("frame skipping failed, reverting to byte-skipping");
		}
	}
	
	if (!frame_skip_success)
	{
		current_offset += align(m_skipmode_m, blocksize);
		
		if (m_skipmode_m)
		{
			eDebug("we are at %llx, and we try to find the iframe here:", (unsigned long long)current_offset);
			size_t iframe_len;
			off_t iframe_start = current_offset;
			
			int direction = (m_skipmode_m < 0) ? -1 : +1;
			if (m_tstools.findFrame(iframe_start, iframe_len, direction))
				eDebug("failed");
			else
			{
				current_offset = align_with_len(iframe_start, blocksize, iframe_len);
				max = align(iframe_len, blocksize);
			}
		}
	}

	m_cue->m_lock.RdLock();

	while (!m_cue->m_seek_requests.empty())
	{
		std::pair<int, pts_t> seek = m_cue->m_seek_requests.front();
		m_cue->m_lock.Unlock();
		m_cue->m_lock.WrLock();
		m_cue->m_seek_requests.pop_front();
		m_cue->m_lock.Unlock();
		m_cue->m_lock.RdLock();
		int relative = seek.first;
		pts_t pts = seek.second;

		pts_t now = 0;
		if (relative)
		{
			if (!m_cue->m_decoder)
			{
				eDebug("no decoder - can't seek relative");
				continue;
			}
			if (m_cue->m_decoder->getPTS(0, now))
			{
				eDebug("decoder getPTS failed, can't seek relative");
				continue;
			}
			if (!m_cue->m_decoding_demux)
			{
				eDebug("getNextSourceSpan, no decoding demux. couldn't seek to %llx... ignore request!", (unsigned long long)pts);
				start = current_offset;
				size = max;
				continue;
			}
			if (getCurrentPosition(m_cue->m_decoding_demux, now, 1))
			{
				eDebug("seekTo: getCurrentPosition failed!");
				continue;
			}
		} else if (pts < 0) /* seek relative to end */
		{
			pts_t len;
			if (!getLength(len))
			{
				eDebug("seeking relative to end. len=%lld, seek = %lld", (long long)len, (long long)pts);
				pts += len;
			} else
			{
				eWarning("getLength failed - can't seek relative to end!");
				continue;
			}
		}

		if (relative == 1) /* pts relative */
		{
			pts += now;
			if (pts < 0)
				pts = 0;
		}

		if (relative != 2)
			if (pts < 0)
				pts = 0;

		if (relative == 2) /* AP relative */
		{
			eDebug("AP relative seeking: %lld, at %lld", (long long)pts, (long long)now);
			pts_t nextap;
			if (m_tstools.getNextAccessPoint(nextap, now, pts))
			{
				pts = now - 90000; /* approx. 1s */
				eDebug("AP relative seeking failed!");
			} else
			{
				pts = nextap;
				eDebug("next ap is %llx\n", (unsigned long long)pts);
			}
		}

		off_t offset = 0;
		if (m_tstools.getOffset(offset, pts, -1))
		{
			eDebug("get offset for pts=%lld failed!", (long long)pts);
			continue;
		}
		
		eDebug("ok, resolved skip (rel: %d, diff %lld), now at %08llx", relative, (long long)pts, (unsigned long long)offset);
		current_offset = align(offset, blocksize); /* in case tstools return non-aligned offset */
	}

	m_cue->m_lock.Unlock();

	for (std::list<std::pair<off_t, off_t> >::const_iterator i(m_source_span.begin()); i != m_source_span.end(); ++i)
	{
		long long aligned_start = align(i->first, blocksize);
		long long aligned_end = align(i->second, blocksize);

		if ((current_offset >= aligned_start) && (current_offset < aligned_end))
		{
			start = current_offset;
				/* max can not exceed max(size_t). aligned_end - current_offset, however, can. */
			if ((aligned_end - current_offset) > max)
				size = max;
			else
				size = aligned_end - current_offset;
			eDebug("HIT, %lld < %lld < %lld, size: %zd", (long long)i->first, (long long)current_offset, (long long)i->second, size);
			return;
		}
		if (current_offset < aligned_start)
		{
				/* ok, our current offset is in an 'out' zone. */
			if ((m_skipmode_m >= 0) || (i == m_source_span.begin()))
			{
					/* in normal playback, just start at the next zone. */
				start = i->first;

					/* size is not 64bit! */
				if ((i->second - i->first) > max)
					size = max;
				else
					size = aligned_end - aligned_start;

				eDebug("skip");
				if (m_skipmode_m < 0)
				{
					eDebug("reached SOF");
						/* reached SOF */
					m_skipmode_m = 0;
					m_pvr_thread->sendEvent(eFilePushThread::evtUser);
				}
			} else
			{
					/* when skipping reverse, however, choose the zone before. */
				--i;
				eDebug("skip to previous block, which is %llx..%llx", (unsigned long long)i->first, (unsigned long long)i->second);
				size_t len;

				aligned_start = align(i->first, blocksize);
				aligned_end = align(i->second, blocksize);

				if ((aligned_end - aligned_start) > max)
					len = max;
				else
					len = aligned_end - aligned_start;

				start = aligned_end - len;
				eDebug("skipping to %llx, %zd", (unsigned long long)start, len);
			}

			eDebug("result: %llx, %zx (%llx %llx)", (unsigned long long)start, size, (unsigned long long)aligned_start, (unsigned long long)aligned_end);
			return;
		}
	}

	if ((current_offset < -m_skipmode_m) && (m_skipmode_m < 0))
	{
		eDebug("reached SOF");
		m_skipmode_m = 0;
		m_pvr_thread->sendEvent(eFilePushThread::evtUser);
	}

	if (m_source_span.empty())
	{
		start = current_offset;
		size = max;
		eDebug("NO CUESHEET. (%08llx, %zd)", (unsigned long long)start, size);
	} else
	{
		start = current_offset;
		size = 0;
	}
	return;
}

void eDVBChannel::AddUse()
{
	if (++m_use_count > 1 && m_state == state_last_instance)
	{
		m_state = state_ok;
		/* Channel memory is not proof of lock. The tuner could have lost the signal while it had no consumers. */
		if (m_frontend)
		{
			int stare;
			if (m_frontend->get().getState(stare))
				m_state = state_unavailable;
			else
				switch (stare)
				{
				case iDVBFrontend::stateLock: m_state = state_ok; break;
				case iDVBFrontend::stateTuning: m_state = state_tuning; break;
				case iDVBFrontend::stateFailed: m_state = state_failed; break;
				default: m_state = state_unavailable; break;
				}
			if (m_state == state_failed)
			{
				// A new viewer of a cache-only channel can request a fresh attempt.
				if (m_mgr && m_mgr->m_cached_channel.operator->() == this && m_frontend->get().m_hds_reincercare_s < 0)
					m_hds_reacordari = 0;
				hdsPlanificaReacordare();
			}
		}
		m_stateChanged(this);
	}
}

void eDVBChannel::ReleaseUse()
{
	if (!--m_use_count)
	{
		m_hds_reacordare->stop();
		if (m_frontend)
			m_frontend->get().m_hds_reincercare_s = 0;
		m_state = state_release;
		m_stateChanged(this);
	}
	else if (m_use_count == 1)
	{
		/* A consumer can be a recording after memory release. The clock checks the owner at execution; when
		   only memory remains, it does not tune, and destroying the channel stops it. */
		m_state = state_last_instance;
		m_stateChanged(this);
	}
}

RESULT eDVBChannel::setChannel(const eDVBChannelID &channelid, ePtr<iDVBFrontendParameters> &feparm)
{
	m_hds_reacordare->stop();
	m_hds_reacordari = 0;
	if (m_frontend)
		m_frontend->get().m_hds_reincercare_s = 0;
	if (m_channel_id)
		m_mgr->removeChannel(this);

	if (!channelid)
		return 0;

	if (!m_frontend)
	{
		eDebug("no frontend to tune!");
		return -ENODEV;
	}

	m_channel_id = channelid;
	m_mgr->addChannel(channelid, this);
	m_state = state_tuning;
	m_hds_unicable_reacordari = 0; /* UNI1: new tune, Unicable/JESS retuning allowed again */
			/* if tuning fails, shutdown the channel immediately. */
	int res;
	res = m_frontend->get().tune(*feparm);
	m_current_frontend_parameters = feparm;

	if (res)
	{
		m_state = state_release;
		m_stateChanged(this);
		return res;
	}

	return 0;
}

RESULT eDVBChannel::connectStateChange(const sigc::slot<void(iDVBChannel*)> &stateChange, ePtr<eConnection> &connection)
{
	connection = new eConnection((iDVBChannel*)this, m_stateChanged.connect(stateChange));
	return 0;
}

RESULT eDVBChannel::connectEvent(const sigc::slot<void(iDVBChannel*, int)> &event, ePtr<eConnection> &connection)
{
	connection = new eConnection((iDVBChannel*)this, m_event.connect(event));
	return 0;
}

RESULT eDVBChannel::getState(int &state)
{
	state = m_state;
	return 0;
}

RESULT eDVBChannel::setCIRouting(const eDVBCIRouting &routing)
{
	return -1;
}

void eDVBChannel::SDTready(int result)
{
	ePyObject args, ret;
	bool ok=false;
	int tsid = 0, onid = 0;
	if (!result)
	{
		for (std::vector<ServiceDescriptionSection*>::const_iterator i = m_SDT->getSections().begin(); i != m_SDT->getSections().end(); ++i)
		{
			ok = true;
			tsid = (*i)->getTransportStreamId();
			onid = (*i)->getOriginalNetworkId();
			break;
		}
	}
	args = ok ? Py_BuildValue("(ii)", tsid, onid) : PyTuple_Pack(2, Py_None, Py_None);
	if (args)
		ret = PyObject_CallObject(m_tsid_onid_callback, args);
	/* The notification is consumed here, including if the Python function fails. */
	if (!ret)
		PyErr_Print();
	if (ret)
		Py_DECREF(ret);
	Py_XDECREF(args);
	Py_DECREF(m_tsid_onid_callback);
	m_tsid_onid_callback = ePyObject();
	m_tsid_onid_demux = 0;
	m_SDT = 0;
}

int iDVBChannel::hdsMotorDemux()
{
	ePtr<iDVBDemux> data;
	uint8_t id;
	if (getDemux(data, 0) || !data || data->getCADemuxID(id))
		return -1;
	int adapter = static_cast<eDVBDemux*>(data.operator->())->getAdapterNumber();
	return adapter < 0 ? -1 : (adapter << 8) | id;
}

int eDVBChannel::reserveDemux()
{
	ePtr<iDVBDemux> dmx;
	if (!getDemux(dmx, 0))
	{
		uint8_t id;
		if (!dmx->getCADemuxID(id))
			return id;
	}
	return -1;
}

RESULT eDVBChannel::requestTsidOnid(ePyObject callback)
{
	if (PyCallable_Check(callback))
	{
		if (!getDemux(m_tsid_onid_demux, 0))
		{
			m_SDT = new eTable<ServiceDescriptionSection>;
			CONNECT(m_SDT->tableReady, eDVBChannel::SDTready);
			if (m_SDT->start(m_tsid_onid_demux, eDVBSDTSpec()))
			{
				m_tsid_onid_demux = 0;
				m_SDT = 0;
			}
			else
			{
				Py_INCREF(callback);
				m_tsid_onid_callback = callback;
				return 0;
			}
		}
	}
	return -1;
}

RESULT eDVBChannel::getDemux(ePtr<iDVBDemux> &demux, int cap)
{
	ePtr<eDVBAllocatedDemux> &our_demux = (cap & capDecode) ? m_decoder_demux : m_demux;

#if HAVE_HISILICON || defined(__sh__) || HDS_CALCULATOR
	/* A playback channel (no frontend) feeds a single demux through the dvr device of that demux. The role asking
	   second (decoding or not) takes the demux the first role already holds; a second demux would get no data. */
	if (!our_demux && !m_frontend)
	{
		ePtr<eDVBAllocatedDemux> &other = (&our_demux == &m_demux) ? m_decoder_demux : m_demux;
		if (other)
			our_demux = other;
	}

#endif
	if (!our_demux)
	{
		demux = 0;

		if (m_mgr->allocateDemux(m_frontend ? (eDVBRegisteredFrontend*)*m_frontend : (eDVBRegisteredFrontend*)0, our_demux, cap))
			return -1;

		demux = *our_demux;

		/* don't hold a reference to the decoding demux, we don't need it. */

		/* FIXME: by dropping the 'allocated demux' in favour of the 'iDVBDemux',
		   the refcount is lost. thus, decoding demuxes are never allocated.

		   this poses a big problem for PiP. */

		if (cap & capHoldDecodeReference) // this is set in eDVBResourceManager::allocateDemux for Dm500HD/DM800 and DM8000
			;
		else if (cap & capDecode)
			our_demux = 0;
	}
	else
		demux = *our_demux;

	return 0;
}

RESULT eDVBChannel::getFrontend(ePtr<iDVBFrontend> &frontend)
{
	frontend = 0;
	if (!m_frontend)
		return -ENODEV;
	frontend = &m_frontend->get();
	if (frontend)
		return 0;
	return -ENODEV;
}

RESULT eDVBChannel::getCurrentFrontendParameters(ePtr<iDVBFrontendParameters> &param)
{
	param = m_current_frontend_parameters;
	return 0;
}

RESULT eDVBChannel::playFile(const char *file)
{
	eRawFile *f = new eRawFile();
	ePtr<iTsSource> source = f;

	if (f->open(file) < 0)
	{
		eDebug("can't open PVR file %s (%m)", file);
		return -ENOENT;
	}

	return playSource(source, file);
}

RESULT eDVBChannel::playSource(ePtr<iTsSource> &source, const char *streaminfo_file)
{
	ASSERT(!m_frontend);
	if (m_pvr_thread)
	{
		m_pvr_thread->stop();
		delete m_pvr_thread;
		m_pvr_thread = 0;
	}

	if (!source->valid())
	{
		eDebug("PVR source is not valid!");
		return -ENOENT;
	}

	m_tstools.setSource(source, streaminfo_file);

		/* DON'T EVEN THINK ABOUT FIXING THIS. FIX THE ATI SOURCES FIRST,
		   THEN DO A REAL FIX HERE! */

	if (m_pvr_fd_dst < 0)
	{
		/* (this codepath needs to be improved anyway.) */
#if HAVE_DVB_API_VERSION < 3
		m_pvr_fd_dst = open("/dev/pvr", O_WRONLY);
		if (m_pvr_fd_dst < 0)
		{
			eDebug("can't open /dev/pvr - you need to buy the new(!) $$$ box! (%m)"); // or wait for the driver to be improved.
			return -ENODEV;
		}
#else
		ePtr<eDVBAllocatedDemux> &demux = m_demux ? m_demux : m_decoder_demux;
		if (demux)
		{
#if defined(__sh__)
			eDVBRegisteredDemux *registered = *demux;
			m_pvr_fd_dst = demux->get().openDVRLast(O_WRONLY, registered->m_adapter->getNumDemux());
#else
			m_pvr_fd_dst = demux->get().openDVR(O_WRONLY);
#endif
			if (m_pvr_fd_dst < 0)
			{
				eDebug("can't open /dev/dvb/adapterX/dvrX - you need to buy the new(!) $$$ box! (%m)"); // or wait for the driver to be improved.
				return -ENODEV;
			}
		}
		else
		{
			eDebug("no demux allocated yet.. so its not possible to open the dvr device!!");
			return -ENODEV;
		}
#endif
	}

	m_pvr_thread = new eDVBChannelFilePush();
	m_pvr_thread->enablePVRCommit(1);
	m_pvr_thread->setStreamMode(1);
	m_pvr_thread->setScatterGather(this);
#if HAVE_HISILICON
	m_pvr_thread->setHoldWhenFull(m_playback_paused);
	m_pvr_thread->setTrickPlay(m_playback_trick);
#endif

	m_event(this, evtPreStart);

	m_pvr_thread->start(source, m_pvr_fd_dst);
	CONNECT(m_pvr_thread->m_event, eDVBChannel::pvrEvent);

	m_state = state_ok;
	m_stateChanged(this);

	return 0;
}

void eDVBChannel::stopSource()
{
	if (m_pvr_thread)
	{
		m_pvr_thread->stop();
		delete m_pvr_thread;
		m_pvr_thread = 0;
	}
	if (m_pvr_fd_dst >= 0)
		::close(m_pvr_fd_dst);
	ePtr<iTsSource> d;
	m_tstools.setSource(d);
}

void eDVBChannel::stopFile()
{
	stopSource();
}

#if HAVE_HISILICON
void eDVBChannel::setPlaybackPaused(bool paused)
{
	m_playback_paused = paused;
	if (m_pvr_thread)
		m_pvr_thread->setHoldWhenFull(paused);
}

void eDVBChannel::setPlaybackTrick(bool trick)
{
	m_playback_trick = trick;
	if (m_pvr_thread)
		m_pvr_thread->setTrickPlay(trick);
}

#endif
void eDVBChannel::setCueSheet(eCueSheet *cuesheet)
{
	m_conn_cueSheetEvent = 0;
	m_cue = cuesheet;
	if (m_cue)
		m_cue->connectEvent(sigc::mem_fun(*this, &eDVBChannel::cueSheetEvent), m_conn_cueSheetEvent);
}

RESULT eDVBChannel::getLength(pts_t &len)
{
	return m_tstools.calcLen(len);
}

RESULT eDVBChannel::getCurrentPosition(iDVBDemux *decoding_demux, pts_t &pos, int mode)
{
	if (!decoding_demux)
		return -1;

	pts_t now;

	int r;

	if (mode == 0) /* demux */
	{
		r = decoding_demux->getSTC(now, 0);
		if (r)
		{
			eDebug("demux getSTC failed");
			return -1;
		}
	} else
		now = pos; /* fixup supplied */

	off_t off = 0; /* TODO: fixme */
	r = m_tstools.fixupPTS(off, now);
	if (r)
	{
		eDebug("fixup PTS failed");
		return -1;
	}

	pos = now;

	return 0;
}

void eDVBChannel::flushPVR(iDVBDemux *decoding_demux)
{
			/* when seeking, we have to ensure that all buffers are flushed.
			   there are basically 3 buffers:
			   a.) the filepush's internal buffer
			   b.) the PVR buffer (before demux)
			   c.) the ratebuffer (after demux)

			   it's important to clear them in the correct order, otherwise
			   the ratebuffer (for example) would immediately refill from
			   the not-yet-flushed PVR buffer.
			*/

	m_pvr_thread->pause();
		/* flush internal filepush buffer */
	m_pvr_thread->flush();
		/* HACK: flush PVR buffer */
	::ioctl(m_pvr_fd_dst, 0);

		/* flush ratebuffers (video, audio) */
	if (decoding_demux)
		decoding_demux->flush();

		/* demux will also flush all decoder.. */
		/* resume will re-query the SG */
	m_pvr_thread->resume();
}

DEFINE_REF(eCueSheet);

eCueSheet::eCueSheet()
{
	m_skipmode_ratio = 0;
}

void eCueSheet::seekTo(int relative, const pts_t &pts)
{
	m_lock.WrLock();
	m_seek_requests.push_back(std::pair<int, pts_t>(relative, pts));
	m_lock.Unlock();
	m_event(evtSeek);
}

void eCueSheet::clear()
{
	m_lock.WrLock();
	m_spans.clear();
	m_lock.Unlock();
}

void eCueSheet::addSourceSpan(const pts_t &begin, const pts_t &end)
{
	ASSERT(begin < end);
	m_lock.WrLock();
	m_spans.push_back(std::pair<pts_t, pts_t>(begin, end));
	m_lock.Unlock();
}

void eCueSheet::commitSpans()
{
	m_event(evtSpanChanged);
}

void eCueSheet::setSkipmode(const pts_t &ratio)
{
	m_lock.WrLock();
	m_skipmode_ratio = ratio;
	m_lock.Unlock();
	m_event(evtSkipmode);
}

void eCueSheet::setDecodingDemux(iDVBDemux *demux, iTSMPEGDecoder *decoder)
{
	m_decoding_demux = demux;
	m_decoder = decoder;
}

RESULT eCueSheet::connectEvent(const sigc::slot<void(int)> &event, ePtr<eConnection> &connection)
{
	connection = new eConnection(this, m_event.connect(event));
	return 0;
}

// A speech reader never retargets a demux owned by a decoder, recorder, stream or scan.
RESULT eDVBResourceManager::allocateSpeechDemux(eDVBRegisteredFrontend *fe, int excluded, ePtr<eDVBAllocatedDemux> &demux)
{
 if (!fe) return -1;
 for (auto i = m_demux.begin(); i != m_demux.end(); ++i)
 {
  uint8_t id = 0;
  if (i->m_inuse || i->m_adapter != fe->m_adapter || i->m_demux->getCADemuxID(id) || id == excluded) continue;
  if (i->m_demux->setSourceFrontend(fe->m_frontend->getDVBID())) continue;
  i->m_hds_speech = true;
  demux = new eDVBAllocatedDemux(i);
  return 0;
 }
 return -1;
}
RESULT eDVBChannel::getSpeechDemux(int excluded, ePtr<eDVBAllocatedDemux> &demux)
{
 return m_frontend ? m_mgr->allocateSpeechDemux((eDVBRegisteredFrontend*)*m_frontend, excluded, demux) : -1;
}
