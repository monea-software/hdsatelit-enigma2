/* Din sursele GPL enigma2 (OE-Alliance), commitul 29d951a6ec2e019680741efdad5ca7e7902b20e4, lib/dvb_ci/dvbci_operatorprofile.cpp;
   licenta GPLv2 a enigma2. Modificat de moneasoftware.com si hdsatelit.com, 2026: numai legarea de slotul si
   jurnalul nostru (dvbci_hds_compat.h). */
#include <lib/dvb_ci/dvbci_hds_compat.h>
/* DVB CI Operator Profile Manager */

#include <lib/base/eerror.h>
#include <lib/dvb_ci/dvbci_operatorprofile.h>

eDVBCIOperatorProfileSession::eDVBCIOperatorProfileSession(): m_privateListSelected(false)
{
}

int eDVBCIOperatorProfileSession::receivedAPDU(const unsigned char *tag,const void *data, int len)
{
	eTraceNoNewLine("[CI%d OP] SESSION(%d)/OPERATOR %02x %02x %02x: ", slot->getSlotID(), session_nb, tag[0],tag[1], tag[2]);
	for (int i=0; i<len; i++)
		eTraceNoNewLine("%02x ", ((const unsigned char*)data)[i]);
	eTraceNoNewLine("\n");

	if ((tag[0]==0x9f) && (tag[1]==0x9c))
	{
		switch (tag[2])
		{
		case 0x01:
			eDebug("[CI%d OP] operator_status", slot->getSlotID());
			state=stateStatus;
			/* CI+ 1.3.2, 14.7.4.2: our service lists are private lists,
			   not a logical channel list installed from the CICAM NIT. */
			if (len >= 2 && ((((const unsigned char *)data)[1] >> 6) == 1) && !m_privateListSelected)
			{
				state = stateLeaveProfile;
				return 1;
			}
			break;
		case 0x03:
			eDebug("[CI%d OP] operator_nit", slot->getSlotID());
			break;
		case 0x05:
			eDebug("[CI%d OP] operator_info", slot->getSlotID());
			break;
		case 0x07:
			eDebug("[CI%d OP] operator_search_status", slot->getSlotID());
			break;
		case 0x09:
			eDebug("[CI%d OP] operator_tune", slot->getSlotID());
			break;
		default:
			eWarning("[CI%d OP] unknown APDU tag 9F 9C %02x", slot->getSlotID(), tag[2]);
			break;
		}
	}
	return 0;
}

int eDVBCIOperatorProfileSession::doAction()
{
	switch (state)
	{
	case stateLeaveProfile:
	{
		const unsigned char tag[3] = {0x9f, 0x9c, 0x08};
		sendAPDU(tag);
		slot->operatorProfileExited();
		m_privateListSelected = true;
		state = stateFinal;
		eDebug("[CI%d OP] private service list selected, operator_exit sent", slot->getSlotID());
		return 0;
	}
	case stateStatusRequest:
	{
		const unsigned char tag[3]={0x9F, 0x9C, 0x00};
		sendAPDU(tag);
		state = stateFinal;
		return 0;
	}
	case stateFinal:
	{
		eWarning("[CI%d OP] stateFinal and action should not happen", slot->getSlotID());
		break;
	}
	default:
		break;
	}
	return 0;
}
