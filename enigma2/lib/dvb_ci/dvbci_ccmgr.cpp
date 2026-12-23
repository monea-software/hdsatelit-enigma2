/* Din sursele GPL enigma2 (OE-Alliance), commitul 29d951a6ec2e019680741efdad5ca7e7902b20e4, lib/dvb_ci/dvbci_ccmgr.cpp;
   licenta GPLv2 a enigma2. Modificat de moneasoftware.com si hdsatelit.com, 2026: legarea de slotul si jurnalul nostru
   (dvbci_hds_compat.h); cheia CI+ refuzata de driver: celelalte dispozitive caN potrivite canalului, cel bun pastrat,
   iar cand niciunul nu o primeste, starea 3 si mesajul pe ecran (set_descrambler_key, cheieRefuzata; AX HD51, forumul 479);
   CIP0812A (Zgemma H7, forumul 850): /dev/ciplus_ca0 intai cand exista, PID-urile legate inaintea cheii (ca in neutrino). */
#include <lib/dvb_ci/dvbci_hds_compat.h>
/* DVB CI Content Control Manager */

#include <lib/dvb_ci/dvbci_ccmgr.h>

#include <lib/dvb_ci/dvbci.h>
#include <lib/dvb_ci/aes_xcbc_mac.h>
#include <lib/dvb_ci/descrambler.h>
#include <lib/dvb_ci/dvbci_ccmgr_helper.h>
#include <lib/dvb_ci/dvbci_ui.h>
#include <lib/dvb_ci/hdscica.h>
#include <lib/base/hdsjurnal.h>
#include <errno.h>
#include <string.h>

#include <openssl/aes.h>
#include <openssl/err.h>
#include <openssl/rsa.h>

eDVBCICcSession::eDVBCICcSession(eDVBCISlot *slot, int version) : m_slot(slot), m_akh_index(0),
																  m_root_ca_store(nullptr), m_cust_cert(nullptr), m_device_cert(nullptr),
																  m_ci_cust_cert(nullptr), m_ci_device_cert(nullptr),
																  m_rsa_device_key(nullptr), m_dh(nullptr)
{
	uint8_t buf[32], host_id[8];

	m_slot->setCCManager(this);
	m_descrambler_fd = -1;
	m_current_ca_demux_id = 0;
	m_descrambler_new_key = false;
	memset(m_descrambler_key_iv, 0, sizeof(m_descrambler_key_iv));
	m_descrambler_odd_even = 0;
	m_descrambler_ca = -1;
	m_descrambler_fel = -1;
	m_cheie_primita = false;
	m_oe22 = false;
	m_oe22_index = -1;
	m_oe22_cheie_dupa_pid = false;
	m_cheie_refuzata = false;

	parameter_init(m_slot->getSlotID(), m_dh_p, m_dh_g, m_dh_q, m_s_key, m_key_data, m_iv);

	m_ci_elements.init();

	memset(buf, 0, 1);
	if (!m_ci_elements.set(STATUS_FIELD, buf, 1))
		eWarning("[CI%d RCC] can not set status", m_slot->getSlotID());

	memset(buf, 0, 32);
	buf[31] = 0x01; // URI_PROTOCOL_V1
	if (version >= 2)
		buf[31] |= 0x02; // URI_PROTOCOL_V2
	if (version >= 4)
		buf[31] |= 0x04; // URI_PROTOCOL_V4

	if (!m_ci_elements.set(URI_VERSIONS, buf, 32))
		eWarning("[CI%d RCC] can not set uri_versions", m_slot->getSlotID());

	if (!get_authdata(host_id, m_dhsk, buf, m_slot->getSlotID(), m_akh_index))
	{
		memset(buf, 0, sizeof(buf));
		m_akh_index = 5;
	}

	if (!m_ci_elements.set(AKH, buf, 32))
		eWarning("[CI%d RCC] can not set AKH", m_slot->getSlotID());

	if (!m_ci_elements.set(HOST_ID, host_id, 8))
		eWarning("[CI%d RCC] can not set host_id", m_slot->getSlotID());
}

eDVBCICcSession::~eDVBCICcSession()
{
	/* HD Satelit: numai daca slotul inca il are pe acesta (un manager nou, dupa resetare, ramane legat) */
	if (m_slot->getCCManager() == this)
		m_slot->setCCManager(0);
	/* HD Satelit: dispozitivul se inchide mereu. In OE-Alliance, cu optiunile 1/3, ramanea deschis aici (descriptorul era
	   socotit inchis la sfarsitul programului, desi nu se punea -1); acum removeProgram pune -1 dupa inchidere, deci un
	   descriptor diferit de -1 e chiar deschis si al nostru. Ramas deschis, cel nou nu-l mai putea deschide (AX HD51). */
	descrambler_deinit(m_descrambler_fd);
	m_descrambler_fd = -1;

	if (m_root_ca_store)
		X509_STORE_free(m_root_ca_store);
	if (m_cust_cert)
		X509_free(m_cust_cert);
	if (m_device_cert)
		X509_free(m_device_cert);
	if (m_ci_cust_cert)
		X509_free(m_ci_cust_cert);
	if (m_ci_device_cert)
		X509_free(m_ci_device_cert);
	if (m_rsa_device_key)
		EVP_PKEY_free(m_rsa_device_key);
	if (m_dh)
		EVP_PKEY_free(m_dh);

	m_ci_elements.init();
}

int eDVBCICcSession::receivedAPDU(const unsigned char *tag, const void *data, int len)
{
	eTraceNoNewLineStart("[CI%d CC] SESSION(%d)/CC %02x %02x %02x: ", m_slot->getSlotID(), session_nb, tag[0], tag[1], tag[2]);
	for (int i = 0; i < len; i++)
		eTraceNoNewLine("%02x ", ((const unsigned char *)data)[i]);
	eTraceNoNewLine("\n");

	if ((tag[0] == 0x9f) && (tag[1] == 0x90))
	{
		switch (tag[2])
		{
		case 0x01:
			cc_open_req();
			break;
		case 0x03:
			cc_data_req((const uint8_t *)data, len);
			break;
		case 0x05:
			cc_sync_req((const uint8_t *)data, len);
			break;
		case 0x07:
			cc_sac_data_req((const uint8_t *)data, len);
			break;
		case 0x09:
			cc_sac_sync_req((const uint8_t *)data, len);
			break;
		default:
			eWarning("[CI%d RCC] unknown APDU tag %02x", m_slot->getSlotID(), tag[2]);
			break;
		}
	}

	return 0;
}

int eDVBCICcSession::doAction()
{
	switch (state)
	{
	case stateStarted:
		break;
	default:
		eWarning("[CI%d CC] unknown state", m_slot->getSlotID());
		break;
	}
	return 0;
}

void eDVBCICcSession::send(const unsigned char *tag, const void *data, int len)
{
	sendAPDU(tag, data, len);
}

int eDVBCICcSession::bindProgramPid(int fd, uint16_t pid, bool pe_slot)
{
	const int result = m_oe22 ? descrambler_oe22_set_pid(fd, m_slot, m_oe22_index, 1, pid)
		: descrambler_set_pid(fd, m_slot, 1, pid, pe_slot);
#if HAVE_HISILICON
	// Keep the full PMT for device retries, but never signal audio readiness
	// for a binding rejected by the current driver.
	if (result < 0)
		m_failed_pids.insert(pid);
	else
		m_failed_pids.erase(pid);
#endif
	return result;
}

