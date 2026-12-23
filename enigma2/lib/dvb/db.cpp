/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <regex.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <set>
#include <lib/dvb/db.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/frontend.h>
#include <lib/dvb/hdsgrad.h>
#include <lib/dvb/hdslistetext.h>
#include <lib/dvb/hdsmultistream.h>
#include <lib/dvb/hdsterestru.h>
#include <lib/dvb/hdsatsc.h>
#include <lib/dvb/hdsvct.h>
#include <lib/dvb/epgcache.h>
#include <lib/base/eenv.h>
#include <lib/base/eerror.h>
#include <lib/base/estring.h>
#include <lib/base/xmltree.h>
#include <dvbsi++/service_description_section.h>
#include <dvbsi++/descriptor_tag.h>
#include <dvbsi++/service_descriptor.h>
#include <dvbsi++/satellite_delivery_system_descriptor.h>

DEFINE_REF(eDVBService);

/* HDSatelit: a bouquet changed since the channel numbers were given (eDVBDB::renumberBouquet). The numbers are given
   again at the next reading of a bouquet (eDVBDB::startQuery), not at every change: a plugin that adds thousands of
   channels one by one does not renumber all the bouquets thousands of times. */
static bool hdsRenumberPending = false;

RESULT eBouquet::addService(const eServiceReference &ref, eServiceReference before)
{
	list::iterator it =
		std::find(m_services.begin(), m_services.end(), ref);
	if ( it != m_services.end() )
		return -1;
	if (before.valid())
	{
		it = std::find(m_services.begin(), m_services.end(), before);
		m_services.insert(it, ref);
	}
	else
		m_services.push_back(ref);
	hdsRenumberPending = true;
	return 0;
}

RESULT eBouquet::removeService(const eServiceReference &ref)
{
	list::iterator it =
		std::find(m_services.begin(), m_services.end(), ref);
	if ( it == m_services.end() )
		return -1;
	m_services.erase(it);
	hdsRenumberPending = true;
	return 0;
}

RESULT eBouquet::moveService(const eServiceReference &ref, unsigned int pos)
{
	if ( pos < 0 || pos >= m_services.size() )
		return -1;
	++pos;
	list::iterator source=m_services.end();
	list::iterator dest=m_services.end();
	bool forward = false;
	for (list::iterator it(m_services.begin()); it != m_services.end(); ++it)
	{
		if (dest == m_services.end() && !--pos)
			dest = it;
		if (*it == ref)
		{
			source = it;
			forward = pos>0;
		}
		if (dest != m_services.end() && source != m_services.end())
			break;
	}
	if (dest == m_services.end() || source == m_services.end() || source == dest)
		return -1;
	while (source != dest)
	{
		if (forward)
			std::iter_swap(source++, source);
		else
			std::iter_swap(source--, source);
	}
	hdsRenumberPending = true;
	return 0;
}

RESULT eBouquet::flushChanges()
{
	/* the bouquet calls of the plugins (addOrUpdateBouquet, appendServicesToBouquet, removeBouquet) change the lists
	   and then write them here */
	hdsRenumberPending = true;
	FILE *f=fopen(eEnv::resolve("${sysconfdir}/enigma2/" + m_filename).c_str(), "w");
	if (!f)
		return -1;
	if ( fprintf(f, "#NAME %s\r\n", m_bouquet_name.c_str()) < 0 )
		goto err;
	for (list::iterator i(m_services.begin()); i != m_services.end(); ++i)
	{
		eServiceReference tmp = *i;
		std::string str = tmp.path;
		if ( fprintf(f, "#SERVICE %s\r\n", tmp.toString().c_str()) < 0 )
			goto err;
		if ( i->name.length() )
			if ( fprintf(f, "#DESCRIPTION %s\r\n", i->name.c_str()) < 0 )
				goto err;
	}
	fclose(f);
	return 0;
err:
	fclose(f);
	eDebug("couldn't write file %s", m_filename.c_str());
	return -1;
}

RESULT eBouquet::setListName(const std::string &name)
{
	m_bouquet_name = name;
	return 0;
}

eDVBService::eDVBService()
	:m_cache(0), m_flags(0)
{
}

eDVBService::~eDVBService()
{
	delete [] m_cache;
}

eDVBService &eDVBService::operator=(const eDVBService &s)
{
	m_service_name = s.m_service_name;
	m_service_name_sort = s.m_service_name_sort;
	m_provider_name = s.m_provider_name;
	m_flags = s.m_flags;
	m_ca = s.m_ca;
	copyCache(s.m_cache);
	return *this;
}

void eDVBService::genSortName()
{
	m_service_name_sort = removeDVBChars(m_service_name);
	makeUpper(m_service_name_sort);
	while ((!m_service_name_sort.empty()) && m_service_name_sort[0] == ' ')
		m_service_name_sort.erase(0, 1);

		/* put unnamed services at the end, not at the beginning. */
	if (m_service_name_sort.empty())
		m_service_name_sort = "\xFF";
}

RESULT eDVBService::getName(const eServiceReference &ref, std::string &name)
{
	if ((m_flags & eDVBDB::hdsServiciuLipsa) && ref.type == eServiceReference::idDVB && ref.path.empty() &&
		!(ref.flags & (eServiceReference::isDirectory | eServiceReference::isMarker | eServiceReference::isGroup)))
		name = "<n/a>";
	else if (!ref.name.empty())
		name = ref.name; // use renamed service name..
	else if (!m_service_name.empty())
		name = m_service_name;
	else
		name = "(...)";
	return 0;
}

RESULT eDVBService::getEvent(const eServiceReference &ref, ePtr<eServiceEvent> &ptr, time_t start_time)
{
	/* after ~eEPGCache (output) getInstance() gives 0: no guide, no broadcast */
	eEPGCache *epg = eEPGCache::getInstance();
	return epg ? epg->lookupEventTime(ref, start_time, ptr) : -1;
}

int eDVBService::isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate)
{
	ePtr<eDVBResourceManager> res_mgr;
	if ( eDVBResourceManager::getInstance( res_mgr ) )
		eDebug("isPlayble... no res manager!!");
	else
	{
		eDVBChannelID chid, chid_ignore;
		((const eServiceReferenceDVB&)ref).getChannelID(chid);
		((const eServiceReferenceDVB&)ignore).getChannelID(chid_ignore);
		return res_mgr->canAllocateChannel(chid, chid_ignore, simulate);
	}
	return 0;
}

int eDVBService::checkFilter(const eServiceReferenceDVB &ref, const eDVBChannelQuery &query)
{
	int res = 0;
	switch (query.m_type)
	{
	case eDVBChannelQuery::tName:
		res = m_service_name_sort == query.m_string;
		break;
	case eDVBChannelQuery::tProvider:
		if (query.m_string == "Unknown" && m_provider_name.empty())
			res = 1;
		else
			res = m_provider_name == query.m_string;
		break;
	case eDVBChannelQuery::tType:
	{
		int service_type = ref.getServiceType();
		if (query.m_int == 1) // TV Service
		{
			// Hack for dish network
			int onid = ref.getOriginalNetworkID().get();
			if (onid >= 0x1001 && onid <= 0x100b)
			{
				static int dish_tv_types[] = { 128, 133, 137, 140, 144, 145, 150, 154, 160, 163, 164, 165, 166, 167, 168, 173, 174 };
				static size_t dish_tv_num_types = sizeof(dish_tv_types) / sizeof(int);
				if (std::binary_search(dish_tv_types, dish_tv_types + dish_tv_num_types, service_type))
					return true;
			}
		}
		res = service_type == query.m_int;
		break;
	}
	case eDVBChannelQuery::tBouquet:
		res = 0;
		break;
	case eDVBChannelQuery::tSatellitePosition:
		res = ((unsigned int)ref.getDVBNamespace().get())>>16 == (unsigned int)query.m_int;
		break;
	case eDVBChannelQuery::tFlags:
		res = (m_flags & query.m_int) == query.m_int;
		break;
	case eDVBChannelQuery::tChannelID:
	{
		eDVBChannelID chid;
		ref.getChannelID(chid);
		res = chid == query.m_channelid;
		break;
	}
	case eDVBChannelQuery::tAND:
		res = checkFilter(ref, *query.m_p1) && checkFilter(ref, *query.m_p2);
		break;
	case eDVBChannelQuery::tOR:
		res = checkFilter(ref, *query.m_p1) || checkFilter(ref, *query.m_p2);
		break;
	case eDVBChannelQuery::tAny:
		res = 1;
		break;
	}

	if (query.m_inverse)
		return !res;
	else
		return res;
}

bool eDVBService::cacheEmpty()
{
	if (m_cache)
		for (int i=0; i < cacheMax; ++i)
			if (m_cache[i] != -1)
				return false;
	return true;
}

void eDVBService::initCache()
{
	m_cache = new int[cacheMax];
	memset(m_cache, -1, sizeof(int) * cacheMax);
}

void eDVBService::copyCache(int *source)
{
	if (source)
	{
		if (!m_cache)
			m_cache = new int[cacheMax];
		memcpy(m_cache, source, cacheMax * sizeof(int));
	}
	else
	{
		delete [] m_cache;
		m_cache = 0;
	}
}

int eDVBService::getCacheEntry(cacheID id)
{
	if (id >= cacheMax || !m_cache)
		return -1;
	return m_cache[id];
}

void eDVBService::setCacheEntry(cacheID id, int pid)
{
	if (!m_cache)
		initCache();
	if (id < cacheMax)
		m_cache[id] = pid;
}

namespace
{
	/* type of audio track (eDVBAudio in lib/dvb/decoder.h: aMPEG 0, aAC3 1, aDTS 2, aAAC 3, aAACHE 4, aLPCM
	   5, aDTSHD 6, aDDP 7) and its entry from cache; in the order the remembered track is searched (AC3 before
	   MPEG, as before, when an old lamedb has both) */
	struct SunetTinut
	{
		int fel;
		eDVBService::cacheID intrare;
	};
	const SunetTinut SUNET_TINUT[] = {
		{ 1, eDVBService::cAC3PID },
		{ 0, eDVBService::cAPID },
		{ 7, eDVBService::cDDPPID },
		{ 4, eDVBService::cAACHEAPID },
		{ 3, eDVBService::cAACAPID },
		{ 2, eDVBService::cDTSPID },
		{ 5, eDVBService::cLPCMPID },
		{ 6, eDVBService::cDTSHDPID },
	};
	const int SUNET_TINUT_NR = sizeof(SUNET_TINUT) / sizeof(SUNET_TINUT[0]);
}

int eDVBService::getCachedAudio(int &type)
{
	type = -1;
	if (!m_cache)
		return -1;
	for (int i = 0; i < SUNET_TINUT_NR; ++i)
	{
		int pid = m_cache[SUNET_TINUT[i].intrare];
		if (pid != -1)
		{
			type = SUNET_TINUT[i].fel;
			return pid;
		}
	}
	return -1;
}

void eDVBService::setCachedAudio(int pid, int type)
{
	for (int i = 0; i < SUNET_TINUT_NR; ++i)
		setCacheEntry(SUNET_TINUT[i].intrare, SUNET_TINUT[i].fel == type ? pid : -1);
}

DEFINE_REF(eDVBDB);

/* scan providers with broken grade repaired at the last lamedb read (lib/dvb/hdsgrad.h) */
static int furnizori_reparati = 0;

void eDVBDB::reloadServicelist()
{
	loadServicelist(eEnv::resolve("${sysconfdir}/enigma2/lamedb").c_str());
}

void eDVBDB::parseServiceData(ePtr<eDVBService> s, std::string str)
{
	while ((!str.empty()) && str[1]==':') // new: p:, f:, c:%02d...
	{
		size_t c=str.find(',');
		char p=str[0];
		std::string v;
		if (c == std::string::npos)
		{
			v=str.substr(2);
			str="";
		} else
		{
			v=str.substr(2, c-2);
			str=str.substr(c+1);
		}
//		eDebug("%c ... %s", p, v.c_str());
		if (p == 'p')
		{
			s->m_provider_name=v;
			if (hdsgrad::reparaGradStricat(s->m_provider_name))
				++furnizori_reparati;
		}
		else if (p == 'f')
		{
			sscanf(v.c_str(), "%x", &s->m_flags);
		} else if (p == 'c')
		{
			int cid, val;
			sscanf(v.c_str(), "%02d%x", &cid, &val);
			s->setCacheEntry((eDVBService::cacheID)cid,val);
		} else if (p == 'C')
		{
			int val;
			sscanf(v.c_str(), "%04x", &val);
			s->m_ca.push_back((uint16_t)val);
		}
	}
}

/* A whole row, including after expanding old names to UTF8.
   Memory is reused and holds only the longest row, not the whole file.
   The final newline helps the old parser even when the last row ends at EOF. */
static char *hdsCitesteRand(FILE *f, std::string &text)
{
	char fragment[1024];
	text.clear();
	while (fgets(fragment, sizeof(fragment), f))
	{
		text += fragment;
		if (!text.empty() && text[text.size() - 1] == '\n')
			break;
	}
	if (ferror(f))
	{
		eWarning("[eDVBDB] eroare la citirea unui rand din lista de canale");
		text.clear();
		return 0;
	}
	if (text.empty())
		return 0;
	if (text[text.size() - 1] == '\n')
	{
		if (text.size() > 1 && text[text.size() - 2] == '\r')
			text.erase(text.size() - 2, 1);
	}
	else
	{
		if (text[text.size() - 1] == '\r')
			text.erase(text.size() - 1, 1);
		text += '\n';
	}
	return &text[0];
}

/* AS1028: a service name with CR/LF from the SDT was written over several rows ("Viasat History HD\r\n" gave the
   rows name, empty, p:...), so the provider row was lost and the p: row was skipped as a broken key. In lamedb 4 the
   third row of a service always starts with "p:": the rows before it are pieces of the name, as long as none of them
   is "end" or a service key. Returns true with the joined name and the p: row (without '\n'); otherwise the file
   goes back to where it was and the old reading stays. */
