/* Copyright (C) 2026 moneasoftware.com si hdsatelit.com. SPDX-License-Identifier: GPL-2.0-only */
#ifndef HDS_OPERATOR_RETRY_H
#define HDS_OPERATOR_RETRY_H

/* O singura reluare fara profil pe durata introducerii modulului. Nu schimba setarile salvate. */
class HdsOperatorRetry
{
	bool info, waiting, retried;
public:
	HdsOperatorRetry(): info(false), waiting(false), retried(false) {}
	void removed() { info = waiting = retried = false; }
	void sessionClosed() { info = waiting = false; }
	void applicationInfo() { info = true; waiting = false; }
	bool exited()
	{
		if (info || retried || waiting) return false;
		waiting = true;
		return true;
	}
	bool expired()
	{
		if (!waiting || info || retried) return false;
		waiting = false;
		retried = true;
		return true;
	}
	bool disabled() const { return retried; }
};
#endif