#if HAVE_HISILICON
bool eDVBCICcSession::hasReadyPid(uint16_t program, uint16_t pid) const
{
	if (m_descrambler_fd < 0 || !m_cheie_primita || m_cheie_refuzata ||
		m_descrambler_new_key || m_oe22_cheie_dupa_pid || m_failed_pids.count(pid))
		return false;
	const auto it = m_programe.find(program);
	if (it != m_programe.end())
		for (auto active : it->second)
			if (active == pid)
				return true;
	return false;
}
#endif

void eDVBCICcSession::addProgram(uint16_t program_number, std::vector<uint16_t> &pids)
{
	// add program means probably decoding on this slot is about to begin. So mark this slot as ready for descramble
	eDVBCI_UI::getInstance()->setDecodingState(m_slot->getSlotID(), 1);
	bool primul = m_programe.empty(); /* HD Satelit: forma OE 2.2, cheia dupa legarea PID-urilor (mai jos) */
	bool refuzata_acum = false;        /* CIP0812A: cascada de refuz o singura data pe ADD PROGRAM */
	// first open ca device and set descrambler key if it's not set yet
	set_descrambler_key();

	eDebugNoNewLineStart("[CI%d CC] SESSION(%d)/ADD PROGRAM %04x: ", m_slot->getSlotID(), session_nb, program_number);
	for (std::vector<uint16_t>::iterator it = pids.begin(); it != pids.end(); ++it)
		eDebugNoNewLine("%02x ", *it);
	eDebugNoNewLine("\n");

	bool pe_slot = m_descrambler_ca >= HDS_CA_NR_SLOT && m_descrambler_fd >= 0;
	int eroare_pid = 0;
	for (auto pid : pids)
	{
		int rc = bindProgramPid(m_descrambler_fd, pid, pe_slot);
		if (pe_slot && rc < 0)
		{
			eroare_pid = rc;
			break;
		}
	}
	m_programe[program_number] = pids;
	/* Pe VU, succesul pe descriptorul CAM inchide caN, dar ii pastreaza numarul. */
	if (eroare_pid || (m_descrambler_fd < 0 && m_descrambler_ca < 0 && m_cheie_primita &&
		m_slot->getCADemuxID() >= 0 && descrambler_slot_exista(m_slot)))
	{
		cheieRefuzata(eroare_pid ? eroare_pid : -ENODEV, "la legarea PID-urilor");
		return;
	}

	/* HD Satelit: forma OE 2.2: cheia amanata de set_descrambler_key pana la legarea PID-urilor programului nou, si cheia
	   data din nou cand programul e primul (la zap removeProgram a dezlegat toate PID-urile, iar pe acelasi demux
	   set_descrambler_key nu trimite nimic; in OE 2.2 cheia sta pe indexul legat, ca la OSCam, scrisa dupa legare) */
	if (m_oe22 && m_cheie_primita && (m_oe22_cheie_dupa_pid || primul))
	{
		m_oe22_cheie_dupa_pid = false;
		m_descrambler_new_key = false;
		int rezultat = descrambler_oe22_set_key(m_descrambler_fd, m_slot, m_oe22_index, m_descrambler_odd_even, m_descrambler_key_iv);
		if (rezultat < 0)
		{
			cheieRefuzata(rezultat);
			refuzata_acum = true;
		}
		else
		{
			if (!pe_slot)
				m_slot->setCaAles(m_descrambler_fel);
			m_slot->setCheieCiplusRefuzata(false);
			m_cheie_refuzata = false;
		}
	}

	/* HD Satelit: cheia a fost refuzata in toate formele inainte sa existe PID-uri (asa vine pe AX HD51: cheia, apoi ADD
	   PROGRAM). CIP0812A: intai aceeasi cheie pe acelasi dispozitiv, acum cu PID-urile legate (ordinea din neutrino:
	   PID-urile, apoi cheia, pe /dev/ciplus_ca0); apoi celelalte dispozitive, fiecare cu PID-urile legate inaintea cheii,
	   si forma OE 2.2 (driverul poate cere PID-urile legate de index inaintea cheii). Abia daca si asa e refuzata: starea 3 */
	char cand[64], nume[16];
	snprintf(cand, sizeof(cand), "la ADD PROGRAM %04x", program_number);
	if (!refuzata_acum && !m_oe22 && m_cheie_primita && m_cheie_refuzata)
	{
		int rezultat = descrambler_set_key(m_descrambler_fd, m_slot, m_descrambler_odd_even, m_descrambler_key_iv);
		if (rezultat == 0)
		{
			hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI%d CI+: cheia primita pe %s %s, dupa legarea PID-urilor; imaginea "
				"de confirmat pe canal", m_slot->getSlotID(), hdsCaNume(m_descrambler_ca, nume, sizeof(nume)), cand);
			m_slot->setCaAles(m_descrambler_fel);
			m_slot->setCheieCiplusRefuzata(false);
			m_cheie_refuzata = false;
		}
		else
			cheieRefuzata(rezultat, cand);
	}
	/* CIP0812A: pe /dev/ciplus_ca0, ca in neutrino (resendKey: intai PID-urile, apoi cheia, la fiecare program), cheia
	   primita deja se scrie din nou dupa legarea PID-urilor programului, si cand driverul o primise fara PID-uri (un
	   driver care o pastreaza numai pe un descifrator cu PID-uri legate; si dupa zap, cand removeProgram le-a dezlegat) */
	else if (!refuzata_acum && !m_oe22 && m_cheie_primita && (m_descrambler_fel == HDS_CA_CIPLUS || pe_slot) && m_descrambler_fd >= 0)
	{
		m_descrambler_new_key = false;
		int rezultat = descrambler_set_key(m_descrambler_fd, m_slot, m_descrambler_odd_even, m_descrambler_key_iv);
		if (rezultat < 0)
			cheieRefuzata(rezultat, cand);
	}
}

/* HD Satelit: PID-urile tuturor programelor legate acum de slot */
void eDVBCICcSession::pidurileProgramelor(std::vector<uint16_t> &piduri)
{
	piduri.clear();
	for (std::map<uint16_t, std::vector<uint16_t> >::iterator p = m_programe.begin(); p != m_programe.end(); ++p)
		piduri.insert(piduri.end(), p->second.begin(), p->second.end());
}

void eDVBCICcSession::removeProgram(uint16_t program_number, std::vector<uint16_t> &pids)
{
	eDebugNoNewLineStart("[CI%d CC] SESSION(%d)/REMOVE PROGRAM %04x: ", m_slot->getSlotID(), session_nb, program_number);
	for (std::vector<uint16_t>::iterator it = pids.begin(); it != pids.end(); ++it)
		eDebugNoNewLine("%02x ", *it);
	eDebugNoNewLine("\n");

	for (std::vector<uint16_t>::iterator it = pids.begin(); it != pids.end(); ++it)
	{
		if (m_oe22)
			descrambler_oe22_set_pid(m_descrambler_fd, m_slot, m_oe22_index, 0, *it);
		else
			descrambler_set_pid(m_descrambler_fd, m_slot, 0, *it);
	}
	m_programe.erase(program_number);
#if HAVE_HISILICON
	if (m_programe.empty())
		m_failed_pids.clear();
#endif

	if (m_slot->getDescramblingOptions() == 1 || m_slot->getDescramblingOptions() == 3)
	{
		descrambler_deinit(m_descrambler_fd);
		/* HD Satelit: descrambler_deinit nu schimba variabila celui care cheama; fara asta urmatorul program ar folosi un
		   descriptor inchis (sau al altcuiva), iar dispozitivul nu s-ar mai deschide */
		m_descrambler_fd = -1;
	}

	// removing program means probably decoding on this slot is ending. So mark this slot as not descrambling
	eDVBCI_UI::getInstance()->setDecodingState(m_slot->getSlotID(), 0);
}