static bool hdsNumeRupt(FILE *f, std::string &nume, const std::string &primul, std::string &rand_p)
{
	if (primul == "end" || hdslistetext::randCheieServiciu(primul.c_str()))
		return false;
	long inapoi = ftell(f);
	if (inapoi < 0)
		return false;
	std::string bucati = nume + "\n" + primul;
	std::string urm;
	for (int k = 0; k < 4; ++k)
	{
		char *l = hdsCitesteRand(f, urm);
		if (!l)
			break;
		if (l[0] == 'p' && l[1] == ':')
		{
			urm.erase(urm.size() - 1);
			nume = hdslistetext::faraRanduri(bucati);
			rand_p = urm;
			return true;
		}
		if (!strcmp(l, "end\n") || hdslistetext::randCheieServiciu(l))
			break;
		urm.erase(urm.size() - 1);
		bucati += "\n" + urm;
	}
	fseek(f, inapoi, SEEK_SET);
	return false;
}

	/* THIS CODE IS BAD. it should be replaced by somethine better. */
void eDVBDB::loadServicelist(const char *file)
{
	eDebug("---- opening lame channel db");
	FILE *f=fopen(file, "rt");
	if (!f) {
		eDebug("can't open %s: %m", file);
		return;
	}

	std::string rand;
	char *line = 0;
	int version=3;
	if ((!(line = hdsCitesteRand(f, rand))) || sscanf(line, "eDVB services /%d/", &version) != 1)
	{
		eDebug("not a valid servicefile");
		fclose(f);
		return;
	}
	eDebug("reading services (version %d)", version);
	furnizori_reparati = 0;
	if ((!(line = hdsCitesteRand(f, rand))) || strcmp(line, "transponders\n"))
	{
		eDebug("services invalid, no transponders");
		fclose(f);
		return;
	}

	// clear all transponders

	while (!feof(f))
	{
		if (!(line = hdsCitesteRand(f, rand)))
			break;
		if (!strcmp(line, "end\n"))
			break;
		int dvb_namespace=-1, transport_stream_id=-1, original_network_id=-1;
		sscanf(line, "%x:%x:%x", &dvb_namespace, &transport_stream_id, &original_network_id);
		if (original_network_id == -1)
			continue;
		eDVBChannelID channelid = eDVBChannelID(
			eDVBNamespace(dvb_namespace),
			eTransportStreamID(transport_stream_id),
			eOriginalNetworkID(original_network_id));

		ePtr<eDVBFrontendParameters> feparm = new eDVBFrontendParameters;
		while (!feof(f))
		{
			if (!(line = hdsCitesteRand(f, rand)))
				break;
			if (!strcmp(line, "/\n"))
				break;
			if (line[1]=='s')
			{
				// after pilot can follow is_id:pls_code:pls_mode and t2mi_plp_id:t2mi_pid (lib/dvb/hdsmultistream.h)
				eDVBFrontendParametersSatellite sat;
				hdsms::LinieSatelit l;
				hdsms::citesteLinieSatelit(line+3, version, l);
				sat.frequency = l.frequency;
				sat.symbol_rate = l.symbol_rate;
				sat.polarisation = l.polarisation;
				sat.fec = l.fec;
				sat.orbital_position = l.orbital_position;
				sat.inversion = l.inversion;
				sat.system = l.system;
				sat.modulation = l.modulation;
				sat.rolloff = l.rolloff;
				sat.pilot = l.pilot;
				sat.is_id = l.is_id;
				sat.pls_mode = l.pls_mode;
				sat.pls_code = l.pls_code;
				sat.t2mi_plp_id = l.t2mi_plp_id;
				sat.t2mi_pid = l.t2mi_pid;
				feparm->setDVBS(sat);
				feparm->setFlags(l.flags);
			} else if (line[1]=='t')
			{
				// 10 fields (old lists: DVB-T), 11 or 12 with system:plp_id (lib/dvb/hdsterestru.h)
				eDVBFrontendParametersTerrestrial ter;
				hdster::LinieTerestru l;
				hdster::citesteLinieTerestru(line+3, l);
				ter.frequency = l.frequency;
				ter.bandwidth = l.bandwidth;
				ter.code_rate_HP = l.code_rate_HP;
				ter.code_rate_LP = l.code_rate_LP;
				ter.modulation = l.modulation;
				ter.transmission_mode = l.transmission_mode;
				ter.guard_interval = l.guard_interval;
				ter.hierarchy = l.hierarchy;
				ter.inversion = l.inversion;
				ter.system = l.system;
				ter.plp_id = l.plp_id;
				feparm->setDVBT(ter);
				feparm->setFlags(l.flags);
			} else if (line[1]=='c')
			{
				eDVBFrontendParametersCable cab;
				int frequency, symbol_rate,
					inversion=eDVBFrontendParametersCable::Inversion_Unknown,
					modulation=eDVBFrontendParametersCable::Modulation_Auto,
					fec_inner=eDVBFrontendParametersCable::FEC_Auto,
					flags=0;
				sscanf(line+3, "%d:%d:%d:%d:%d:%d", &frequency, &symbol_rate, &inversion, &modulation, &fec_inner, &flags);
				cab.frequency = frequency;
				cab.fec_inner = fec_inner;
				cab.inversion = inversion;
				cab.symbol_rate = symbol_rate;
				cab.modulation = modulation;
				feparm->setDVBC(cab);
				feparm->setFlags(flags);
			} else if (line[1]=='a')
			{
				// ATSC: frequency:inversion:modulation:flags:system (lib/dvb/hdsatsc.h, OE-Alliance list format); until
				// 0.8.0 the row was skipped and the transponder remained without data
				eDVBFrontendParametersATSC atsc;
				hdsatsc::LinieAtsc l;
				hdsatsc::citesteLinieAtsc(line+3, l);
				atsc.frequency = l.frequency;
				atsc.inversion = l.inversion;
				atsc.modulation = l.modulation;
				atsc.system = l.system;
				feparm->setATSC(atsc);
				feparm->setFlags(l.flags);
			}
		}
		addChannelToList(channelid, feparm);
	}

	if ((!(line = hdsCitesteRand(f, rand))) || strcmp(line, "services\n"))
	{
		eDebug("services invalid, no services");
		return;
	}

	// clear all services

	int count=0;

	while (!feof(f))
	{
		if (!(line = hdsCitesteRand(f, rand)))
			break;
		if (!strcmp(line, "end\n"))
			break;

		int service_id=-1, dvb_namespace, transport_stream_id=-1, original_network_id=-1, service_type=-1, service_number=-1;
		sscanf(line, "%x:%x:%x:%x:%d:%d", &service_id, &dvb_namespace, &transport_stream_id, &original_network_id, &service_type, &service_number);
		if (service_number == -1)
			continue;
		ePtr<eDVBService> s = new eDVBService;
		eServiceReferenceDVB ref =
						eServiceReferenceDVB(
						eDVBNamespace(dvb_namespace),
						eTransportStreamID(transport_stream_id),
						eOriginalNetworkID(original_network_id),
						eServiceID(service_id),
						service_type);
		count++;
		if (!(line = hdsCitesteRand(f, rand)))
			break;
		if (strlen(line))
			line[strlen(line)-1]=0;

		s->m_service_name = hdslistetext::textUtf8(line);
		s->genSortName();
		std::string nume_rupt(line);

		if (!(line = hdsCitesteRand(f, rand)))
			break;
		if (strlen(line))
			line[strlen(line)-1]=0;
		std::string rand_p;
		if (version >= 4 && !(line[0] == 'p' && line[1] == ':') && hdsNumeRupt(f, nume_rupt, line, rand_p))
		{
			s->m_service_name = hdslistetext::textUtf8(nume_rupt);
			s->genSortName();
			line = &rand_p[0];
		}
		if (line[1]!=':')	// old ... (only service_provider)
		{
			s->m_provider_name=line;
			if (hdsgrad::reparaGradStricat(s->m_provider_name))
				++furnizori_reparati;
		}
		else
			parseServiceData(s, line);
		s->m_provider_name = hdslistetext::textUtf8(s->m_provider_name);
		addService(ref, s);
	}

	eEPGCache::updateServiceNames(m_services);
	eDebug("loaded %d services", count);
	if (furnizori_reparati)
		eDebug("[eDVBDB] %d furnizori de scanare cu gradul stricat, reparati (se scriu la urmatoarea salvare)",
			furnizori_reparati);

	fclose(f);
}

/* LSV1012A: two names cannot be changed atomically together. The old v5 copy
   is withdrawn and synchronized before the v4 base change. Upon interruption, a
   good backup remains, never an old v5 under the name used by consumers.
   The backup also signals the next save that v5 must be rebuilt. */
namespace
{
	class HdsListaPregatita
	{
		std::string temporar;
		FILE *fisier;
	public:
		HdsListaPregatita(): fisier(0) {}
		~HdsListaPregatita()
		{
			if (fisier) fclose(fisier);
			if (!temporar.empty()) unlink(temporar.c_str());
		}
		FILE *deschide(const std::string &cale)
		{
			temporar = cale + ".hds-nou-XXXXXX";
			int fd = mkstemp(&temporar[0]);
			if (fd < 0) { temporar.clear(); return 0; }
			struct stat st;
			mode_t mod = stat(cale.c_str(), &st) == 0 ? st.st_mode & 0777 : 0644;
			if (fchmod(fd, mod)) { close(fd); return 0; }
			fisier = fdopen(fd, "w");
			if (!fisier) close(fd);
			return fisier;
		}
		bool termina()
		{
			bool bun = !ferror(fisier);
			if (fflush(fisier)) bun = false;
			if (bun && fsync(fileno(fisier))) bun = false;
			if (fclose(fisier)) bun = false;
			fisier = 0;
			return bun;
		}
		bool pune(const std::string &cale)
		{
			if (rename(temporar.c_str(), cale.c_str())) return false;
			temporar.clear();
			return true;
		}
	private:
		HdsListaPregatita(const HdsListaPregatita &);
		HdsListaPregatita &operator=(const HdsListaPregatita &);
	};

	/* FLH2112A: the list text, made in RAM first. An interface stop used to rewrite lamedb and lamedb5 (~750 KB with
	   fsync) even when no channel had changed, and the new date made the search index rebuild and rewrite its own
	   files. The files on flash are now touched only when their content differs. */
	class HdsListaInMemorie
	{
		char *text;
		size_t marime;
		FILE *fisier;
	public:
		HdsListaInMemorie(): text(0), marime(0), fisier(0) {}
		~HdsListaInMemorie()
		{
			if (fisier) fclose(fisier);
			free(text);
		}
		FILE *deschide() { return fisier = open_memstream(&text, &marime); }
		bool termina()
		{
			bool bun = !ferror(fisier);
			if (fclose(fisier)) bun = false;
			fisier = 0;
			if (!bun) { free(text); text = 0; marime = 0; }
			return bun;
		}
		bool are() const { return text && marime; }
		bool scrie(FILE *f) const { return fwrite(text, 1, marime, f) == marime; }
		/* the file already holds exactly this text */
		bool laFel(const std::string &cale) const
		{
			if (!are()) return false;
			FILE *f = fopen(cale.c_str(), "re");
			if (!f) return false;
			struct stat st;
			bool egal = !fstat(fileno(f), &st) && S_ISREG(st.st_mode) && (size_t)st.st_size == marime;
			char bucata[16384];
			for (size_t poz = 0; egal && poz < marime; )
			{
				size_t n = fread(bucata, 1, sizeof(bucata), f);
				if (!n || n > marime - poz || memcmp(bucata, text + poz, n)) egal = false;
				poz += n;
			}
			fclose(f);
			return egal;
		}
	private:
		HdsListaInMemorie(const HdsListaInMemorie &);
		HdsListaInMemorie &operator=(const HdsListaInMemorie &);
	};

	/* Parameters are produced only once by existing HDS serializers. In
	   v5 only the optional satellite field separators are different. */
	std::string hdsParametriLista5(const char *rand)
	{
		std::string text(rand);
		size_t poz = 0;
		for (int camp = 1; camp <= 14; ++camp)
		{
			poz = text.find(':', poz);
			if (poz == std::string::npos) break;
			if (camp == 11) { text.replace(poz, 1, ",MIS/PLS:"); poz += 9; }
			else if (camp == 14) { text.replace(poz, 1, ",T2MI:"); poz += 6; }
			else ++poz;
		}
		return text;
	}
}

