# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Name requested by the plugin, only when the external client is not already installed."""
import importlib.util
import sys


class _ClientLipsa:
	@staticmethod
	def find_spec(fullname, path=None, target=None):
		if fullname == "transmission_rpc":
			return importlib.util.spec_from_loader(fullname, _ClientLipsa())
		return None

	@staticmethod
	def create_module(spec):
		return None

	@staticmethod
	def exec_module(module):
		from Components import HdsTransmission as client
		for name in client.__all__:
			setattr(module, name, getattr(client, name))
		module.__all__ = client.__all__
		module.__file__ = client.__file__
		module.__doc__ = client.__doc__


def instaleaza():
	if not any(isinstance(finder, _ClientLipsa) for finder in sys.meta_path):
		sys.meta_path.append(_ClientLipsa())