void eDVBCICcSession::cc_open_req()
{
	const uint8_t tag[3] = {0x9f, 0x90, 0x02};
	const uint8_t bitmap = 0x01;
	send(tag, &bitmap, 1);
}

void eDVBCICcSession::cc_data_req(const uint8_t *data, unsigned int len)
{
	uint8_t cc_data_cnf_tag[3] = {0x9f, 0x90, 0x04};
	uint8_t dest[BUFSIZ];
	int dt_nr;
	int id_bitmask;
	int answ_len;
	unsigned int rp = 0;

	if (len < 2)
	{
		eWarning("[CI%d RCC] cc_data_req too short data", m_slot->getSlotID());
		return;
	}

	id_bitmask = data[rp++];

	dt_nr = data[rp++];
	rp += data_get_loop(&data[rp], len - rp, dt_nr);

	if (len < rp + 1)
		return;

	dt_nr = data[rp++];

	unsigned int dest_len = sizeof(dest);
	if (dest_len < 2)
	{
		eWarning("[CI%d RCC] cc_data_req not enough space", m_slot->getSlotID());
		return;
	}

	dest[0] = id_bitmask;
	dest[1] = dt_nr;

	answ_len = data_req_loop(&dest[2], dest_len - 2, &data[rp], len - rp, dt_nr);
	if (answ_len <= 0)
	{
		eWarning("[CI%d RCC] cc_data_req can not get data", m_slot->getSlotID());
		return;
	}

	answ_len += 2;

	send(cc_data_cnf_tag, dest, answ_len);
}

void eDVBCICcSession::cc_sync_req(const uint8_t *data, unsigned int len)
{
	const uint8_t tag[3] = {0x9f, 0x90, 0x06};
	const uint8_t status = 0x00; /* OK */

	send(tag, &status, 1);
}

void eDVBCICcSession::cc_sac_data_req(const uint8_t *data, unsigned int len)
{
	const uint8_t data_cnf_tag[3] = {0x9f, 0x90, 0x08};
	uint8_t dest[BUFSIZ];
	uint8_t tmp[len];
	int id_bitmask, dt_nr;
	unsigned int serial;
	int answ_len;
	int pos = 0;
	unsigned int rp = 0;

	if (len < 10)
		return;

	eTraceNoNewLineStart("[CI%d RCC] cc_sac_data_req: ", m_slot->getSlotID());
	traceHexdump(data, len);

	memcpy(tmp, data, 8);
	sac_crypt(&tmp[8], &data[8], len - 8, AES_DECRYPT);
	data = tmp;

	if (!sac_check_auth(data, len))
	{
		eWarning("[CI%d RCC] cc_sac_data_req check_auth of message failed", m_slot->getSlotID());
		return;
	}

	serial = UINT32(&data[rp], 4);
	eDebug("[CI%d RCC] cc_sac_data_req serial %u\n", m_slot->getSlotID(), serial);

	/* skip serial & header */
	rp += 8;

	id_bitmask = data[rp++];

	/* handle data loop */
	dt_nr = data[rp++];
	rp += data_get_loop(&data[rp], len - rp, dt_nr);

	if (len < rp + 1)
	{
		eWarning("[CI%d RCC] cc_sac_data_req check_auth of message too short", m_slot->getSlotID());
		return;
	}

	dt_nr = data[rp++];

	/* create answer */
	unsigned int dest_len = sizeof(dest);

	if (dest_len < 10)
	{
		eWarning("[CI%d RCC] cc_sac_data_req not enough space", m_slot->getSlotID());
		return;
	}

	pos += BYTE32(&dest[pos], serial);
	pos += BYTE32(&dest[pos], 0x01000000);

	dest[pos++] = id_bitmask;
	dest[pos++] = dt_nr; /* dt_nbr */

	answ_len = data_req_loop(&dest[pos], dest_len - 10, &data[rp], len - rp, dt_nr);
	if (answ_len <= 0)
	{
		eWarning("[CI%d RCC] cc_sac_data_req can not get data", m_slot->getSlotID());
		return;
	}
	pos += answ_len;

	cc_sac_send(data_cnf_tag, dest, pos);
}

void eDVBCICcSession::cc_sac_sync_req(const uint8_t *data, unsigned int len)
{
	const uint8_t sync_cnf_tag[3] = {0x9f, 0x90, 0x10};
	uint8_t dest[64];
	unsigned int serial;
	int pos = 0;

	eTraceNoNewLineStart("[CI%d RCC] cc_sac_sync_req: ", m_slot->getSlotID());
	traceHexdump(data, len);

	serial = UINT32(data, 4);
	eTrace("[CI%d RCC] serial %u\n", m_slot->getSlotID(), serial);

	pos += BYTE32(&dest[pos], serial);
	pos += BYTE32(&dest[pos], 0x01000000);

	/* status OK */
	dest[pos++] = 0;

	set_descrambler_key();

	cc_sac_send(sync_cnf_tag, dest, pos);
}

void eDVBCICcSession::cc_sac_send(const uint8_t *tag, uint8_t *data, unsigned int pos)
{
	if (pos < 8)
	{
		eWarning("[CI%d RCC] cc_sac_send too short data", m_slot->getSlotID());
		return;
	}

	pos += add_padding(&data[pos], pos - 8, 16);
	BYTE16(&data[6], pos - 8); /* len in header */

	pos += sac_gen_auth(&data[pos], data, pos);
	sac_crypt(&data[8], &data[8], pos - 8, AES_ENCRYPT);

	send(tag, data, pos);

	return;
}

int eDVBCICcSession::data_get_loop(const uint8_t *data, unsigned int datalen, unsigned int items)
{
	unsigned int i;
	int dt_id, dt_len;
	unsigned int pos = 0;

	for (i = 0; i < items; i++)
	{
		if (pos + 3 > datalen)
			return 0;

		dt_id = data[pos++];
		dt_len = data[pos++] << 8;
		dt_len |= data[pos++];

		if (pos + dt_len > datalen)
			return 0;

		eTraceNoNewLineStart("[CI%d RCC] set element %d: ", m_slot->getSlotID(), dt_id);
		traceHexdump(&data[pos], dt_len);

		m_ci_elements.set(dt_id, &data[pos], dt_len);

		data_get_handle_new(dt_id);

		pos += dt_len;
	}

	return pos;
}