void eDVBDB::saveServicelist(const char *file)
{
	const std::string cale(file);
	const size_t slash = cale.rfind('/');
	const std::string nume = cale.substr(slash == std::string::npos ? 0 : slash + 1);
	const std::string cale5 = cale + "5", rezerva5 = cale5 + ".hds-precedent";
	struct stat st;
	bool exista5 = false, sincronizeaza5 = false;
	if (nume == "lamedb")
	{
		if (lstat(cale5.c_str(), &st) == 0)
		{
			if (!S_ISREG(st.st_mode)) { eWarning("[eDVBDB] lamedb5 nu este fisier obisnuit"); return; }
			exista5 = true;
		}
		else if (errno != ENOENT) { eWarning("[eDVBDB] nu pot verifica lamedb5: %m"); return; }
		sincronizeaza5 = exista5;
		if (lstat(rezerva5.c_str(), &st) == 0)
		{
			if (!S_ISREG(st.st_mode)) { eWarning("[eDVBDB] rezerva lamedb5 nu este fisier obisnuit"); return; }
			sincronizeaza5 = true;
		}
		else if (errno != ENOENT) { eWarning("[eDVBDB] nu pot verifica rezerva lamedb5: %m"); return; }
	}
	/* without memory for the text, the lists are written directly, as before */
	HdsListaInMemorie text4, text5;
	FILE *f = text4.deschide();
	if (f) { hdsScrieServicelist(f, false); text4.termina(); }
	if (sincronizeaza5 && text4.are() && (f = text5.deschide()) != 0) { hdsScrieServicelist(f, true); text5.termina(); }
	if (text4.laFel(cale) && (!sincronizeaza5 || text5.laFel(cale5)))
	{
		eDebug("[eDVBDB] lista de canale neschimbata, fisierele raman cum sunt");
		return;
	}
	HdsListaPregatita lista4, lista5;
	f = lista4.deschide(cale);
	if (!f) { eWarning("[eDVBDB] nu pot pregati lamedb: %m"); return; }
	if (!text4.are()) hdsScrieServicelist(f, false);
	else if (!text4.scrie(f)) { eWarning("[eDVBDB] scriere lamedb nereusita: %m"); return; }
	if (!lista4.termina()) { eWarning("[eDVBDB] scriere lamedb nereusita: %m"); return; }
	if (sincronizeaza5)
	{
		f = lista5.deschide(cale5);
		if (!f) { eWarning("[eDVBDB] nu pot pregati lamedb5: %m"); return; }
		if (!text5.are()) hdsScrieServicelist(f, true);
		else if (!text5.scrie(f)) { eWarning("[eDVBDB] scriere lamedb5 nereusita: %m"); return; }
		if (!lista5.termina()) { eWarning("[eDVBDB] scriere lamedb5 nereusita: %m"); return; }
	}
	const std::string dosar = slash == std::string::npos ? "." : cale.substr(0, slash + 1);
	int director = open(dosar.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (director < 0) { eWarning("[eDVBDB] nu pot deschide dosarul listei: %m"); return; }
	bool bun = true;
	if (exista5)
		bun = rename(cale5.c_str(), rezerva5.c_str()) == 0 && fsync(director) == 0;
	if (bun) bun = lista4.pune(cale) && fsync(director) == 0;
	if (bun && sincronizeaza5) bun = lista5.pune(cale5) && fsync(director) == 0;
	if (!bun)
		eWarning("[eDVBDB] salvare incompleta: %m; rezerva lamedb5 ramane separata");
	close(director);
}

void eDVBDB::hdsScrieServicelist(FILE *f, bool versiune5)
{
	eDebug("---- saving lame channel db");
	int channels=0, services=0;
	fprintf(f, "eDVB services /%d/\n", versiune5 ? 5 : 4);
	if (!versiune5) fprintf(f, "transponders\n");
	for (std::map<eDVBChannelID, channel>::const_iterator i(m_channels.begin());
			i != m_channels.end(); ++i)
	{
		const eDVBChannelID &chid = i->first;
		const channel &ch = i->second;

		fprintf(f, versiune5 ? "t:%08x:%04x:%04x," : "%08x:%04x:%04x\n", chid.dvbnamespace.get(),
				chid.transport_stream_id.get(), chid.original_network_id.get());
		eDVBFrontendParametersSatellite sat;
		eDVBFrontendParametersTerrestrial ter;
		eDVBFrontendParametersCable cab;
		eDVBFrontendParametersATSC atsc;
		unsigned int flags;  // flagOnlyFree yet..
		ch.m_frontendParameters->getFlags(flags);
		if (!ch.m_frontendParameters->getDVBS(sat))
		{
			// DVB-S: 7 fields; DVB-S2: 11; with stream or PLS (and T2-MI) 3 more (and 2), only when different from default
			hdsms::LinieSatelit l;
			l.frequency = sat.frequency;
			l.symbol_rate = sat.symbol_rate;
			l.polarisation = sat.polarisation;
			l.fec = sat.fec;
			l.orbital_position = sat.orbital_position;
			l.inversion = sat.inversion;
			l.flags = flags;
			l.system = sat.system == eDVBFrontendParametersSatellite::System_DVB_S2 ? 1 : 0;
			l.modulation = sat.modulation;
			l.rolloff = sat.rolloff;
			l.pilot = sat.pilot;
			l.is_id = sat.is_id;
			l.pls_mode = sat.pls_mode;
			l.pls_code = sat.pls_code;
			l.t2mi_plp_id = sat.t2mi_plp_id;
			l.t2mi_pid = sat.t2mi_pid;
			char rand[160];
			hdsms::scrieLinieSatelit(rand, sizeof(rand), l);
			if (versiune5) fprintf(f, "s:%s\n", hdsParametriLista5(rand).c_str());
			else fprintf(f, "\ts %s\n", rand);
		}
		else if (!ch.m_frontendParameters->getDVBT(ter))
		{
			// 12 fields: after flags system:plp_id (lib/dvb/hdsterestru.h)
			hdster::LinieTerestru l;
			l.frequency = ter.frequency;
			l.bandwidth = ter.bandwidth;
			l.code_rate_HP = ter.code_rate_HP;
			l.code_rate_LP = ter.code_rate_LP;
			l.modulation = ter.modulation;
			l.transmission_mode = ter.transmission_mode;
			l.guard_interval = ter.guard_interval;
			l.hierarchy = ter.hierarchy;
			l.inversion = ter.inversion;
			l.flags = flags;
			l.system = ter.system;
			l.plp_id = ter.plp_id;
			char rand[160];
			hdster::scrieLinieTerestru(rand, sizeof(rand), l);
			fprintf(f, versiune5 ? "t:%s\n" : "\tt %s\n", rand);
		}
		else if (!ch.m_frontendParameters->getDVBC(cab))
		{
			fprintf(f, versiune5 ? "c:%d:%d:%d:%d:%d:%d:0\n" : "\tc %d:%d:%d:%d:%d:%d\n",
				cab.frequency, cab.symbol_rate, cab.inversion, cab.modulation, cab.fec_inner, flags);
		}
		else if (!ch.m_frontendParameters->getATSC(atsc))
		{
			hdsatsc::LinieAtsc l;
			l.frequency = atsc.frequency;
			l.inversion = atsc.inversion;
			l.modulation = atsc.modulation;
			l.flags = flags;
			l.system = atsc.system;
			char rand[96];
			hdsatsc::scrieLinieAtsc(rand, sizeof(rand), l);
			fprintf(f, versiune5 ? "a:%s\n" : "\ta %s\n", rand);
		}
		if (!versiune5) fprintf(f, "/\n");
		channels++;
	}
	if (!versiune5) fprintf(f, "end\nservices\n");

	for (std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator i(m_services.begin());
		i != m_services.end(); ++i)
	{
		const eServiceReferenceDVB &s = i->first;
		fprintf(f, versiune5 ? "s:%04x:%08x:%04x:%04x:%d:%d:0," : "%04x:%08x:%04x:%04x:%d:%d\n",
				s.getServiceID().get(), s.getDVBNamespace().get(),
				s.getTransportStreamID().get(),s.getOriginalNetworkID().get(),
				s.getServiceType(),
				0);

		/* one row per name: CR/LF from the SDT would shift every following row (AS1028) */
		fprintf(f, versiune5 ? "\"%s\"," : "%s\n", hdslistetext::faraRanduri(i->second->m_service_name).c_str());

		fprintf(f, "p:%s", hdslistetext::faraRanduri(i->second->m_provider_name).c_str());

		// write cached pids
		for (int x=0; x < eDVBService::cacheMax; ++x)
		{
			int entry = i->second->getCacheEntry((eDVBService::cacheID)x);
			if (entry != -1)
				fprintf(f, ",c:%02d%04x", x, entry);
		}

		// write cached as pids
		for (CAID_LIST::const_iterator ca(i->second->m_ca.begin());
			ca != i->second->m_ca.end(); ++ca)
			fprintf(f, ",C:%04x", *ca);

		if (i->second->m_flags)
			fprintf(f, ",f:%x", i->second->m_flags);

		fprintf(f, "\n");
		services++;
	}
	if (!versiune5) fprintf(f, "end\nHave a lot of bugs!\n");
	eDebug("saved %d channels and %d services!", channels, services);
}

void eDVBDB::saveServicelist()
{
	eEPGCache::updateServiceNames(m_services);
	saveServicelist(eEnv::resolve("${sysconfdir}/enigma2/lamedb").c_str());
}

/* The internet channels of the owner's provider (Components/HdsIptvSurse.py): tens of thousands of channels in hundreds of groups.
   Their files are read when a group is opened, so that reloadBouquets stays fast and the groups nobody opens take no memory. */
static bool isLazyBouquet(const std::string &name)
{
	return name.compare(0, 19, "subbouquet.hdsiptv_") == 0 || name == "userbouquet.hdsiptv.tv";
}

/* The bouquet file of a "#SERVICE ... FROM BOUQUET "file" ORDER BY bouquet" row whose reference has no closing quote: a ':' in
   the name of the file cut the reference there (written so by some extensions), or the quote is not in the row at all. */
static std::string hdsFileWithoutQuote(const char *row)
{
	const char *start = strstr(row, "FROM BOUQUET \"");
	if (!start)
		return "";
	std::string file = start + 14;
	size_t end = file.find('"');
	if (end == std::string::npos)
		end = file.find(" ORDER BY");
	if (end != std::string::npos)
		file.erase(end);
	return file;
}

/* the bouquets being read now, from the first one down to its inner ones */
struct eBouquetReading
{
	static std::set<std::string> &names() { static std::set<std::string> n; return n; }
	std::string m_name;
	bool m_first;
	eBouquetReading(const std::string &name): m_name(name), m_first(names().insert(name).second) { }
	~eBouquetReading() { if (m_first) names().erase(m_name); }
};

void eDVBDB::loadBouquet(const char *path)
{
	std::string bouquet_name = path;
	if (!bouquet_name.length())
	{
		eDebug("Bouquet load failed.. no path given..");
		return;
	}
	size_t pos = bouquet_name.rfind('/');
	if ( pos != std::string::npos )
		bouquet_name.erase(0, pos+1);
	if (bouquet_name.empty())
	{
		eDebug("Bouquet load failed.. no filename given..");
		return;
	}
	eBouquetReading reading(bouquet_name);
	if (!reading.m_first)
	{
		eWarning("[eDVBDB] the bouquet %s contains itself, it is read once", bouquet_name.c_str());
		return;
	}
	eBouquet &bouquet = m_bouquets[bouquet_name];
	bouquet.m_filename = bouquet_name;
	std::list<eServiceReference> &list = bouquet.m_services;
	list.clear();

	std::string p = eEnv::resolve("${sysconfdir}/enigma2/");
	p+=path;
	eDebug("loading bouquet... %s", p.c_str());
	FILE *fp=fopen(p.c_str(), "rt");
	if (!fp)
	{
		eDebug("can't open %s: %m", p.c_str());
		if (!strcmp(path, "bouquets.tv"))
		{
			eDebug("recreate bouquets.tv");
			bouquet.m_bouquet_name="Bouquets (TV)";
			bouquet.flushChanges();
		}
		else if (!strcmp(path, "bouquets.radio"))
		{
			eDebug("recreate bouquets.radio");
			bouquet.m_bouquet_name="Bouquets (Radio)";
			bouquet.flushChanges();
		}
		return;
	}
	int entries=0;
	std::string rand;
	char *line = 0;
	bool read_descr=false;
	eServiceReference *e = NULL;
	while (1)
	{
		if (!(line = hdsCitesteRand(fp, rand)))
			break;
		line[strlen(line)-1]=0;
		if (strlen(line) && line[strlen(line)-1]=='\r')
			line[strlen(line)-1]=0;
		if (!line[0])
			break;
		if (line[0]=='#')
		{
			if (!strncmp(line, "#SERVICE", 8))
			{
				size_t offs = line[8] == ':' ? 10 : 9;
				eServiceReference tmp(offs < strlen(line) ? line + offs : "");
				tmp.name = hdslistetext::textUtf8(tmp.name);
				// any service with a readable reference enters the bouquet, not just DVB ones (type 1): DAB+ stations from
				// satellite are servicemp3 streams (4097), as are many internet streams; skipped here, the "DAB+
				// from satellite" bouquet remained in the list only with markers. References that no one understands
				// (invalid type) remain out.
				if (tmp.type == eServiceReference::idInvalid)
					continue;
				if ( tmp.flags&eServiceReference::canDescent )
				{
					size_t pos = tmp.path.rfind('/');
					std::string path = tmp.path;
					if ( pos != std::string::npos )
						path.erase(0, pos+1);
					if (path.empty())
					{
						eDebug("Bouquet load failed.. no filename given..");
						continue;
					}
					pos = path.find("FROM BOUQUET ");
					if (pos != std::string::npos)
					{
						char endchr = path[pos+13];
						if (endchr != '"')
						{
							eDebug("ignore invalid bouquet '%s' (only \" are allowed)",
								tmp.toString().c_str());
							continue;
						}
						size_t end = path.find(endchr, pos+14);
						if (end != std::string::npos)
							path = path.substr(pos+14, end - (pos+14));
						else
						{
							/* LOT2212B (novaler4kpro, report 795315): the missing quote ended the interface at every
							   start (length_error in std::string), in the safe mode too */
							path = hdsFileWithoutQuote(line);
							eWarning("[eDVBDB] %s: a bouquet without closing quote, read as '%s'",
								bouquet_name.c_str(), path.c_str());
							if (path.empty())
								continue;
							tmp.path = "FROM BOUQUET \"" + path + "\" ORDER BY bouquet";
							tmp.name = "";
						}
					}
					else
					{
						tmp.path = "FROM BOUQUET \"" + path + "\" ORDER BY bouquet";
					}
					if (!isLazyBouquet(path))
						loadBouquet(path.c_str());
				}
				list.push_back(tmp);
				e = &list.back();
				read_descr=true;
				++entries;
			}
			else if (read_descr && !strncmp(line, "#DESCRIPTION", 12))
			{
				size_t offs = line[12] == ':' ? 14 : 13;
				e->name = hdslistetext::textUtf8(offs < strlen(line) ? line + offs : "");
				read_descr=false;
			}
			else if (!strncmp(line, "#NAME ", 6))
				bouquet.m_bouquet_name=hdslistetext::textUtf8(line+6);
			continue;
		}
	}
	fclose(fp);
	eDebug("%d entries in Bouquet %s", entries, bouquet_name.c_str());
}

void eDVBDB::reloadBouquets()
{
	m_bouquets.clear();
	loadBouquet("bouquets.tv");
	loadBouquet("bouquets.radio");
// create default bouquets when missing
	if ( m_bouquets.find("userbouquet.favourites.tv") == m_bouquets.end() )
	{
		eBouquet &b = m_bouquets["userbouquet.favourites.tv"];
		b.m_filename = "userbouquet.favourites.tv";
		b.m_bouquet_name = "Favourites (TV)";
		b.flushChanges();
		eServiceReference ref;
		memset(ref.data, 0, sizeof(ref.data));
		ref.type=1;
		ref.flags=7;
		ref.data[0]=1;
		ref.path="FROM BOUQUET \"userbouquet.favourites.tv\" ORDER BY bouquet";
		eBouquet &parent = m_bouquets["bouquets.tv"];
		parent.m_services.push_back(ref);
		parent.flushChanges();
	}
	if ( m_bouquets.find("userbouquet.favourites.radio") == m_bouquets.end() )
	{
		eBouquet &b = m_bouquets["userbouquet.favourites.radio"];
		b.m_filename = "userbouquet.favourites.radio";
		b.m_bouquet_name = "Favourites (Radio)";
		b.flushChanges();
		eServiceReference ref;
		memset(ref.data, 0, sizeof(ref.data));
		ref.type=1;
		ref.flags=7;
		ref.data[0]=2;
		ref.path="FROM BOUQUET \"userbouquet.favourites.radio\" ORDER BY bouquet";
		eBouquet &parent = m_bouquets["bouquets.radio"];
		parent.m_services.push_back(ref);
		parent.flushChanges();
	}
	renumberBouquet();
}

/* HDSatelit: the bouquet file named by a reference that opens a bouquet ('FROM BOUQUET "name" ...'), or "" */
static std::string hdsBouquetFile(const eServiceReference &ref)
{
	if (!(ref.flags & eServiceReference::canDescent))
		return "";
	size_t pos = ref.path.find("FROM BOUQUET \"");
	if (pos == std::string::npos)
		return "";
	pos += 14;
	size_t end = ref.path.find('"', pos);
	if (end == std::string::npos)
		return "";
	return ref.path.substr(pos, end - pos);
}

// Follow only visible links in the loaded lists. Never open lazy IPTV groups
// or require a lamedb match for an imported satellite service.
PyObject *eDVBDB::hdsSatelitiBuchete()
{
	std::list<std::string> pending = {"bouquets.tv", "bouquets.radio"};
	std::set<std::string> seen;
	std::set<unsigned> positions;
	while (!pending.empty())
	{
		std::string name = pending.front();
		pending.pop_front();
		if (!seen.insert(name).second)
			continue;
		auto bouquet = m_bouquets.find(name);
		if (bouquet == m_bouquets.end())
			continue;
		for (const auto &ref : bouquet->second.m_services)
		{
			if (ref.flags & (eServiceReference::isInvisible | eServiceReference::isMarker))
				continue;
			if (ref.flags & eServiceReference::canDescent)
			{
				std::string child = hdsBouquetFile(ref);
				if (!child.empty())
					pending.push_back(child);
				continue;
			}
			if (ref.type != eServiceReference::idDVB || !ref.path.empty() ||
				(ref.flags & (eServiceReference::isDirectory | eServiceReference::isGroup)))
				continue;
			unsigned pos = ref.getUnsignedData(4) >> 16;
			if (pos && pos < 3600)
				positions.insert(pos);
		}
	}
	PyObject *result = PyTuple_New(positions.size());
	if (!result)
		return nullptr;
	int index = 0;
	for (unsigned pos : positions)
	{
		PyObject *value = PyLong_FromLong(pos);
		if (!value)
		{
			Py_DECREF(result);
			return nullptr;
		}
		PyTuple_SET_ITEM(result, index, value);
		++index;
	}
	return result;
}

/* a channel has a number, folders and markers do not, the numbered markers (Fast Scan) do, as in the channel list */
static bool hdsHasNumber(const eServiceReference &ref)
{
	return !(ref.flags & (eServiceReference::isMarker | eServiceReference::isDirectory)) || (ref.flags & eServiceReference::isNumberedMarker);
}

/* the channels of one bouquet numbered after `count`; the new count */
static int hdsNumberChannels(eBouquet &bouquet, int count)
{
	for (std::list<eServiceReference>::iterator it = bouquet.m_services.begin(); it != bouquet.m_services.end(); ++it)
		it->setChannelNum(hdsHasNumber(*it) ? ++count : 0);
	return count;
}

/* HDSatelit: the channel numbers in the references of the bouquets (getChannelNum), as in OE-Alliance, but counted the
   way our channel list shows them (Screens/ChannelSelection.py getBouquetNumOffset): the channels of the bouquets of
   bouquets.tv one bouquet after the other (1, 2, ...), the same for bouquets.radio; a bouquet inside a bouquet starts
   after all of them (offset = all the channels), the alternatives from 1. A bouquet that is not loaded is not created
   here (find, not []): the internet groups read on demand (isLazyBouquet) get their numbers when they are read. */
void eDVBDB::renumberBouquet()
{
	hdsRenumberPending = false;
	std::set<std::string> numbered;
	static const char *roots[] = { "bouquets.tv", "bouquets.radio" };
	for (int r = 0; r < 2; ++r)
	{
		std::map<std::string, eBouquet>::iterator root = m_bouquets.find(roots[r]);
		if (root == m_bouquets.end())
			continue;
		numbered.insert(roots[r]);
		int count = 0;
		std::list<std::string> nested;
		for (std::list<eServiceReference>::iterator it = root->second.m_services.begin(); it != root->second.m_services.end(); ++it)
		{
			it->setChannelNum(0); /* the bouquets of the root list have no number */
			std::string file = hdsBouquetFile(*it);
			if (file.empty() || numbered.count(file))
				continue;
			std::map<std::string, eBouquet>::iterator b = m_bouquets.find(file);
			if (b == m_bouquets.end())
				continue;
			numbered.insert(file);
			count = hdsNumberChannels(b->second, count);
			for (std::list<eServiceReference>::iterator s = b->second.m_services.begin(); s != b->second.m_services.end(); ++s)
			{
				std::string sub = hdsBouquetFile(*s);
				if (!sub.empty())
					nested.push_back(sub);
			}
		}
		while (!nested.empty())
		{
			std::string file = nested.front();
			nested.pop_front();
			if (numbered.count(file))
				continue;
			std::map<std::string, eBouquet>::iterator b = m_bouquets.find(file);
			if (b == m_bouquets.end())
				continue;
			numbered.insert(file);
			hdsNumberChannels(b->second, file.compare(0, 13, "alternatives.") == 0 ? 0 : count);
			for (std::list<eServiceReference>::iterator s = b->second.m_services.begin(); s != b->second.m_services.end(); ++s)
			{
				std::string sub = hdsBouquetFile(*s);
				if (!sub.empty())
					nested.push_back(sub);
			}
		}
	}
}

/* HDSatelit: the bouquet calls of the plugins (db.h). */
static bool hdsBuchetPlugin(const std::string &f)
{
	return f.find('/') == std::string::npos
		&& (f.compare(0, 12, "userbouquet.") == 0 || f.compare(0, 11, "subbouquet.") == 0)
		&& f.size() > 12;
}

static std::string hdsRadacinaBuchet(const std::string &f)
{
	return f.find(".radio") != std::string::npos ? "bouquets.radio" : "bouquets.tv";
}

static bool hdsTrimiteLaBuchet(const eServiceReference &r, const std::string &f)
{
	return (r.flags & eServiceReference::canDescent) && r.path.find("FROM BOUQUET \"" + f + "\"") != std::string::npos;
}

/* the whole list read before anything changes: false (and nothing changed) when it is not a list of strings */
static bool hdsListaReferinte(ePyObject services, std::list<eServiceReference> &out, const char *metoda)
{
	if (!services || !PyList_Check(services))
	{
		eDebug("[eDVBDB] %s: the services are not a list, nothing changed", metoda);
		return false;
	}
	Py_ssize_t n = PyList_Size(services);
	for (Py_ssize_t i = 0; i < n; ++i)
	{
		ePyObject o = PyList_GET_ITEM(services, i);
		const char *text = PyUnicode_Check(o) ? PyUnicode_AsUTF8(o) : NULL;
		if (!text)
		{
			PyErr_Clear();
			eDebug("[eDVBDB] %s: entry %d is not a string, nothing changed", metoda, (int)i);
			return false;
		}
		eServiceReference ref(text);
		if (ref.type == eServiceReference::idInvalid)
		{
			eDebug("[eDVBDB] %s: '%s' is not a service reference, left out", metoda, text);
			continue;
		}
		out.push_back(ref);
	}
	return true;
}

RESULT eDVBDB::addOrUpdateBouquet(const std::string &name, const std::string &filename, ePyObject services, bool isAddedFirst)
{
	if (!hdsBuchetPlugin(filename))
	{
		eDebug("[eDVBDB] addOrUpdateBouquet: '%s' is not a userbouquet/subbouquet file name, nothing changed", filename.c_str());
		return -1;
	}
	std::list<eServiceReference> refs;
	if (!hdsListaReferinte(services, refs, "addOrUpdateBouquet"))
		return -1;
	eBouquet *b = NULL;
	std::map<std::string, eBouquet>::iterator it = m_bouquets.find(filename);
	if (it != m_bouquets.end())
		b = &it->second;
	else
	{
		if (filename.compare(0, 11, "subbouquet.") != 0)
		{
			std::map<std::string, eBouquet>::iterator rad = m_bouquets.find(hdsRadacinaBuchet(filename));
			if (rad != m_bouquets.end())
			{
				bool are = false;
				for (eBouquet::list::iterator i = rad->second.m_services.begin(); i != rad->second.m_services.end(); ++i)
					if (hdsTrimiteLaBuchet(*i, filename))
						are = true;
				if (!are)
				{
					eServiceReference ref;
					memset(ref.data, 0, sizeof(ref.data));
					ref.type = eServiceReference::idDVB;
					ref.flags = eServiceReference::flagDirectory;
					ref.data[0] = filename.find(".radio") != std::string::npos ? 2 : 1;
					ref.path = "FROM BOUQUET \"" + filename + "\" ORDER BY bouquet";
					if (isAddedFirst)
						rad->second.m_services.push_front(ref);
					else
						rad->second.m_services.push_back(ref);
					rad->second.flushChanges();
				}
			}
			else
				eDebug("[eDVBDB] addOrUpdateBouquet: %s not loaded, '%s' is not added to it", hdsRadacinaBuchet(filename).c_str(), filename.c_str());
		}
		b = &m_bouquets[filename];
		b->m_filename = filename;
		b->m_bouquet_name = name;
	}
	b->m_services.swap(refs);
	return b->flushChanges();
}

RESULT eDVBDB::addOrUpdateBouquet(const std::string &name, ePyObject services, const int type, bool isAddedFirst)
{
	return addOrUpdateBouquet(name, "userbouquet." + name + (type == 2 ? ".radio" : ".tv"), services, isAddedFirst);
}

RESULT eDVBDB::appendServicesToBouquet(const std::string &filename, ePyObject services)
{
	eServiceReference ref;
	ref.path = "FROM BOUQUET \"" + filename + "\" ORDER BY bouquet";
	eBouquet *b = NULL;
	if (getBouquet(ref, b) || !b)
	{
		eDebug("[eDVBDB] appendServicesToBouquet: no bouquet '%s'", filename.c_str());
		return -1;
	}
	std::list<eServiceReference> refs;
	if (!hdsListaReferinte(services, refs, "appendServicesToBouquet"))
		return -1;
	b->m_services.splice(b->m_services.begin(), refs);
	return b->flushChanges();
}

RESULT eDVBDB::removeBouquet(const std::string &filename_regex)
{
	/* POSIX extended expressions (enigma2 is built without C++ exceptions); the plugins pass simple names and patterns */
	regex_t re;
	if (regcomp(&re, filename_regex.c_str(), REG_EXTENDED | REG_NOSUB) != 0)
	{
		eDebug("[eDVBDB] removeBouquet: '%s' is not a regular expression, nothing deleted", filename_regex.c_str());
		return -1;
	}
	std::string dir = eEnv::resolve("${sysconfdir}/enigma2/");
	DIR *d = opendir(dir.c_str());
	if (!d)
	{
		regfree(&re);
		return -1;
	}
	std::vector<std::string> nume;
	struct dirent *e;
	while ((e = readdir(d)) != NULL)
	{
		std::string f = e->d_name;
#ifndef _WIN32
		if (e->d_type != DT_REG && e->d_type != DT_UNKNOWN)
			continue;
#endif
		if (hdsBuchetPlugin(f) && regexec(&re, f.c_str(), 0, NULL, 0) == 0)
			nume.push_back(f);
	}
	closedir(d);
	regfree(&re);
	static const char *radacini[] = { "bouquets.tv", "bouquets.radio" };
	for (std::vector<std::string>::iterator f = nume.begin(); f != nume.end(); ++f)
	{
		for (int r = 0; r < 2; ++r)
		{
			std::map<std::string, eBouquet>::iterator rad = m_bouquets.find(radacini[r]);
			if (rad == m_bouquets.end())
				continue;
			size_t inainte = rad->second.m_services.size();
			for (eBouquet::list::iterator i = rad->second.m_services.begin(); i != rad->second.m_services.end(); )
				if (hdsTrimiteLaBuchet(*i, *f))
					i = rad->second.m_services.erase(i);
				else
					++i;
			if (rad->second.m_services.size() != inainte)
				rad->second.flushChanges();
		}
		m_bouquets.erase(*f);
		if (::unlink((dir + *f).c_str()) < 0)
			eDebug("[eDVBDB] removeBouquet: cannot delete %s: %m", f->c_str());
		else
			eDebug("[eDVBDB] removeBouquet: %s deleted", f->c_str());
	}
	return 0;
}

int eDVBDB::getFlag(const eServiceReference &ref)
{
	if (ref.type != eServiceReference::idDVB)
		return 0;
	std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it = m_services.find((const eServiceReferenceDVB&)ref);
	return it != m_services.end() ? it->second->m_flags : 0;
}

bool eDVBDB::isCrypted(const eServiceReference &ref)
{
	if (ref.type != eServiceReference::idDVB)
		return false;
	std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it = m_services.find((const eServiceReferenceDVB&)ref);
	return it != m_services.end() && ((it->second->m_flags & eDVBService::dxIsScrambledPMT) || !it->second->m_ca.empty());
}

eDVBDB *eDVBDB::instance;

using namespace xmltree;

eDVBDB::eDVBDB()
{
	instance = this;
	reloadServicelist();
}

PyObject *eDVBDB::readSatellites(ePyObject sat_list, ePyObject sat_dict, ePyObject tp_dict)
{
	if (!PyDict_Check(tp_dict)) {
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 2 is not a python dict");
		return NULL;
	}
	else if (!PyDict_Check(sat_dict))
	{
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 1 is not a python dict");
		return NULL;
	}
	else if (!PyList_Check(sat_list))
	{
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 0 is not a python list");
		return NULL;
	}
	/* HDSatelit: /etc/enigma2/satellites.xml first (a list the user put there, as in OE-Alliance), then
	   /etc/tuxbox/satellites.xml; a file is used only when it can be read and is well-formed XML. libxml2 (without
	   recover) reads nothing from a broken or truncated list, which left the receiver without satellites while a good
	   list was next to it. A well-formed list without <sat> is used as it is (an empty list). The same choice as
	   HdsEditorCanaleDate.alege_sateliti() in Python, so the channel editor writes the file read here and the
	   converters show the same positions. */
	static const char *const satellitesFiles[] = { "/etc/enigma2/satellites.xml", "/etc/tuxbox/satellites.xml" };
	XMLTree tree;
	Element *root = NULL;
	for (unsigned int i = 0; i < sizeof(satellitesFiles) / sizeof(satellitesFiles[0]); ++i)
	{
		if (::access(satellitesFiles[i], R_OK) != 0)
		{
			eDebug("[eDVBDB] %s: %s", satellitesFiles[i], errno == ENOENT ? "missing" : "not readable");
			continue;
		}
		tree.setFilename(satellitesFiles[i]);
		if (!tree.read() || !(root = tree.getRoot()))
		{
			root = NULL;
			eDebug("[eDVBDB] %s: broken XML (not well-formed or truncated), trying the next list", satellitesFiles[i]);
			continue;
		}
		eDebug("[eDVBDB] reading %s", satellitesFiles[i]);
		break;
	}
	if (!root)
	{
		eDebug("[eDVBDB] couldn't open a readable, well-formed satellites.xml!!");
		Py_INCREF(Py_False);
		return Py_False;
	}
	int tmp, *dest = NULL,
		modulation, system, freq, sr, pol, fec, inv, pilot, rolloff, tsid, onid,
		is_id, pls_mode, pls_code, t2mi_plp_id, t2mi_pid;
	char *end_ptr;
	const Attribute *at;
	std::string name;
	const ElementList &root_elements = root->getElementList();
	for (ElementConstIterator it(root_elements.begin()); it != root_elements.end(); ++it)
	{
//		eDebug("element: %s", (*it)->name().c_str());
		const Element *el = *it;
		const ElementList &sat_elements = el->getElementList();
		const AttributeList &sat_attributes = el->getAttributeList();
		ePyObject sat_name;
		ePyObject sat_pos;
		ePyObject sat_flags;
		for (AttributeConstIterator it(sat_attributes.begin()); it != sat_attributes.end(); ++it)
		{
//			eDebug("\tattr: %s", at->name().c_str());
			at = *it;
			name = at->name();
			if (name == "name")
				sat_name = PyUnicode_FromString(at->value().c_str());
			else if (name == "flags")
			{
				tmp = strtol(at->value().c_str(), &end_ptr, 10);
				if (!*end_ptr)
					sat_flags = PyLong_FromLong(tmp);
			}
			else if (name == "position")
			{
				tmp = strtol(at->value().c_str(), &end_ptr, 10);
				if (!*end_ptr)
				{
					if (tmp < 0)
						tmp = 3600 + tmp;
					sat_pos = PyLong_FromLong(tmp);
				}
			}
		}
		if (sat_pos && sat_name)
		{
			ePyObject tplist = PyList_New(0);
			ePyObject tuple = PyTuple_New(3);
			if (!sat_flags)
				sat_flags = PyLong_FromLong(0);
			PyTuple_SET_ITEM(tuple, 0, sat_pos);
			PyTuple_SET_ITEM(tuple, 1, sat_name);
			PyTuple_SET_ITEM(tuple, 2, sat_flags);
			PyList_Append(sat_list, tuple);
			Py_DECREF(tuple);
			PyDict_SetItem(sat_dict, sat_pos, sat_name);
			PyDict_SetItem(tp_dict, sat_pos, tplist);
			for (ElementConstIterator it(sat_elements.begin()); it != sat_elements.end(); ++it)
			{
				//eDebug("\telement: %s", (*it)->name().c_str());
				const AttributeList &tp_attributes = (*it)->getAttributeList();
				AttributeConstIterator end = tp_attributes.end();
				modulation = eDVBFrontendParametersSatellite::Modulation_QPSK;
				system = eDVBFrontendParametersSatellite::System_DVB_S;
				freq = 0;
				sr = 0;
				pol = -1;
				fec = eDVBFrontendParametersSatellite::FEC_Auto;
				inv = eDVBFrontendParametersSatellite::Inversion_Unknown;
				pilot = eDVBFrontendParametersSatellite::Pilot_Unknown;
				rolloff = eDVBFrontendParametersSatellite::RollOff_alpha_0_35;
				tsid = -1;
				onid = -1;
				is_id = eDVBFrontendParametersSatellite::No_Stream_Id_Filter;
				pls_mode = eDVBFrontendParametersSatellite::PLS_Gold;
				pls_code = 0;
				t2mi_plp_id = eDVBFrontendParametersSatellite::No_T2MI_PLP_Id;
				t2mi_pid = eDVBFrontendParametersSatellite::T2MI_Default_Pid;

				for (AttributeConstIterator it(tp_attributes.begin()); it != end; ++it)
				{
					at = *it;
					//eDebug("\t\tattr: %s", at->name().c_str());
					name = at->name();
					if (name == "modulation") dest = &modulation;
					else if (name == "system") dest = &system;
					else if (name == "frequency") dest = &freq;
					else if (name == "symbol_rate") dest = &sr;
					else if (name == "polarization") dest = &pol;
					else if (name == "fec_inner") dest = &fec;
					else if (name == "inversion") dest = &inv;
					else if (name == "rolloff") dest = &rolloff;
					else if (name == "pilot") dest = &pilot;
					else if (name == "tsid") dest = &tsid;
					else if (name == "onid") dest = &onid;
					else if (name == "is_id") dest = &is_id;
					else if (name == "pls_mode") dest = &pls_mode;
					else if (name == "pls_code") dest = &pls_code;
					else if (name == "t2mi_plp_id") dest = &t2mi_plp_id;
					else if (name == "t2mi_pid") dest = &t2mi_pid;
					else continue;
					if (dest)
					{
						//eDebug("\t\t\tvalue: %s", at->value().c_str());
						tmp = strtol(at->value().c_str(), &end_ptr, 10);
						if (!*end_ptr)
							*dest = tmp;
					}
				}
				if (freq && sr && pol != -1)
				{
					// indices 0..11 as before; 12 is_id, 13 pls_mode, 14 pls_code, 15 t2mi_plp_id, 16 t2mi_pid
					is_id = hdsms::isiNormalizat(is_id);
					pls_code &= hdsms::PLS_MASCA;
					if (pls_mode < eDVBFrontendParametersSatellite::PLS_Root || pls_mode > eDVBFrontendParametersSatellite::PLS_Combo)
						pls_mode = eDVBFrontendParametersSatellite::PLS_Gold;
					if (t2mi_plp_id < 0 || t2mi_plp_id > 255)
						t2mi_plp_id = eDVBFrontendParametersSatellite::No_T2MI_PLP_Id;
					tuple = PyTuple_New(17);
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(0));
					PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(freq));
					PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(sr));
					PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(pol));
					PyTuple_SET_ITEM(tuple, 4, PyLong_FromLong(fec));
					PyTuple_SET_ITEM(tuple, 5, PyLong_FromLong(system));
					PyTuple_SET_ITEM(tuple, 6, PyLong_FromLong(modulation));
					PyTuple_SET_ITEM(tuple, 7, PyLong_FromLong(inv));
					PyTuple_SET_ITEM(tuple, 8, PyLong_FromLong(rolloff));
					PyTuple_SET_ITEM(tuple, 9, PyLong_FromLong(pilot));
					PyTuple_SET_ITEM(tuple, 10, PyLong_FromLong(tsid));
					PyTuple_SET_ITEM(tuple, 11, PyLong_FromLong(onid));
					PyTuple_SET_ITEM(tuple, 12, PyLong_FromLong(is_id));
					PyTuple_SET_ITEM(tuple, 13, PyLong_FromLong(pls_mode));
					PyTuple_SET_ITEM(tuple, 14, PyLong_FromLong(pls_code));
					PyTuple_SET_ITEM(tuple, 15, PyLong_FromLong(t2mi_plp_id));
					PyTuple_SET_ITEM(tuple, 16, PyLong_FromLong(t2mi_pid));
					PyList_Append(tplist, tuple);
					Py_DECREF(tuple);
				}
			}
			Py_DECREF(tplist);
		}
		else
		{
			if (sat_pos)
				Py_DECREF(sat_pos);
			if (sat_name)
				Py_DECREF(sat_name);
			if (sat_flags)
				Py_DECREF(sat_flags);
		}
	}
	Py_INCREF(Py_True);
	return Py_True;
}

