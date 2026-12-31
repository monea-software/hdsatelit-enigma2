/* Copyright (C) 2026 moneasoftware.com and hdsatelit.com
 * SPDX-License-Identifier: MPL-2.0
 *
 * ZTT2112A: stands in for nonfree/controller/EmbeddedNetworkController.hpp. The sources of the network agent include that header
 * even when the controller is not built, and it has a commercial license, so the recipe removes the whole nonfree/ folder and puts
 * these empty types in its place: the agent only keeps null pointers to them, and its settings reader fills RedisConfig when a
 * "redis" section is written in local.conf, which only a controller has.
 */
#ifndef HDS_FARA_CONTROLER_HPP
#define HDS_FARA_CONTROLER_HPP

#include <list>
#include <map>
#include <set>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace ZeroTier {
struct RedisConfig {
	std::string hostname;
	int port = 0;
	std::string password;
	bool clusterMode = false;
};
class EmbeddedNetworkController {
  public:
	virtual ~EmbeddedNetworkController() {}
};
}

#endif