int eDVBCICcSession::data_req_loop(uint8_t *dest, unsigned int dest_len, const uint8_t *data, unsigned int data_len, unsigned int items)
{
	int dt_id;
	unsigned int i;
	int pos = 0;
	unsigned int len;

	if (items > data_len)
		return -1;

	for (i = 0; i < items; i++)
	{
		dt_id = data[i];
		data_req_handle_new(dt_id); /* check if there is any action needed before we answer */

		len = m_ci_elements.get_buf(nullptr, dt_id);
		if ((len + 3) > dest_len)
		{
			eWarning("[CI%d RCC] req element %d: not enough space", m_slot->getSlotID(), dt_id);
			return -1;
		}

		len = m_ci_elements.get_req(dest, dt_id);
		if (len > 0)
		{
			eTraceNoNewLineStart("[CI%d RCC] req element %d: ", m_slot->getSlotID(), dt_id);
			traceHexdump(&dest[3], len - 3);
		}

		pos += len;
		dest += len;
		dest_len -= len;
	}

	return pos;
}

int eDVBCICcSession::data_get_handle_new(unsigned int id)
{
	switch (id)
	{
	case CICAM_BRAND_CERT:
	case DHPM:
	case CICAM_DEV_CERT:
		//		case CICAM_ID:
	case SIGNATURE_B:
		if (check_ci_certificates())
			break;

		check_dh_challenge();
		break;

	case AUTH_NONCE:
		restart_dh_challenge();
		break;

	case NS_MODULE:
		generate_ns_host();
		generate_key_seed();
		generate_SAK_SEK();
		break;

	case CICAM_ID:
	case KP:
	case KEY_REGISTER:
		check_new_key();
		break;

	case PROGRAM_NUMBER:
	case URI_MESSAGE:
		generate_uri_confirm();
		break;

	default:
		eWarning("[CI%d RCC] unhandled id %u", m_slot->getSlotID(), id);
		break;
	}

	return 0;
}

int eDVBCICcSession::data_req_handle_new(unsigned int id)
{
	switch (id)
	{
	case AKH:
	{
		uint8_t akh[32], host_id[8];

		memset(akh, 0, sizeof(akh));

		if (m_akh_index != 5)
		{
			if (!get_authdata(host_id, m_dhsk, akh, m_slot->getSlotID(), m_akh_index++))
				m_akh_index = 5;

			if (!m_ci_elements.set(AKH, akh, 32))
				eWarning("[CI%d RCC] can not set AKH in elements", m_slot->getSlotID());

			if (!m_ci_elements.set(HOST_ID, host_id, 8))
				eWarning("[CI%d RCC] can not set host_id in elements", m_slot->getSlotID());
		}
		break;
	}
	case CRITICAL_SEC_UPDATE:
	{
		uint8_t csu[1];
		csu[0] = 0x00;
		m_ci_elements.set(CRITICAL_SEC_UPDATE, csu, 1);
		break;
	}
	default:
		break;
	}

	return 0;
}

int eDVBCICcSession::generate_akh()
{
	uint8_t akh[32];
	unsigned int md_len;
	EVP_MD_CTX *mdctx = EVP_MD_CTX_new();

	EVP_DigestInit_ex(mdctx, EVP_sha256(), nullptr);
	EVP_DigestUpdate(mdctx, m_ci_elements.get_ptr(CICAM_ID), m_ci_elements.get_buf(nullptr, CICAM_ID));
	EVP_DigestUpdate(mdctx, m_ci_elements.get_ptr(HOST_ID), m_ci_elements.get_buf(nullptr, HOST_ID));
	EVP_DigestUpdate(mdctx, m_dhsk, 256);
	EVP_DigestFinal_ex(mdctx, akh, &md_len);

	EVP_MD_CTX_free(mdctx);

	m_ci_elements.set(AKH, akh, sizeof(akh));

	return 0;
}

int eDVBCICcSession::compute_dh_key()
{
	BIGNUM *p = nullptr;
	EVP_PKEY_get_bn_param(m_dh, OSSL_PKEY_PARAM_FFC_P, &p);
	int len = BN_num_bytes(p);
	if (len > 256)
	{
		BN_free(p);
		eWarning("[CI%d RCC] too long shared key", m_slot->getSlotID());
		return -1;
	}

	BIGNUM *bn_in = BN_bin2bn(m_ci_elements.get_ptr(DHPM), 256, nullptr);

	/* validate peer public key */
	if (BN_cmp(bn_in, BN_value_one()) <= 0)
		eDebug("[CI%d RCC] too small public key", m_slot->getSlotID());

	BIGNUM *p_minus_1 = BN_dup(p);
	BN_sub_word(p_minus_1, 1);
	if (BN_cmp(bn_in, p_minus_1) >= 0)
		eDebug("[CI%d RCC] too large public key", m_slot->getSlotID());
	BN_free(p_minus_1);

	/* build peer EVP_PKEY with same DH params + peer public key */
	BIGNUM *g = nullptr, *q = nullptr;
	EVP_PKEY_get_bn_param(m_dh, OSSL_PKEY_PARAM_FFC_G, &g);
	EVP_PKEY_get_bn_param(m_dh, OSSL_PKEY_PARAM_FFC_Q, &q);

	OSSL_PARAM_BLD *bld = OSSL_PARAM_BLD_new();
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_FFC_P, p);
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_FFC_G, g);
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_FFC_Q, q);
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_PUB_KEY, bn_in);
	OSSL_PARAM *params = OSSL_PARAM_BLD_to_param(bld);

	EVP_PKEY_CTX *pctx = EVP_PKEY_CTX_new_from_name(nullptr, "DH", nullptr);
	EVP_PKEY_fromdata_init(pctx);
	EVP_PKEY *peer_key = nullptr;
	EVP_PKEY_fromdata(pctx, &peer_key, EVP_PKEY_PUBLIC_KEY, params);
	EVP_PKEY_CTX_free(pctx);
	OSSL_PARAM_free(params);
	OSSL_PARAM_BLD_free(bld);
	BN_free(p);
	BN_free(g);
	BN_free(q);
	BN_free(bn_in);

	/* derive shared secret */
	EVP_PKEY_CTX *dctx = EVP_PKEY_CTX_new_from_pkey(nullptr, m_dh, nullptr);
	EVP_PKEY_derive_init(dctx);
	EVP_PKEY_derive_set_peer(dctx, peer_key);

	size_t secret_len = 256;
	uint8_t secret[256];
	EVP_PKEY_derive(dctx, secret, &secret_len);
	EVP_PKEY_CTX_free(dctx);
	EVP_PKEY_free(peer_key);

	/* pad to 256 bytes */
	int gap = 256 - (int)secret_len;
	memset(m_dhsk, 0, gap);
	memcpy(m_dhsk + gap, secret, secret_len);

	return 0;
}

bool eDVBCICcSession::check_dh_challenge()
{
	if (!m_ci_elements.valid(AUTH_NONCE))
		return false;

	if (!m_ci_elements.valid(CICAM_ID))
		return false;

	if (!m_ci_elements.valid(DHPM))
		return false;

	if (!m_ci_elements.valid(SIGNATURE_B))
		return false;

	compute_dh_key();
	generate_akh();

	m_akh_index = 5;

	eDebug("[CI%d RCC] writing...", m_slot->getSlotID());
	write_authdata(m_slot->getSlotID(), m_ci_elements.get_ptr(HOST_ID), m_dhsk, m_ci_elements.get_ptr(AKH));

	return true;
}