PyObject *eDVBDB::readCables(ePyObject cab_list, ePyObject tp_dict)
{
	if (!PyDict_Check(tp_dict)) {
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 1 is not a python dict");
		return NULL;
	}
	else if (!PyList_Check(cab_list))
	{
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 0 is not a python list");
		return NULL;
	}
	XMLTree tree;
	tree.setFilename("/etc/tuxbox/cables.xml");
	tree.read();
	Element *root = tree.getRoot();
	if (!root)
	{
		eDebug("couldn't open /etc/tuxbox/cables.xml!!");
		Py_INCREF(Py_False);
		return Py_False;
	}
	const Attribute *at;
	int tmp, *dest,
		modulation, fec, freq, sr;
	std::string name;
	char *end_ptr;
	const ElementList &root_elements = root->getElementList();
	for (ElementConstIterator it(root_elements.begin()); it != root_elements.end(); ++it)
	{
//		eDebug("element: %s", el->name().c_str());
		const Element *el = *it;
		const ElementList &cab_elements = el->getElementList();
		const AttributeList &cab_attributes = el->getAttributeList();
		ePyObject cab_name;
		ePyObject cab_flags;
		for (AttributeConstIterator it(cab_attributes.begin()); it != cab_attributes.end(); ++it)
		{
//			eDebug("\tattr: %s", at->name().c_str());
			at = *it;
			name = at->name();
			if (name == "name")
				cab_name = PyUnicode_FromString(at->value().c_str());
			else if (name == "flags")
			{
				tmp = strtol(at->value().c_str(), &end_ptr, 10);
				if (!*end_ptr)
					cab_flags = PyLong_FromLong(tmp);
			}
		}
		if (cab_name)
		{
			ePyObject tplist = PyList_New(0);
			ePyObject tuple = PyTuple_New(2);
			if (!cab_flags)
				cab_flags = PyLong_FromLong(0);
			PyTuple_SET_ITEM(tuple, 0, cab_name);
			PyTuple_SET_ITEM(tuple, 1, cab_flags);
			PyList_Append(cab_list, tuple);
			Py_DECREF(tuple);
			PyDict_SetItem(tp_dict, cab_name, tplist);
			for (ElementConstIterator it(cab_elements.begin()); it != cab_elements.end(); ++it)
			{
//				eDebug("\telement: %s", (*it)->name().c_str());
				const AttributeList &tp_attributes = (*it)->getAttributeList();
				AttributeConstIterator end = tp_attributes.end();
				modulation = eDVBFrontendParametersCable::Modulation_QAM64;
				fec = eDVBFrontendParametersCable::FEC_Auto;
				freq = 0;
				sr = 0;
				for (AttributeConstIterator it(tp_attributes.begin()); it != end; ++it)
				{
//					eDebug("\t\tattr: %s", at->name().c_str());
					at = *it;
					dest = 0;
					name = at->name();
					if (name == "modulation") dest = &modulation;
					else if (name == "frequency") dest = &freq;
					else if (name == "symbol_rate") dest = &sr;
					else if (name == "fec_inner") dest = &fec;
					else continue;
					if (dest)
					{
						tmp = strtol(at->value().c_str(), &end_ptr, 10);
						if (!*end_ptr)
							*dest = tmp;
					}
				}
				if (freq && sr)
				{
					while (freq > 999999)
						freq /= 10;
					tuple = PyTuple_New(5);
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(1));
					PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(freq));
					PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(sr));
					PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(modulation));
					PyTuple_SET_ITEM(tuple, 4, PyLong_FromLong(fec));
					PyList_Append(tplist, tuple);
					Py_DECREF(tuple);
				}
			}
			Py_DECREF(tplist);
		}
		else if (cab_flags)
			Py_DECREF(cab_flags);
	}
	Py_INCREF(Py_True);
	return Py_True;
}

PyObject *eDVBDB::readTerrestrials(ePyObject ter_list, ePyObject tp_dict)
{
	if (!PyDict_Check(tp_dict)) {
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 1 is not a python dict");
		return NULL;
	}
	else if (!PyList_Check(ter_list))
	{
		PyErr_SetString(PyExc_Exception,
			"type error");
			eDebug("arg 0 is not a python list");
		return NULL;
	}
	XMLTree tree;
	tree.setFilename("/etc/tuxbox/terrestrial.xml");
	tree.read();
	Element *root = tree.getRoot();
	if (!root)
	{
		eDebug("couldn't open /etc/tuxbox/terrestrial.xml!!");
		Py_INCREF(Py_False);
		return Py_False;
	}
	const Attribute *at;
	std::string name;
	int tmp, *dest,
		freq, bw, constellation, crh = 5, crl = 5, guard = 4, transm, hierarchy, inv = 2, system = -1, plp_id = -1;
	char *end_ptr;
	const ElementList &root_elements = root->getElementList();
	for (ElementConstIterator it(root_elements.begin()); it != root_elements.end(); ++it)
	{
//		eDebug("element: %s", el->name().c_str());
		const Element *el = *it;
		const ElementList &ter_elements = el->getElementList();
		const AttributeList &ter_attributes = el->getAttributeList();
		ePyObject ter_name;
		ePyObject ter_flags;
		for (AttributeConstIterator it(ter_attributes.begin()); it != ter_attributes.end(); ++it)
		{
//			eDebug("\tattr: %s", at->name().c_str());
			at = *it;
			name = at->name();
			if (name == "name")
				ter_name = PyUnicode_FromString(at->value().c_str());
			else if (name == "flags")
			{
				tmp = strtol(at->value().c_str(), &end_ptr, 10);
				if (!*end_ptr)
					ter_flags = PyLong_FromLong(tmp);
			}
		}
		if (ter_name)
		{
			ePyObject tplist = PyList_New(0);
			ePyObject tuple = PyTuple_New(2);
			if (!ter_flags)
				ter_flags = PyLong_FromLong(0);
			PyTuple_SET_ITEM(tuple, 0, ter_name);
			PyTuple_SET_ITEM(tuple, 1, ter_flags);
			PyList_Append(ter_list, tuple);
			Py_DECREF(tuple);
			PyDict_SetItem(tp_dict, ter_name, tplist);
			for (ElementConstIterator it(ter_elements.begin()); it != ter_elements.end(); ++it)
			{
//				eDebug("\telement: %s", (*it)->name().c_str());
				const AttributeList &tp_attributes = (*it)->getAttributeList();
				AttributeConstIterator end = tp_attributes.end();
				freq = 0;
				bw = eDVBFrontendParametersTerrestrial::Bandwidth_Auto;
				constellation = eDVBFrontendParametersTerrestrial::Modulation_Auto;
				crh = eDVBFrontendParametersTerrestrial::FEC_Auto;
				crl = eDVBFrontendParametersTerrestrial::FEC_Auto;
				guard = eDVBFrontendParametersTerrestrial::GuardInterval_Auto;
				transm = eDVBFrontendParametersTerrestrial::TransmissionMode_Auto;
				hierarchy = eDVBFrontendParametersTerrestrial::Hierarchy_Auto;
				inv = eDVBFrontendParametersTerrestrial::Inversion_Unknown;
				// without the system attribute the system is unknown (-1): whoever scans tries both
				system = -1;
				plp_id = eDVBFrontendParametersTerrestrial::No_PLP_Id;
				for (AttributeConstIterator it(tp_attributes.begin()); it != end; ++it)
				{
//					eDebug("\t\tattr: %s", at->name().c_str());
					at = *it;
					dest = 0;
					name = at->name();
					if (name == "centre_frequency") dest = &freq;
					else if (name == "bandwidth") dest = &bw;
					else if (name == "constellation") dest = &constellation;
					else if (name == "code_rate_hp") dest = &crh;
					else if (name == "code_rate_lp") dest = &crl;
					else if (name == "guard_interval") dest = &guard;
					else if (name == "transmission_mode") dest = &transm;
					else if (name == "hierarchy_information") dest = &hierarchy;
					else if (name == "inversion") dest = &inv;
					else if (name == "system") dest = &system;
					else if (name == "plp_id") dest = &plp_id;
					else continue;
					if (dest)
					{
						tmp = strtol(at->value().c_str(), &end_ptr, 10);
						if (!*end_ptr)
							*dest = tmp;
					}
				}
				if (freq)
				{
					// 6 is written differently from lists (None or 6/7): Auto; 7..9 (8/9, 3/5, 4/5) remain
					crh = hdster::fecValid(crh);
					crl = hdster::fecValid(crl);
					if (system != -1)
						system = hdster::sistemNormalizat(system);
					plp_id = system == -1 ? (int)eDVBFrontendParametersTerrestrial::No_PLP_Id
						: hdster::plpNormalizat(system, plp_id);
					tuple = PyTuple_New(12);
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(2));
					PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong(freq));
					PyTuple_SET_ITEM(tuple, 2, PyLong_FromLong(bw));
					PyTuple_SET_ITEM(tuple, 3, PyLong_FromLong(constellation));
					PyTuple_SET_ITEM(tuple, 4, PyLong_FromLong(crh));
					PyTuple_SET_ITEM(tuple, 5, PyLong_FromLong(crl));
					PyTuple_SET_ITEM(tuple, 6, PyLong_FromLong(guard));
					PyTuple_SET_ITEM(tuple, 7, PyLong_FromLong(transm));
					PyTuple_SET_ITEM(tuple, 8, PyLong_FromLong(hierarchy));
					PyTuple_SET_ITEM(tuple, 9, PyLong_FromLong(inv));
					PyTuple_SET_ITEM(tuple, 10, PyLong_FromLong(system));
					PyTuple_SET_ITEM(tuple, 11, PyLong_FromLong(plp_id));
					PyList_Append(tplist, tuple);
					Py_DECREF(tuple);
				}
			}
			Py_DECREF(tplist);
		}
		else if (ter_flags)
			Py_DECREF(ter_flags);
	}
	Py_INCREF(Py_True);
	return Py_True;
}