int eDVBCICcSession::generate_dh_key()
{
	uint8_t dhph[256];
	int len;
	unsigned int gap;

	/* build DH parameters */
	BIGNUM *p = BN_bin2bn(m_dh_p, sizeof(m_dh_p), nullptr);
	BIGNUM *g = BN_bin2bn(m_dh_g, sizeof(m_dh_g), nullptr);
	BIGNUM *q = BN_bin2bn(m_dh_q, sizeof(m_dh_q), nullptr);

	OSSL_PARAM_BLD *bld = OSSL_PARAM_BLD_new();
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_FFC_P, p);
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_FFC_G, g);
	OSSL_PARAM_BLD_push_BN(bld, OSSL_PKEY_PARAM_FFC_Q, q);
	OSSL_PARAM *params = OSSL_PARAM_BLD_to_param(bld);
	BN_free(p);
	BN_free(g);
	BN_free(q);

	EVP_PKEY_CTX *pctx = EVP_PKEY_CTX_new_from_name(nullptr, "DH", nullptr);
	EVP_PKEY_fromdata_init(pctx);
	EVP_PKEY *dh_params = nullptr;
	EVP_PKEY_fromdata(pctx, &dh_params, EVP_PKEY_KEY_PARAMETERS, params);
	EVP_PKEY_CTX_free(pctx);
	OSSL_PARAM_free(params);
	OSSL_PARAM_BLD_free(bld);

	/* generate key pair */
	EVP_PKEY_CTX *gctx = EVP_PKEY_CTX_new_from_pkey(nullptr, dh_params, nullptr);
	EVP_PKEY_keygen_init(gctx);
	m_dh = nullptr;
	EVP_PKEY_keygen(gctx, &m_dh);
	EVP_PKEY_CTX_free(gctx);
	EVP_PKEY_free(dh_params);

	/* extract public key */
	BIGNUM *pub_key = nullptr;
	EVP_PKEY_get_bn_param(m_dh, OSSL_PKEY_PARAM_PUB_KEY, &pub_key);
	len = BN_num_bytes(pub_key);
	if (len > 256)
	{
		BN_free(pub_key);
		eWarning("[CI%d RCC] too long public key", m_slot->getSlotID());
		return -1;
	}

	gap = 256 - len;
	memset(dhph, 0, gap);
	BN_bn2bin(pub_key, &dhph[gap]);
	BN_free(pub_key);

	m_ci_elements.set(DHPH, dhph, sizeof(dhph));

	return 0;
}

int eDVBCICcSession::generate_sign_A()
{
	unsigned char dest[302];
	unsigned char sign_A[256];

	if (!m_ci_elements.valid(AUTH_NONCE))
		return -1;

	if (!m_ci_elements.valid(DHPH))
		return -1;

	dest[0x00] = 0x00; /* version */
	dest[0x01] = 0x00;
	dest[0x02] = 0x08; /* len (bits) */
	dest[0x03] = 0x01; /* version data */

	dest[0x04] = 0x01; /* msg_label */
	dest[0x05] = 0x00;
	dest[0x06] = 0x08; /* len (bits) */
	dest[0x07] = 0x02; /* message data */

	dest[0x08] = 0x02; /* auth_nonce */
	dest[0x09] = 0x01;
	dest[0x0a] = 0x00; /* len (bits) */
	memcpy(&dest[0x0b], m_ci_elements.get_ptr(AUTH_NONCE), 32);

	dest[0x2b] = 0x04; /* DHPH */
	dest[0x2c] = 0x08;
	dest[0x2d] = 0x00; /* len (bits) */
	memcpy(&dest[0x2e], m_ci_elements.get_ptr(DHPH), 256);

	m_rsa_device_key = rsa_privatekey_open("/etc/ciplus/device.pem");
	if (!m_rsa_device_key)
	{
		eWarning("[CI%d RCC] can not read private key", m_slot->getSlotID());
		return -1;
	}

	EVP_MD_CTX *mdctx = EVP_MD_CTX_new();
	EVP_PKEY_CTX *pkey_ctx = nullptr;
	EVP_DigestSignInit(mdctx, &pkey_ctx, EVP_sha1(), nullptr, m_rsa_device_key);
	EVP_PKEY_CTX_set_rsa_padding(pkey_ctx, RSA_PKCS1_PSS_PADDING);
	EVP_PKEY_CTX_set_rsa_pss_saltlen(pkey_ctx, 20);
	EVP_DigestSignUpdate(mdctx, dest, 0x12e);
	size_t siglen = sizeof(sign_A);
	EVP_DigestSignFinal(mdctx, sign_A, &siglen);
	EVP_MD_CTX_free(mdctx);

	m_ci_elements.set(SIGNATURE_A, sign_A, sizeof(sign_A));

	return 0;
}

int eDVBCICcSession::restart_dh_challenge()
{
	if (!m_ci_elements.valid(AUTH_NONCE))
		return -1;

	// eDebug("[CI%d RCC] rechecking...", m_slot->getSlotID());

	m_root_ca_store = X509_STORE_new();
	if (!m_root_ca_store)
	{
		eWarning("[CI%d RCC] can not create root_ca", m_slot->getSlotID());
		return -1;
	}

	if (X509_STORE_load_locations(m_root_ca_store, "/etc/ciplus/root.pem", nullptr) != 1)
	{
		eWarning("[CI%d RCC] can not load root_ca", m_slot->getSlotID());
		return -1;
	}

	m_cust_cert = certificate_load_and_check(m_root_ca_store, "/etc/ciplus/customer.pem");
	m_device_cert = certificate_load_and_check(m_root_ca_store, "/etc/ciplus/device.pem");

	if (!m_cust_cert || !m_device_cert)
	{
		eWarning("[CI%d RCC] can not check loader certificates", m_slot->getSlotID());
		return -1;
	}

	if (!ci_element_set_certificate(HOST_BRAND_CERT, m_cust_cert))
		eWarning("[CI%d RCC] can not store brand certificate", m_slot->getSlotID());

	if (!ci_element_set_certificate(HOST_DEV_CERT, m_device_cert))
		eWarning("[CI%d RCC] can not store device certificate", m_slot->getSlotID());

	if (!ci_element_set_hostid_from_certificate(HOST_ID, m_device_cert))
		eWarning("[CI%d RCC] can not store HOST_ID", m_slot->getSlotID());

	m_ci_elements.invalidate(CICAM_ID);
	m_ci_elements.invalidate(DHPM);
	m_ci_elements.invalidate(SIGNATURE_B);
	m_ci_elements.invalidate(AKH);

	generate_dh_key();
	generate_sign_A();

	return 0;
}

int eDVBCICcSession::generate_uri_confirm()
{
	uint8_t uck[32];
	uint8_t uri_confirm[32];
	unsigned int md_len;

	// eDebug("[CI%d RCC] uri_confirm...", m_slot->getSlotID());

	// UCK
	EVP_MD_CTX *mdctx = EVP_MD_CTX_new();
	EVP_DigestInit_ex(mdctx, EVP_sha256(), nullptr);
	EVP_DigestUpdate(mdctx, m_sak, 16);
	EVP_DigestFinal_ex(mdctx, uck, &md_len);

	// uri_confirm
	EVP_DigestInit_ex(mdctx, EVP_sha256(), nullptr);
	EVP_DigestUpdate(mdctx, m_ci_elements.get_ptr(URI_MESSAGE), m_ci_elements.get_buf(nullptr, URI_MESSAGE));
	EVP_DigestUpdate(mdctx, uck, 32);
	EVP_DigestFinal_ex(mdctx, uri_confirm, &md_len);

	EVP_MD_CTX_free(mdctx);

	m_ci_elements.set(URI_CONFIRM, uri_confirm, 32);

	return 0;
}

void eDVBCICcSession::check_new_key()
{
	uint8_t dec[32];
	uint8_t *kp;
	uint8_t slot;
	unsigned int i;
	int outlen;

	if (!m_ci_elements.valid(KP))
		return;

	if (!m_ci_elements.valid(KEY_REGISTER))
		return;

	// eDebug("[CI%d RCC] key checking...", m_slot->getSlotID());

	kp = m_ci_elements.get_ptr(KP);
	m_ci_elements.get_buf(&slot, KEY_REGISTER);

	EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
	EVP_EncryptInit_ex(ctx, EVP_aes_128_ecb(), nullptr, m_s_key, nullptr);
	EVP_CIPHER_CTX_set_padding(ctx, 0);
	for (i = 0; i < 32; i += 16)
		EVP_EncryptUpdate(ctx, &dec[i], &outlen, &kp[i], 16);
	EVP_CIPHER_CTX_free(ctx);

	for (i = 0; i < 32; i++)
		dec[i] ^= kp[i];

	if (slot != 0 && slot != 1)
		slot = 1;

	memcpy(m_descrambler_key_iv, dec, 32);
	m_descrambler_odd_even = slot;
	m_descrambler_new_key = true;
	m_cheie_primita = true;

	eDVBCIInterfaces::getInstance()->revertCIPlusRouting(m_slot->getSlotID());

	m_ci_elements.invalidate(KP);
	m_ci_elements.invalidate(KEY_REGISTER);
}

/* Opens /dev/caX device if it's not open yet.
 * If ca demux has changed close current /dev/caX device and open new ca device.
 * Sets new key or old one if /dev/caX device has changed */
void eDVBCICcSession::set_descrambler_key()
{
	eDebug("[CI%d RCC] set_descrambler_key", m_slot->getSlotID());
	bool set_key = (m_current_ca_demux_id != m_slot->getCADemuxID()) || (m_slot->getTunerNum() > 7) || (m_slot->getTunerNum() == -1);
	/* La schimbarea dispozitivului se reia selectia normala. Forma acceptata pe
	   /dev/ciplusN nu spune nimic despre interfata caN a demuxului urmator. */
	if (m_descrambler_ca >= HDS_CA_NR_SLOT && (m_descrambler_fd < 0 || m_current_ca_demux_id != m_slot->getCADemuxID()))
	{
		m_oe22 = false;
		m_oe22_cheie_dupa_pid = false;
		m_descrambler_ca = -1;
	}

	if (m_descrambler_fd != -1 && m_current_ca_demux_id != m_slot->getCADemuxID())
	{
		descrambler_deinit(m_descrambler_fd);
		m_descrambler_fd = descrambler_init(m_slot, m_slot->getCADemuxID(), &m_descrambler_ca, &m_descrambler_fel);
		m_current_ca_demux_id = m_slot->getCADemuxID();
	}

	if (m_descrambler_fd == -1 && m_slot->getCADemuxID() > -1)
	{
		m_descrambler_fd = descrambler_init(m_slot, m_slot->getCADemuxID(), &m_descrambler_ca, &m_descrambler_fel);
		m_current_ca_demux_id = m_slot->getCADemuxID();
		/* HD Satelit: dispozitivul redeschis (dupa „inchis la sfarsitul programului”) primeste din nou cheia modulului */
		if (m_descrambler_fd != -1 && m_cheie_primita)
			set_key = true;
	}

	if (m_descrambler_fd < 0 && m_slot->getCADemuxID() >= 0 && m_cheie_primita && !m_programe.empty() && descrambler_slot_exista(m_slot))
	{
		cheieRefuzata(-ENODEV);
		return;
	}
	if (m_descrambler_fd != -1 && (set_key || m_descrambler_new_key))
	{
		// Early programs need the device for PID selection, not an empty key.
		if (!m_cheie_primita)
			return;
		/* HD Satelit: in forma OE 2.2 driverul primeste cheia numai pe un index cu PID-uri legate; fara niciun program (cheia
		   vine inaintea PID-urilor programului nou) o da addProgram, dupa legarea lor */
		if (m_oe22 && m_programe.empty())
		{
			m_oe22_cheie_dupa_pid = true;
			return;
		}
		/* Pe nodul nativ al slotului addProgram retrimite mereu cheia dupa PID-uri. */
		if (m_descrambler_ca >= HDS_CA_NR_SLOT && m_programe.empty())
			return;
		eDebug("[CI%d RCC] setting key: new ca device: %d, new key: %d", m_slot->getSlotID(), set_key, m_descrambler_new_key);
		int rezultat = m_oe22 ? descrambler_oe22_set_key(m_descrambler_fd, m_slot, m_oe22_index, m_descrambler_odd_even,
			m_descrambler_key_iv) : descrambler_set_key(m_descrambler_fd, m_slot, m_descrambler_odd_even, m_descrambler_key_iv);
		if (rezultat < 0)
			cheieRefuzata(rezultat);
		else if (m_cheie_primita)
		{
			/* cheia adevarata a modulului a intrat: dispozitivul ramane cel tinut minte */
			if (m_descrambler_ca < HDS_CA_NR_SLOT)
				m_slot->setCaAles(m_descrambler_fel);
			m_slot->setCheieCiplusRefuzata(false);
			m_cheie_refuzata = false;
		}
		if (m_descrambler_new_key)
		{
			m_descrambler_new_key = false;
		}
	}
}

/* HD Satelit: driverul a refuzat cheia CI+ pe dispozitivul deschis. Pe AX HD51 (forumul 479, 13.11.2026) asa se oprea
   imaginea dupa ~2 s pe TivuSat: „set key failed” pe ca0 la fiecare cheie. Cu „Automat”, numai pentru cheia adevarata a
   modulului (nu pentru cea goala de la primul ADD PROGRAM): celelalte dispozitive potrivite canalului (hdsCaCandidati),
   cel care primeste cheia ramane deschis, PID-urile programelor se pun pe el si felul lui se tine minte. Cand niciunul
   nu o primeste: starea CI+ 3 si mesajul de pe ecran (Screens/Ci.py), cu erorile driverului in hds-ci.log. */