eDVBDB::~eDVBDB()
{
	instance=NULL;
}

RESULT eDVBDB::removeService(const eServiceReference &ref)
{
	if (ref.type == eServiceReference::idDVB)
	{
		eServiceReferenceDVB &service = (eServiceReferenceDVB&)ref;
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it(m_services.find(service));
		if (it != m_services.end())
		{
			m_services.erase(it);
			return 0;
		}
	}
	return -1;
}

void eDVBDB::hdsFotografieServicii(std::map<eServiceReferenceDVB, ePtr<eDVBService> > &servicii) const
{
	servicii = m_services;
}

int eDVBDB::hdsMarcheazaLipsuri(const eDVBChannelID &chid, iDVBFrontendParameters *parametri,
	const std::set<int> &prezente, const std::map<eServiceReferenceDVB, ePtr<eDVBService> > &vechiServicii)
{
	eDVBFrontendParametersSatellite sat, vechi;
	std::map<eDVBChannelID, channel>::const_iterator canal = m_channels.find(chid);
	int diferenta = 0;
	if (!parametri || parametri->getDVBS(sat) || sat.orbital_position >= 3600 ||
		(unsigned int)(chid.dvbnamespace.get() >> 16) != (unsigned int)sat.orbital_position ||
		canal == m_channels.end() || !canal->second.m_frontendParameters ||
		canal->second.m_frontendParameters->getDVBS(vechi) || sat.system != vechi.system ||
		sat.t2mi_pid != vechi.t2mi_pid || sat.t2mi_plp_id != vechi.t2mi_plp_id ||
		parametri->calculateDifference(canal->second.m_frontendParameters, diferenta, true) || diferenta >= 4000)
		return 0;
	int schimbate = 0;
	for (std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator s = m_services.begin(); s != m_services.end(); ++s)
	{
		eDVBChannelID id;
		s->first.getChannelID(id);
		if (!(id == chid) || s->first.type != eServiceReference::idDVB || !s->first.path.empty() ||
			(s->first.flags & (eServiceReference::isDirectory | eServiceReference::isMarker | eServiceReference::isGroup)))
			continue;
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::const_iterator original = vechiServicii.find(s->first);
		/* Import or addition after starting the search do not become absent from an older snapshot. */
		if (original == vechiServicii.end() || static_cast<eDVBService*>(original->second) != static_cast<eDVBService*>(s->second)) continue;
		int inainte = s->second->m_flags;
		if (prezente.count(s->first.getServiceID().get()))
			s->second->m_flags &= ~hdsServiciuLipsa;
		else
			s->second->m_flags |= hdsServiciuLipsa;
		if (inainte != s->second->m_flags) ++schimbate;
	}
	return schimbate;
}

// Match satellite removal by channel, including hidden services and non-standard namespaces.
PyObject *eDVBDB::hdsSatelliteServiceCounts() const
{
	std::map<int, int> counts;
	for (const auto &service : m_services)
	{
		eDVBChannelID id;
		service.first.getChannelID(id);
		auto channel = m_channels.find(id);
		if (channel == m_channels.end())
			continue;
		eDVBFrontendParametersSatellite sat;
		if (!channel->second.m_frontendParameters->getDVBS(sat))
			++counts[sat.orbital_position];
	}
	ePyObject result = PyDict_New();
	if (!result)
		return nullptr;
	for (const auto &entry : counts)
	{
		ePyObject key = PyLong_FromLong(entry.first);
		ePyObject value = PyLong_FromLong(entry.second);
		bool failed = !key || !value || PyDict_SetItem(result, key, value) < 0;
		if (key)
			Py_DECREF(key);
		if (value)
			Py_DECREF(value);
		if (failed)
		{
			Py_DECREF(result);
			return nullptr;
		}
	}
	return result;
}

/* Where the services of a search are now, for the bouquet entries of the satellite whose old reference is gone: by
   identity (the same service with another type), then by shown name and kind (TV or radio) when only one has that name. */
struct hdsFoundServices
{
	typedef std::pair<eDVBChannelID, int> identity;
	typedef std::pair<std::string, bool> named;
	std::map<identity, const eServiceReferenceDVB *> m_identities;
	std::map<named, const eServiceReferenceDVB *> m_names;

	static bool isRadio(const eServiceReferenceDVB &ref)
	{
		return ref.getServiceType() == 2 || ref.getServiceType() == 10;
	}
	static identity identityOf(const eServiceReferenceDVB &ref)
	{
		eDVBChannelID chid;
		ref.getChannelID(chid);
		return identity(chid, ref.getServiceID().get());
	}
	static named nameOf(const eServiceReferenceDVB &ref, const std::string &name)
	{
		std::string lower(name);
		for (size_t i = 0; i < lower.size(); ++i)
			if (lower[i] >= 'A' && lower[i] <= 'Z')
				lower[i] += 'a' - 'A';
		return named(lower, isRadio(ref));
	}
	hdsFoundServices(const eDVBDB::hdsServicii &found, unsigned int orbpos)
	{
		for (eDVBDB::hdsServicii::const_iterator f = found.begin(); f != found.end(); ++f)
		{
			if ((unsigned int)f->first.getDVBNamespace().get() >> 16 != orbpos)
				continue;
			m_identities[identityOf(f->first)] = &f->first;
			if (f->second->m_service_name.empty() || hdsvct::numeDinFrecventa(f->second->m_service_name))
				continue;
			std::pair<std::map<named, const eServiceReferenceDVB *>::iterator, bool> n = m_names.insert(
				std::make_pair(nameOf(f->first, f->second->m_service_name), &f->first));
			if (!n.second)
				n.first->second = NULL; /* two services with this name: not known which one */
		}
	}
	const eServiceReferenceDVB *where(const eServiceReferenceDVB &ref, const std::string &name) const
	{
		std::map<identity, const eServiceReferenceDVB *>::const_iterator same = m_identities.find(identityOf(ref));
		if (same != m_identities.end())
			return same->second;
		std::map<named, const eServiceReferenceDVB *>::const_iterator n = m_names.find(nameOf(ref, name));
		return n == m_names.end() ? NULL : n->second;
	}
};

int eDVBDB::hdsCurataCanaleCautate(unsigned int orbpos, bool pastreazaSursele)
{
	const hdsServicii none;
	return hdsCurataCanaleCautate(orbpos, pastreazaSursele, none, none, false, std::map<eDVBChannelID, std::set<int> >());
}

int eDVBDB::hdsCurataCanaleCautate(unsigned int orbpos, bool pastreazaSursele, const hdsServicii &before,
	const hdsServicii &found, bool onlyBefore, const std::map<eDVBChannelID, std::set<int> > &read)
{
	if (orbpos >= 3600)
		return 0;
	/* And services left without a transponder in old databases belong only to the chosen position. */
	for (std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator s = m_services.begin(); !onlyBefore && s != m_services.end();)
	{
		unsigned int ns = s->first.getDVBNamespace().get();
		eDVBChannelID chid;
		s->first.getChannelID(chid);
		if ((ns >> 16) == orbpos && (!pastreazaSursele || !(ns & 0xffff)) && m_channels.find(chid) == m_channels.end())
			m_services.erase(s++);
		else
			++s;
	}
	const hdsFoundServices moved(found, orbpos);
	int scoase = 0;
	for (std::map<std::string, eBouquet>::iterator b = m_bouquets.begin(); b != m_bouquets.end(); ++b)
	{
		bool schimbat = false;
		std::list<eServiceReference> &entries = b->second.m_services;
		for (std::list<eServiceReference>::iterator r = entries.begin(); r != entries.end();)
		{
			if (r->type != eServiceReference::idDVB || !r->path.empty() ||
				(r->flags & (eServiceReference::isDirectory | eServiceReference::isMarker)))
			{
				++r;
				continue;
			}
			const eServiceReferenceDVB &ref = static_cast<const eServiceReferenceDVB &>(*r);
			unsigned int ns = ref.getDVBNamespace().get();
			hdsServicii::const_iterator was = before.find(ref);
			eDVBChannelID chid;
			ref.getChannelID(chid);
			std::map<eDVBChannelID, std::set<int> >::const_iterator answer = read.find(chid);
			if (answer == read.end() || (ns >> 16) != orbpos || (pastreazaSursele && (ns & 0xffff)) || m_services.find(ref) != m_services.end() ||
				(onlyBefore && was == before.end()))
			{
				++r;
				continue;
			}
			/* still on its transponder: only another type of the same service may take the place of the entry, not a name */
			const bool there = answer->second.count(ref.getServiceID().get()) != 0;
			const eServiceReferenceDVB *now = moved.where(ref, there || was == before.end() ? "" : was->second->m_service_name);
			if (there && !now)
			{
				++r;
				continue;
			}
			schimbat = true;
			if (now && std::find(entries.begin(), entries.end(), static_cast<const eServiceReference &>(*now)) == entries.end())
			{
				/* only the service changes; the name the person gave to the entry stays */
				eServiceReference entry(*now);
				entry.name = r->name;
				*r++ = entry;
				continue;
			}
			r = entries.erase(r);
			++scoase;
		}
		if (schimbat)
			b->second.flushChanges();
	}
	if (scoase)
		hdsRenumberPending = true;
	return scoase;
}

RESULT eDVBDB::removeServices(int dvb_namespace, int tsid, int onid, unsigned int orb_pos)
{
	return removeServices(eDVBChannelID(eDVBNamespace(dvb_namespace), eTransportStreamID(tsid), eOriginalNetworkID(onid)), orb_pos);
}

RESULT eDVBDB::removeServices(eDVBChannelID chid, unsigned int orbpos)
{
	RESULT ret=-1;
	const size_t before = m_services.size();
	eDVBNamespace eNs;
	eTransportStreamID eTsid;
	eOriginalNetworkID eOnid;
	std::map<eDVBChannelID, channel>::iterator it(m_channels.begin());
	std::set<eDVBChannelID> removed_chids;
	while (it != m_channels.end())
	{
		const eDVBChannelID &ch = it->first;
		bool remove=true;
		int system;
		it->second.m_frontendParameters->getSystem(system);
		if ( system == iDVBFrontend::feSatellite )
		{
			eDVBFrontendParametersSatellite sat;
			it->second.m_frontendParameters->getDVBS(sat);
			if ((unsigned int)sat.orbital_position != orbpos)
				remove=false;
		}
		if ( remove && chid.dvbnamespace != eNs ) // namespace given?
		{
			if ( system == iDVBFrontend::feCable && chid.dvbnamespace.get() == (int)0xFFFF0000 )
				;
			else if ( system == iDVBFrontend::feTerrestrial && chid.dvbnamespace.get() == (int)0xEEEE0000 )
				;
			// ATSC: only the "all ATSC channels" sign; 0xEEEE0000 / 0xFFFF0000 remain for terrestrial and cable
			else if ( system == iDVBFrontend::feATSC && chid.dvbnamespace.get() == (int)hdsatsc::HDS_ATSC_TOATE )
				;
			else if ( chid.dvbnamespace != ch.dvbnamespace )
				remove=false;
		}
		// without namespace (deleting a satellite) cable, terrestrial and ATSC channels remain
		else if ( system == iDVBFrontend::feCable || system == iDVBFrontend::feTerrestrial || system == iDVBFrontend::feATSC )
			remove=false;
		if ( remove && chid.original_network_id != eOnid && chid.original_network_id != ch.original_network_id )
			remove=false;
		if ( remove && chid.transport_stream_id != eTsid && chid.transport_stream_id != ch.transport_stream_id )
			remove=false;
		if ( remove )
		{
			eDebug("remove %08x %04x %04x",
				ch.dvbnamespace.get(),
				ch.original_network_id.get(),
				ch.transport_stream_id.get());
			removed_chids.insert(it->first);
			m_channels.erase(it++);
		}
		else
			++it;
	}
	if (!removed_chids.empty())
	{
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator service(m_services.begin());
		while(service != m_services.end())
		{
			eDVBChannelID chid;
			service->first.getChannelID(chid);
			std::set<eDVBChannelID>::iterator it(removed_chids.find(chid));
			if (it != removed_chids.end())
				m_services.erase(service++);
			else
				++service;
			ret=0;
		}
	}
	eDebug("[eDVBDB] removeServices orbpos=%u namespace=%08x services=%zu",
		orbpos, (unsigned int)chid.dvbnamespace.get(), before - m_services.size());
	return ret;
}

RESULT eDVBDB::removeServices(iDVBFrontendParameters *feparm)
{
	int ret = -1;
	const size_t before = m_services.size();
	std::set<eDVBChannelID> removed_chids;
	std::map<eDVBChannelID, channel>::iterator it(m_channels.begin());
	while (it != m_channels.end())
	{
		int diff;
		if (!feparm->calculateDifference(&(*it->second.m_frontendParameters), diff, false))
		{
			if (diff < 4000)
			{
				removed_chids.insert(it->first);
				m_channels.erase(it++);
			}
			else
				++it;
		}
		else
			++it;
	}
	if (!removed_chids.empty())
	{
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator service(m_services.begin());
		while(service != m_services.end())
		{
			eDVBChannelID chid;
			service->first.getChannelID(chid);
			std::set<eDVBChannelID>::iterator it(removed_chids.find(chid));
			if (it != removed_chids.end())
				m_services.erase(service++);
			else
				++service;
		}
		ret = 0;
	}
	eDebug("[eDVBDB] removeServices frontend services=%zu", before - m_services.size());
	return ret;
}

RESULT eDVBDB::addFlag(const eServiceReference &ref, unsigned int flagmask)
{
	if (ref.type == eServiceReference::idDVB)
	{
		eServiceReferenceDVB &service = (eServiceReferenceDVB&)ref;
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it(m_services.find(service));
		if (it != m_services.end())
			it->second->m_flags |= flagmask;
		return 0;
	}
	return -1;
}

RESULT eDVBDB::removeFlag(const eServiceReference &ref, unsigned int flagmask)
{
	if (ref.type == eServiceReference::idDVB)
	{
		eServiceReferenceDVB &service = (eServiceReferenceDVB&)ref;
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it(m_services.find(service));
		if (it != m_services.end())
			it->second->m_flags &= ~flagmask;
		return 0;
	}
	return -1;
}

RESULT eDVBDB::removeFlags(unsigned int flagmask, int dvb_namespace, int tsid, int onid, unsigned int orb_pos)
{
	return removeFlags(flagmask, eDVBChannelID(eDVBNamespace(dvb_namespace), eTransportStreamID(tsid), eOriginalNetworkID(onid)), orb_pos);
}

RESULT eDVBDB::removeFlags(unsigned int flagmask, eDVBChannelID chid, unsigned int orbpos)
{
	eDVBNamespace eNs;
	eTransportStreamID eTsid;
	eOriginalNetworkID eOnid;
	std::map<eDVBChannelID, channel>::iterator it(m_channels.begin());
	std::set<eDVBChannelID> removed_chids;
	while (it != m_channels.end())
	{
		const eDVBChannelID &ch = it->first;
		bool remove=true;
		int system;
		it->second.m_frontendParameters->getSystem(system);
		if ( orbpos != 0xFFFFFFFF && system == iDVBFrontend::feSatellite )
		{
			eDVBFrontendParametersSatellite sat;
			it->second.m_frontendParameters->getDVBS(sat);
			if ((unsigned int)sat.orbital_position != orbpos)
				remove=false;
		}
		if ( remove && chid.dvbnamespace != eNs )
		{
			if (system == iDVBFrontend::feCable && chid.dvbnamespace.get() == (int)0xFFFF0000)
				;
			else if (system == iDVBFrontend::feTerrestrial && chid.dvbnamespace.get() == (int)0xEEEE0000)
				;
			else if (system == iDVBFrontend::feATSC && chid.dvbnamespace.get() == (int)hdsatsc::HDS_ATSC_TOATE)
				;
			else if ( chid.dvbnamespace != ch.dvbnamespace )
				remove=false;
		}
		if ( remove && chid.original_network_id != eOnid && chid.original_network_id != ch.original_network_id )
			remove=false;
		if ( remove && chid.transport_stream_id != eTsid && chid.transport_stream_id != ch.transport_stream_id )
			remove=false;
		if ( remove )
			removed_chids.insert(it->first);
		++it;
	}
	if (!removed_chids.empty())
	{
		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator service(m_services.begin());
		while(service != m_services.end())
		{
			eDVBChannelID chid;
			service->first.getChannelID(chid);
			std::set<eDVBChannelID>::iterator it(removed_chids.find(chid));
			if (it != removed_chids.end())
				service->second->m_flags &= ~flagmask;
			++service;
		}
	}
	return 0;
}

RESULT eDVBDB::addChannelToList(const eDVBChannelID &id, iDVBFrontendParameters *feparm)
{
	channel ch;
	std::map<eDVBChannelID, channel>::iterator it = m_channels.find(id);
	ASSERT(feparm);
	ch.m_frontendParameters = feparm;
	if (it != m_channels.end())
		it->second = ch;
	else
		m_channels.insert(std::pair<eDVBChannelID, channel>(id, ch));
	return 0;
}

RESULT eDVBDB::removeChannel(const eDVBChannelID &id)
{
	m_channels.erase(id);
	return 0;
}

RESULT eDVBDB::getChannelFrontendData(const eDVBChannelID &id, ePtr<iDVBFrontendParameters> &parm)
{
	std::map<eDVBChannelID, channel>::iterator i = m_channels.find(id);
	if (i == m_channels.end())
	{
		parm = 0;
		return -ENOENT;
	}
	parm = i->second.m_frontendParameters;
	return 0;
}

RESULT eDVBDB::addService(const eServiceReferenceDVB &serviceref, eDVBService *service)
{
	std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it(m_services.find(serviceref));
	if (it == m_services.end())
		m_services.insert(std::pair<eServiceReferenceDVB, ePtr<eDVBService> >(serviceref, service));
	return 0;
}

RESULT eDVBDB::getService(const eServiceReferenceDVB &reference, ePtr<eDVBService> &service)
{
	std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator i;
	i = m_services.find(reference);
	if (i == m_services.end())
	{
		service = 0;
		return -ENOENT;
	}
	service = i->second;
	return 0;
}

RESULT eDVBDB::flush()
{
	saveServicelist();
	return 0;
}

RESULT eDVBDB::getBouquet(const eServiceReference &ref, eBouquet* &bouquet)
{
	std::string str = ref.path;
	if (str.empty())
	{
		eDebug("getBouquet failed.. no path given!");
		return -1;
	}
	size_t pos = str.find("FROM BOUQUET \"");
	if ( pos != std::string::npos )
	{
		str.erase(0, pos+14);
		pos = str.find('"');
		if ( pos != std::string::npos )
			str.erase(pos);
		else
			str.clear();
	}
	if (str.empty())
	{
		eDebug("getBouquet failed.. couldn't parse bouquet name");
		return -1;
	}
	std::map<std::string, eBouquet>::iterator i =
		m_bouquets.find(str);
	if (i == m_bouquets.end() && isLazyBouquet(str))
	{
		loadBouquet(str.c_str());
		renumberBouquet(); /* the group read now gets its channel numbers */
		i = m_bouquets.find(str);
	}
	if (i == m_bouquets.end())
	{
		bouquet = 0;
		return -ENOENT;
	}
	bouquet = &i->second;
	return 0;
}

RESULT eDVBDB::startQuery(ePtr<iDVBChannelListQuery> &query, eDVBChannelQuery *q, const eServiceReference &source)
{
	if ( source.path.find("FROM") != std::string::npos )
	{
		if ( source.path.find("BOUQUET") != std::string::npos )
		{
			if (isLazyBouquet(q->m_bouquet_name) && m_bouquets.find(q->m_bouquet_name) == m_bouquets.end())
			{
				loadBouquet(q->m_bouquet_name.c_str());
				hdsRenumberPending = true;
			}
			/* a bouquet changed (or was read now) since the numbers were given: given again before it is read */
			if (hdsRenumberPending)
				renumberBouquet();
			query = new eDVBDBBouquetQuery(this, source, q);
		}
		else if ( source.path.find("SATELLITES") != std::string::npos )
			query = new eDVBDBSatellitesQuery(this, source, q);
		else if ( source.path.find("PROVIDERS") != std::string::npos )
			query = new eDVBDBProvidersQuery(this, source, q);
		else
			eFatal("invalid query %s", source.toString().c_str());
	}
	else
		query = new eDVBDBQuery(this, source, q);
	return 0;
}

eServiceReference eDVBDB::searchReference(int tsid, int onid, int sid)
{
	eServiceID Sid(sid);
	eTransportStreamID Tsid(tsid);
	eOriginalNetworkID Onid(onid);
	for (std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator sit(m_services.begin());
		sit != m_services.end(); ++sit)
	{
		if (sit->first.getTransportStreamID() == Tsid &&
			sit->first.getOriginalNetworkID() == Onid &&
			sit->first.getServiceID() == Sid)
			return sit->first;
	}
	return eServiceReference();
}

DEFINE_REF(eDVBDBQueryBase);

eDVBDBQueryBase::eDVBDBQueryBase(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query)
	:m_db(db), m_query(query), m_source(source)
{
}