void eDVBCICcSession::cheieRefuzata(int eroare, const char *cand)
{
	if (!m_cheie_primita)
		return;
	char incercate[512], nume_vechi[16], nume_nou[16];
	hdsCaNume(m_descrambler_ca, nume_vechi, sizeof(nume_vechi));
	snprintf(incercate, sizeof(incercate), "%s%s%s%s: %s", cand ? cand : "", cand ? ": " : "", nume_vechi,
		m_oe22 ? " OE 2.2" : "", strerror(-eroare));
	/* forma OE 2.2 aleasa mai devreme si refuzata acum (alt dispozitiv, driver reincarcat): de la capat, ca la inceput */
	bool era_oe22 = m_oe22;
	int index_oe22 = m_oe22_index;
	m_oe22 = false;
	int fd = -1, ca = -1, fel = -1;
	/* CIP0812A: cu programe deja legate, pe fiecare dispozitiv nou intai PID-urile, apoi cheia (ca in neutrino) */
	std::vector<uint16_t> piduri;
	pidurileProgramelor(piduri);
	auto elibereaza = [&]() {
		if (m_descrambler_fd < 0)
			return;
		for (uint16_t pid : piduri)
		{
			if (era_oe22)
				descrambler_oe22_set_pid(m_descrambler_fd, m_slot, index_oe22, 0, pid);
			else
				descrambler_set_pid(m_descrambler_fd, m_slot, 0, pid, true);
		}
		descrambler_deinit(m_descrambler_fd);
		m_descrambler_fd = -1;
		m_descrambler_ca = -1;
		m_oe22_cheie_dupa_pid = false;
	};
	/* Nu pastram un slot cu numai o parte din PID-uri dupa un zap refuzat. */
	if (m_descrambler_ca >= HDS_CA_NR_SLOT)
		elibereaza();
	if (descrambler_set_key_alt(m_slot, m_descrambler_ca, m_descrambler_odd_even, m_descrambler_key_iv, &fd, &ca, &fel,
		incercate, sizeof(incercate), &piduri))
	{
		/* PID-urile de pe dispozitivul vechi se dezleaga (in forma lui) inainte sa fie inchis; apoi se leaga din nou pe cel
		   nou, pentru driverele unde ciplus_ca0 si caN impart aceeasi tabela de PID-uri (dezlegarea le-ar fi sters) */
		elibereaza();
		for (std::vector<uint16_t>::iterator it = piduri.begin(); it != piduri.end(); ++it)
			bindProgramPid(fd, *it);
		m_descrambler_fd = fd;
		m_descrambler_ca = ca;
		m_descrambler_fel = fel;
		hdsCaNume(ca, nume_nou, sizeof(nume_nou));
		int optiune = m_slot->getDescramblingOptions();
		if (optiune == HDS_CA_AUTOMAT)
			hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI%d CI+: cheia primita pe %s, ales singur (%s o refuza: %s)%s%s",
				m_slot->getSlotID(), nume_nou, nume_vechi, strerror(-eroare), cand ? ", " : "", cand ? cand : "");
		else
			hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI%d CI+: cheia primita pe %s, ales singur (%s o refuza: %s; "
				"optiunea de decriptare %d aleasa de mana, Automat ar alege direct)", m_slot->getSlotID(), nume_nou, nume_vechi,
				strerror(-eroare), optiune);
		m_slot->setCaAles(fel);
		m_slot->setCheieCiplusRefuzata(false);
		m_cheie_refuzata = false;
		return;
	}
	/* HD Satelit: forma OE-Alliance refuzata pe toate dispozitivele (AX HD51: EINVAL peste tot): forma OE 2.2 */
	if (incearcaOe22(incercate, sizeof(incercate)))
		return;
	/* Eliberam caN inainte de legarea pe slot: pe o tabela comuna de PID-uri
	   dezlegarea ulterioara ar sterge programul tocmai adaugat. */
	int index = -1;
	if (!piduri.empty() && descrambler_slot_exista(m_slot))
	{
		elibereaza();
		fd = descrambler_slot_incearca(m_slot, piduri, m_descrambler_odd_even, m_descrambler_key_iv, index, incercate, sizeof(incercate));
	}
	if (fd >= 0)
	{
		m_descrambler_fd = fd;
		m_descrambler_ca = HDS_CA_NR_SLOT + m_slot->getSlotID();
		m_descrambler_fel = -1;
		m_oe22 = index >= 0;
		m_oe22_index = index;
		m_oe22_cheie_dupa_pid = false;
		m_cheie_refuzata = false;
		m_descrambler_new_key = false;
		m_slot->setCheieCiplusRefuzata(false);
		hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI%d CI+: /dev/ciplus%d %s, %zu PID-uri si cheia primite, imaginea de confirmat pe canal",
			m_slot->getSlotID(), m_slot->getSlotID(), m_oe22 ? "OE 2.2" : "nativ", piduri.size());
		return;
	}
	m_cheie_refuzata = true;
	if (m_programe.empty())
	{
		/* cheia vine inaintea PID-urilor programului (asa pe AX HD51): forma OE 2.2 poate cere PID-urile legate, deci
		   refuzul il spune incercarea de la ADD PROGRAM, nu acum (altfel mesajul ar aparea la fiecare zap, si cand merge) */
		eDebug("[CI%d RCC] cheia refuzata inainte de ADD PROGRAM (%s); din nou dupa legarea PID-urilor", m_slot->getSlotID(),
			incercate);
		return;
	}
	/* abia acum refuzul e sigur (forma de azi pe toate dispozitivele, si cu PID-urile legate, si OE 2.2): starea 3 si mesajul
	   de pe ecran; /dev/ciplus_ca0 se spune separat, ca jurnalul urmator sa arate daca driverul il are */
	char ciplus[160];
	descrambler_ciplus_descriere(ciplus, sizeof(ciplus));
	hdsjurnal::scrief("ci", hdsjurnal::AVERT, "slot", "CI%d CI+: cheia modulului refuzata de driver in toate formele, "
		"si cu PID-urile legate (%s); /dev/ciplus_ca0: %s; optiunile de decriptare: %d", m_slot->getSlotID(), incercate,
		ciplus, m_slot->getDescramblingOptions());
	m_slot->setCheieCiplusRefuzata(true);
}

/* HD Satelit: forma „OE 2.2” a cererilor (descrambler.cpp, descrambler_oe22_incearca) cu PID-urile tuturor programelor;
   dispozitivul care o primeste ramane deschis si toate cererile urmatoare merg in forma asta. Primita nu inseamna inca
   imagine: jurnalul o spune asa. */
bool eDVBCICcSession::incearcaOe22(char *incercate, size_t marime)
{
	std::vector<uint16_t> piduri;
	pidurileProgramelor(piduri);
	int fd = -1, ca = -1, fel = -1, index = -1;
	if (!descrambler_oe22_incearca(m_slot, m_descrambler_fd, m_descrambler_ca, piduri, m_descrambler_odd_even,
		m_descrambler_key_iv, &fd, &ca, &fel, &index, incercate, marime))
		return false;
	if (fd != m_descrambler_fd)
	{
		/* CIP0812A: dispozitivul vechi (de pilda /dev/ciplus_ca0, unde PID-urile sunt legate in forma de azi) ramane curat */
		for (std::vector<uint16_t>::iterator it = piduri.begin(); it != piduri.end(); ++it)
			descrambler_set_pid(m_descrambler_fd, m_slot, 0, *it);
		descrambler_deinit(m_descrambler_fd);
	}
	m_descrambler_fd = fd;
	m_descrambler_ca = ca;
	m_descrambler_fel = fel;
	m_oe22 = true;
	m_oe22_index = index;
#if HAVE_HISILICON
	// The alternate device accepted the complete list before the key.
	m_failed_pids.clear();
#endif
	m_cheie_refuzata = false;
	hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI%d CI+: cheia primita pe ca%d in forma OE 2.2 (index %d, %d PID-uri "
		"legate, AES-128 CBC; forma OE-Alliance refuzata: %s); imaginea de confirmat pe canal", m_slot->getSlotID(), ca, index,
		(int)piduri.size(), incercate);
	m_slot->setCaAles(fel);
	m_slot->setCheieCiplusRefuzata(false);
	return true;
}

void eDVBCICcSession::generate_key_seed()
{
	unsigned int md_len;
	EVP_MD_CTX *mdctx = EVP_MD_CTX_new();

	EVP_DigestInit_ex(mdctx, EVP_sha256(), nullptr);
	EVP_DigestUpdate(mdctx, &m_dhsk[240], 16);
	EVP_DigestUpdate(mdctx, m_ci_elements.get_ptr(AKH), m_ci_elements.get_buf(nullptr, AKH));
	EVP_DigestUpdate(mdctx, m_ci_elements.get_ptr(NS_HOST), m_ci_elements.get_buf(nullptr, NS_HOST));
	EVP_DigestUpdate(mdctx, m_ci_elements.get_ptr(NS_MODULE), m_ci_elements.get_buf(nullptr, NS_MODULE));
	EVP_DigestFinal_ex(mdctx, m_ks_host, &md_len);

	EVP_MD_CTX_free(mdctx);
}

void eDVBCICcSession::generate_ns_host()
{
	uint8_t buf[8];
	get_random(buf, sizeof(buf));
	m_ci_elements.set(NS_HOST, buf, sizeof(buf));
}

int eDVBCICcSession::generate_SAK_SEK()
{
	uint8_t dec[32];
	int i;
	int outlen;

	EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
	EVP_EncryptInit_ex(ctx, EVP_aes_128_ecb(), nullptr, m_key_data, nullptr);
	EVP_CIPHER_CTX_set_padding(ctx, 0);

	for (i = 0; i < 2; i++)
		EVP_EncryptUpdate(ctx, &dec[16 * i], &outlen, &m_ks_host[16 * i], 16);

	EVP_CIPHER_CTX_free(ctx);

	for (i = 0; i < 16; i++)
		m_sek[i] = m_ks_host[i] ^ dec[i];

	for (i = 0; i < 16; i++)
		m_sak[i] = m_ks_host[16 + i] ^ dec[16 + i];

	return 0;
}

bool eDVBCICcSession::sac_check_auth(const uint8_t *data, unsigned int len)
{
	struct aes_xcbc_mac_ctx ctx = {};
	uint8_t calced_signature[16];

	if (len < 16)
	{
		eWarning("[CI%d RCC] signature too short", m_slot->getSlotID());
		return false;
	}

	aes_xcbc_mac_init(&ctx, m_sak);
	aes_xcbc_mac_process(&ctx, (uint8_t *)"\x04", 1); /* header len */
	aes_xcbc_mac_process(&ctx, data, len - 16);
	aes_xcbc_mac_done(&ctx, calced_signature);

	if (memcmp(&data[len - 16], calced_signature, 16))
	{
		eWarning("[CI%d RCC] signature wrong", m_slot->getSlotID());
		return false;
	}

	// eDebug("[CI RCC] auth ok!");

	return true;
}

int eDVBCICcSession::sac_gen_auth(uint8_t *out, uint8_t *in, unsigned int len)
{
	struct aes_xcbc_mac_ctx ctx = {};

	aes_xcbc_mac_init(&ctx, m_sak);
	aes_xcbc_mac_process(&ctx, (uint8_t *)"\x04", 1); /* header len */
	aes_xcbc_mac_process(&ctx, in, len);
	aes_xcbc_mac_done(&ctx, out);

	return 16;
}

int eDVBCICcSession::sac_crypt(uint8_t *dst, const uint8_t *src, unsigned int len, int encrypt)
{
	uint8_t iv[16];
	int outlen;

	memcpy(iv, m_iv, 16);

	EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
	if (encrypt)
		EVP_EncryptInit_ex(ctx, EVP_aes_128_cbc(), nullptr, m_sek, iv);
	else
		EVP_DecryptInit_ex(ctx, EVP_aes_128_cbc(), nullptr, m_sek, iv);
	EVP_CIPHER_CTX_set_padding(ctx, 0);

	if (encrypt)
		EVP_EncryptUpdate(ctx, dst, &outlen, src, len);
	else
		EVP_DecryptUpdate(ctx, dst, &outlen, src, len);

	EVP_CIPHER_CTX_free(ctx);

	return 0;
}

X509 *eDVBCICcSession::import_ci_certificates(unsigned int id)
{
	X509 *cert;

	if (!m_ci_elements.valid(id))
	{
		eWarning("[CI%d RCC] %u not valid", m_slot->getSlotID(), id);
		return nullptr;
	}

	cert = certificate_import_and_check(m_root_ca_store, m_ci_elements.get_ptr(id), m_ci_elements.get_buf(nullptr, id));
	if (!cert)
	{
		eWarning("[CI%d RCC] can not verify certificate %u", m_slot->getSlotID(), id);
		return nullptr;
	}

	return cert;
}

int eDVBCICcSession::check_ci_certificates()
{
	if (!m_ci_elements.valid(CICAM_BRAND_CERT))
		return -1;

	if (!m_ci_elements.valid(CICAM_DEV_CERT))
		return -1;

	if ((m_ci_cust_cert = import_ci_certificates(CICAM_BRAND_CERT)) == nullptr)
	{
		eWarning("[CI%d RCC] can not import CICAM brand certificate", m_slot->getSlotID());
		return -1;
	}

	if ((m_ci_device_cert = import_ci_certificates(CICAM_DEV_CERT)) == nullptr)
	{
		eWarning("[CI%d RCC] can not import CICAM device certificate", m_slot->getSlotID());
		return -1;
	}

	if (!ci_element_set_hostid_from_certificate(CICAM_ID, m_ci_device_cert))
	{
		eWarning("[CI%d RCC] can not store CICAM_ID", m_slot->getSlotID());
		return -1;
	}

	return 0;
}

bool eDVBCICcSession::ci_element_set_certificate(unsigned int id, X509 *cert)
{
	unsigned char *cert_der = nullptr;
	int cert_len;

	cert_len = i2d_X509(cert, &cert_der);
	if (cert_len <= 0)
	{
		eWarning("[CI%d RCC] can not encode certificate", m_slot->getSlotID());
		return false;
	}

	if (!m_ci_elements.set(id, cert_der, cert_len))
	{
		eWarning("[CI%d RCC] can not store certificate id %u", m_slot->getSlotID(), id);
		return false;
	}

	OPENSSL_free(cert_der);

	return true;
}

bool eDVBCICcSession::ci_element_set_hostid_from_certificate(unsigned int id, X509 *cert)
{
	const X509_NAME *subject;
	char hostid[16 + 1];
	uint8_t bin_hostid[8];

	if ((id != 5) && (id != 6))
	{
		eWarning("[CI%d RCC] wrong datatype_id %u for device id", m_slot->getSlotID(), id);
		return false;
	}

	subject = X509_get_subject_name(cert);
	X509_NAME_get_text_by_NID(subject, NID_commonName, hostid, sizeof(hostid));

	if (strlen(hostid) != 16)
	{
		eWarning("[CI%d RCC] bad device id", m_slot->getSlotID());
		return false;
	}

	// eDebug("[CI%d RCC] DEVICE_ID: %s", m_slot->getSlotID(), hostid);

	str2bin(bin_hostid, hostid, 16);

	if (!m_ci_elements.set(id, bin_hostid, sizeof(bin_hostid)))
	{
		eWarning("[CI%d RCC] can not store device id %u", m_slot->getSlotID(), id);
		return false;
	}

	return true;
}