int eDVBDBQueryBase::compareLessEqual(const eServiceReferenceDVB &a, const eServiceReferenceDVB &b)
{
	ePtr<eDVBService> a_service, b_service;
	int sortmode = m_query ? m_query->m_sort : eDVBChannelQuery::tName;

	if ((sortmode == eDVBChannelQuery::tName) || (sortmode == eDVBChannelQuery::tProvider))
	{
		if (a.name.empty() && m_db->getService(a, a_service))
			return 1;
		if (b.name.empty() && m_db->getService(b, b_service))
			return 1;
	}

	switch (sortmode)
	{
	case eDVBChannelQuery::tName:
		if (a_service)
		{
			if (b_service)
				return a_service->m_service_name_sort < b_service->m_service_name_sort;
			else
			{
				std::string str = b.name;
				makeUpper(str);
				return a_service->m_service_name_sort < str;
			}
		}
		else if (b_service)
		{
			std::string str = a.name;
			makeUpper(str);
			return str < b_service->m_service_name_sort;
		}
		else
		{
			std::string aa = a.name, bb = b.name;
			makeUpper(aa);
			makeUpper(bb);
			return aa < bb;
		}
	case eDVBChannelQuery::tProvider:
		return a_service->m_provider_name < b_service->m_provider_name;
	case eDVBChannelQuery::tType:
		return a.getServiceType() < b.getServiceType();
	case eDVBChannelQuery::tBouquet:
		return 0;
	case eDVBChannelQuery::tSatellitePosition:
		return (a.getDVBNamespace().get() >> 16) < (b.getDVBNamespace().get() >> 16);
	default:
		return 1;
	}
	return 0;
}

eDVBDBQuery::eDVBDBQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query)
	:eDVBDBQueryBase(db, source, query)
{
	m_cursor = m_db->m_services.begin();
}

RESULT eDVBDBQuery::getNextResult(eServiceReferenceDVB &ref)
{
	while (m_cursor != m_db->m_services.end())
	{
		ePtr<eDVBService> service = m_cursor->second;
		if (service->isHidden())
			++m_cursor;
		else
		{
			ref = m_cursor->first;

			int res = (!m_query) || service->checkFilter(ref, *m_query);

			++m_cursor;

			if (res)
				return 0;
		}
	}

	ref.type = eServiceReference::idInvalid;

	return 1;
}

eDVBDBBouquetQuery::eDVBDBBouquetQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query)
	:eDVBDBQueryBase(db, source, query),
	m_snapshot(db->m_bouquets[query->m_bouquet_name].m_services), m_cursor(m_snapshot.begin())
{
}

RESULT eDVBDBBouquetQuery::getNextResult(eServiceReferenceDVB &ref)
{
	/* A query may outlive a reload or an edit of its source bouquet. */
	std::list<eServiceReference> &list = m_snapshot;
	while (m_cursor != list.end())
	{
		ref = *((eServiceReferenceDVB*)&(*m_cursor));

		std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it =
			m_db->m_services.find(ref);

		int res = (!m_query) || it == m_db->m_services.end() || !(it->second->isHidden() && it->second->checkFilter(ref, *m_query));

		++m_cursor;

		if (res)
			return 0;
	}

	ref.type = eServiceReference::idInvalid;

	return 1;
}

eDVBDBListQuery::eDVBDBListQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query)
	:eDVBDBQueryBase(db, source, query), m_cursor(m_list.end())
{
}

RESULT eDVBDBListQuery::getNextResult(eServiceReferenceDVB &ref)
{
	if (m_cursor != m_list.end())
	{
		ref = *m_cursor++;
		return 0;
	}
	ref.type = eServiceReference::idInvalid;
	return 1;
}

int eDVBDBListQuery::compareLessEqual(const eServiceReferenceDVB &a, const eServiceReferenceDVB &b)
{
	if ( m_query->m_sort == eDVBChannelQuery::tSatellitePosition )
	{
		int x = (a.getDVBNamespace().get() >> 16);
		int y = (b.getDVBNamespace().get() >> 16);
		if ( x > 1800 )
			x -= 3600;
		if ( y > 1800 )
			y -= 3600;
		return x < y;
	}
	std::string aa = a.name, bb = b.name;
	makeUpper(aa);
	makeUpper(bb);
	return aa < bb;
}

eDVBDBSatellitesQuery::eDVBDBSatellitesQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query)
	:eDVBDBListQuery(db, source, query)
{
	std::set<unsigned int> found;
	for (std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it(m_db->m_services.begin());
		it != m_db->m_services.end(); ++it)
	{
		int res = !it->second->isHidden() && it->second->checkFilter(it->first, *query);
		if (res)
		{
			unsigned int dvbnamespace = it->first.getDVBNamespace().get()&0xFFFF0000;
			if (found.find(dvbnamespace) == found.end())
			{
				found.insert(dvbnamespace);
				eServiceReferenceDVB ref;
				ref.setDVBNamespace(dvbnamespace);
				ref.flags=eServiceReference::flagDirectory;
				char buf[128];
				snprintf(buf, 128, "(satellitePosition == %d) && ", dvbnamespace>>16);

				ref.path=buf+source.path;
				unsigned int pos=ref.path.find("FROM");
				ref.path.erase(pos);
				ref.path+="ORDER BY name";
//				eDebug("ref.path now %s", ref.path.c_str());
				m_list.push_back(ref);

				ref.path=buf+source.path;
				pos=ref.path.find("FROM");
				ref.path.erase(pos+5);
				ref.path+="PROVIDERS ORDER BY name";
//				eDebug("ref.path now %s", ref.path.c_str());
				m_list.push_back(ref);

				snprintf(buf, 128, "(satellitePosition == %d) && (flags == %d) && ", dvbnamespace>>16, eDVBService::dxNewFound);
				ref.path=buf+source.path;
				pos=ref.path.find("FROM");
				ref.path.erase(pos);
				ref.path+="ORDER BY name";
//				eDebug("ref.path now %s", ref.path.c_str());
				m_list.push_back(ref);
			}
		}
	}
	m_cursor=m_list.begin();
}

eDVBDBProvidersQuery::eDVBDBProvidersQuery(eDVBDB *db, const eServiceReference &source, eDVBChannelQuery *query)
	:eDVBDBListQuery(db, source, query)
{
	std::set<std::string> found;
	for (std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator it(m_db->m_services.begin());
		it != m_db->m_services.end(); ++it)
	{
		int res = !it->second->isHidden() && it->second->checkFilter(it->first, *query);
		if (res)
		{
			const char *provider_name = it->second->m_provider_name.length() ?
				it->second->m_provider_name.c_str() :
				"Unknown";
			if (found.find(std::string(provider_name)) == found.end())
			{
				found.insert(std::string(provider_name));
				eServiceReferenceDVB ref;
				char buf[64];
				ref.name=provider_name;
				snprintf(buf, 64, "(provider == \"%s\") && ", provider_name);
				ref.path=buf+source.path;
				unsigned int pos = ref.path.find("FROM");
				ref.flags=eServiceReference::flagDirectory;
				ref.path.erase(pos);
				ref.path+="ORDER BY name";
//				eDebug("ref.path now %s", ref.path.c_str());
				m_list.push_back(ref);
			}
		}
	}
	m_cursor=m_list.begin();
}

/* (<name|provider|type|bouquet|satpos|chid> <==|...> <"string"|int>)[||,&& (..)] */

static int decodeType(const std::string &type)
{
	if (type == "name")
		return eDVBChannelQuery::tName;
	else if (type == "provider")
		return eDVBChannelQuery::tProvider;
	else if (type == "type")
		return eDVBChannelQuery::tType;
	else if (type == "bouquet")
		return eDVBChannelQuery::tBouquet;
	else if (type == "satellitePosition")
		return eDVBChannelQuery::tSatellitePosition;
	else if (type == "channelID")
		return eDVBChannelQuery::tChannelID;
	else if (type == "flags")
		return eDVBChannelQuery::tFlags;
	else
		return -1;
}

	/* never, NEVER write a parser in C++! */
RESULT parseExpression(ePtr<eDVBChannelQuery> &res, std::list<std::string>::const_iterator begin, std::list<std::string>::const_iterator end)
{
	std::list<std::string>::const_iterator end_of_exp;

	if (begin == end)
		return 0;

	if (*begin == "(")
	{
		end_of_exp = begin;
		while (end_of_exp != end)
			if (*end_of_exp == ")")
				break;
			else
				++end_of_exp;

		if (end_of_exp == end)
		{
			eDebug("expression parse: end of expression while searching for closing brace");
			return -1;
		}

		++begin;
		// begin..end_of_exp
		int r = parseExpression(res, begin, end_of_exp);
		if (r)
			return r;
		++end_of_exp;

			/* we had only one sub expression */
		if (end_of_exp == end)
		{
//			eDebug("only one sub expression");
			return 0;
		}

			/* otherwise we have an operator here.. */

		ePtr<eDVBChannelQuery> r2 = res;
		res = new eDVBChannelQuery();
		res->m_sort = 0;
		res->m_p1 = r2;
		res->m_inverse = 0;
		r2 = 0;

		if (*end_of_exp == "||")
			res->m_type = eDVBChannelQuery::tOR;
		else if (*end_of_exp == "&&")
			res->m_type = eDVBChannelQuery::tAND;
		else
		{
			eDebug("found operator %s, but only && and || are allowed!", end_of_exp->c_str());
			res = 0;
			return 1;
		}

		++end_of_exp;

		return parseExpression(res->m_p2, end_of_exp, end);
	}

	// "begin" <op> "end"
	std::string type, op, val;

	res = new eDVBChannelQuery();
	res->m_sort = 0;

	int cnt = 0;
	while (begin != end)
	{
		switch (cnt)
		{
		case 0:
			type = *begin;
			break;
		case 1:
			op = *begin;
			break;
		case 2:
			val = *begin;
			break;
		case 3:
			eDebug("malformed query: got '%s', but expected only <type> <op> <val>", begin->c_str());
			return 1;
		}
		++begin;
		++cnt;
	}

	if (cnt != 3)
	{
		eDebug("malformed query: missing stuff");
		res = 0;
		return 1;
	}

	res->m_type = decodeType(type);

	if (res->m_type == -1)
	{
		eDebug("malformed query: invalid type %s", type.c_str());
		res = 0;
		return 1;
	}

	if (op == "==")
		res->m_inverse = 0;
	else if (op == "!=")
		res->m_inverse = 1;
	else
	{
		eDebug("invalid operator %s", op.c_str());
		res = 0;
		return 1;
	}

	res->m_string = val;

	if (res->m_type == eDVBChannelQuery::tChannelID)
	{
		int ns, tsid, onid;
		if (sscanf(val.c_str(), "%08x%04x%04x", &ns, &tsid, &onid) == 3)
			res->m_channelid = eDVBChannelID(eDVBNamespace(ns), eTransportStreamID(tsid), eOriginalNetworkID(onid));
		else
			eDebug("couldn't parse channelid !! format should be hex NNNNNNNNTTTTOOOO (namespace, tsid, onid)");
	}
	else
		res->m_int = atoi(val.c_str());

	return 0;
}

RESULT eDVBChannelQuery::compile(ePtr<eDVBChannelQuery> &res, std::string query)
{
	std::list<std::string> tokens;

	std::string current_token;
	std::string bouquet_name;

//	eDebug("splitting %s....", query.c_str());
	unsigned int i = 0;
	const char *splitchars="()";
	int quotemode = 0, lastsplit = 0, lastalnum = 0;
	while (i <= query.size())
	{
		int c = (i < query.size()) ? query[i] : ' ';
		++i;

		int issplit = !!strchr(splitchars, c);
		int isaln = isalnum(c);
		int iswhite = c == ' ';
		int isquot = c == '\"';

		if (quotemode)
		{
			iswhite = issplit = 0;
			isaln = lastalnum;
		}

		if (issplit || iswhite || isquot || lastsplit || (lastalnum != isaln))
		{
			if (current_token.size())
				tokens.push_back(current_token);
			current_token.clear();
		}

		if (!(iswhite || isquot))
			current_token += c;

		if (isquot)
			quotemode = !quotemode;
		lastsplit = issplit;
		lastalnum = isaln;
	}

//	for (std::list<std::string>::const_iterator a(tokens.begin()); a != tokens.end(); ++a)
//	{
//		printf("%s\n", a->c_str());
//	}

	int sort = eDVBChannelQuery::tName;
		/* check for "ORDER BY ..." */

	std::list<std::string>::iterator it = tokens.begin();
	while (it != tokens.end())
	{
		if (*it == "ORDER")
		{
			tokens.erase(it++);
			if (it != tokens.end() && *it == "BY")
			{
				tokens.erase(it++);
				sort = decodeType(*it);
				tokens.erase(it++);
			} else
				sort = -1;
		}
		else if (*it == "FROM")
		{
			tokens.erase(it++);
			if (it != tokens.end() && *it == "BOUQUET")
			{
				tokens.erase(it++);
				bouquet_name = *it;
				tokens.erase(it++);
			}
			else if (it != tokens.end() && *it == "SATELLITES")
				tokens.erase(it++);
			else if (it != tokens.end() && *it == "PROVIDERS")
				tokens.erase(it++);
			else
			{
				eDebug("FROM unknown %s", (*it).c_str());
				tokens.erase(it++);
			}
		}
		else
			++it;
	}

	if (sort == -1)
	{
		eWarning("ORDER BY .. string invalid.");
		res = 0;
		return -1;
	}

//	eDebug("sort by %d", sort);

		/* now we recursivly parse that. */
	int r = parseExpression(res, tokens.begin(), tokens.end());

		/* we have an empty (but valid!) expression */
	if (!r && !res)
	{
		res = new eDVBChannelQuery();
		res->m_inverse = 0;
		res->m_type = eDVBChannelQuery::tAny;
	}

	if (res)
	{
		res->m_sort = sort;
		res->m_bouquet_name = bouquet_name;
	}

//	eDebug("return: %d", r);
	return r;
}

DEFINE_REF(eDVBChannelQuery);
