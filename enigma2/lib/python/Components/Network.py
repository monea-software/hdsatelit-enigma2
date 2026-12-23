# Modified by moneasoftware.com and hdsatelit.com, 2026
from os import path as os_path, listdir
from re import compile as re_compile, search as re_search
from socket import *
import subprocess
from threading import Lock
from io import StringIO
import os
import stat
import tempfile
from enigma import eConsoleAppContainer
from Components.Console import Console
from Components.PluginComponent import plugins
from Components.About import about
from Plugins.Plugin import PluginDescriptor

# HDSatelit: interface names come from /sys/class/net and the kernel allows ; $ ( ) | & ` in them.
# Commands with a name are argument lists (execvp, no shell); names that do not look like an interface are skipped.
IFACE_NAME_RX = re_compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}')

def validIfaceName(iface):
	# fullmatch: with match and $ a name ending in a newline would pass
	return isinstance(iface, str) and IFACE_NAME_RX.fullmatch(iface) is not None

def argv(*args):
	# (program, argv0, arguments...) for Console.ePopen: the program is searched in PATH, no shell
	return (args[0],) + args

def commandKey(cmd):
	# the name Console.ePopen gives a command (its appResults key)
	return cmd if isinstance(cmd, str) else " ".join(cmd)

def ipv6AfterNetwork():
	# HDSatelit: IPv6 off (no /etc/hds-ipv6-pornit) is applied again after ifup, which may start the DHCPv6 client
	# again (Components/HdsIpv6.dupaRetea); with IPv6 on nothing changes
	try:
		from Components import HdsIpv6
		HdsIpv6.dupaRetea()
	except Exception as e:
		print("[Network.py] IPv6 after network start: %s" % e)

def hdsAmanaPazaWifi():
	# HDSatelit: a network action (adapter off/on, connecting to a WiFi network) restarts the countdown of the WiFi
	# watchdog (Components/HdsPazaWifi.py), so it never restarts the chip in the middle of what the user is doing
	try:
		from Components import HdsPazaWifi
		HdsPazaWifi.amana()
	except Exception as e:
		print("[Network.py] WiFi watchdog: %s" % e)

def sysfsUp(iface, sysfs="/sys/class/net"):
	# HDSatelit: IFF_UP from /sys/class/net/<iface>/flags; None when it cannot be read. "ip -o addr" of iproute2 prints
	# only the address lines (no "eth0: <...,UP,...>" line), so without this every adapter looked down: both adapters
	# with the red X in the adapter list, "Use Interface" on No and the "auto" lines dropped at the next save
	try:
		with open("%s/%s/flags" % (sysfs, iface), encoding="utf-8") as f:
			return bool(int(f.read().strip(), 16) & 1)
	except (IOError, OSError, ValueError):
		return None

def sysfsMac(iface, sysfs="/sys/class/net"):
	try:
		with open("%s/%s/address" % (sysfs, iface), encoding="utf-8") as f:
			mac = f.read().strip()
	except (IOError, OSError):
		return None
	return mac if re_search(r'^[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}$', mac) else None

class Network:
	def __init__(self):
		self.ifaces = {}
		self.configuredInterfaces = []
		self.configuredNetworkAdapters = []
		self.NetworkState = 0
		self.DnsState = 0
		self.nameservers = []
		self._hdsDnsLacat = Lock()
		self._hdsDnsGen = 0
		self.ethtool_bin = "ethtool"
		self.container = eConsoleAppContainer()
		self.Console = Console()
		self.LinkConsole = Console()
		self.restartConsole = Console()
		self.deactivateInterfaceConsole = Console()
		self.activateInterfaceConsole = Console()
		self.resetNetworkConsole = Console()
		self.DnsConsole = Console()
		self.PingConsole = Console()
		self.config_ready = None
		self.friendlyNames = {}
		self.lan_interfaces = []
		self.wlan_interfaces = []
		self.remoteRootFS = None
		self.getInterfaces()

	def onRemoteRootFS(self):
		if self.remoteRootFS == None:
			# HDSatelit: without /proc/mounts (/proc unmounted at shutdown, boot from another multiboot) the answer is "no",
			# without stopping the interface (report 858016, Vu+ Uno4K SE 0.7.3: FileNotFoundError here); it retries
			# at the next call, not remembered.
			try:
				with open('/proc/mounts', 'r', encoding="utf-8", errors="surrogateescape") as fp:
					mounts = fp.readlines()
			except OSError as e:
				print("[Network] /proc/mounts necitibil: %s" % e)
				return False
			self.remoteRootFS = False
			for line in mounts:
				parts = line.strip().split()
				if len(parts) > 2 and parts[1] == '/' and parts[2] == 'nfs':
					self.remoteRootFS = True
					break
		return self.remoteRootFS

	def isBlacklisted(self, iface):
		if iface in ('lo', 'wifi0', 'wmaster0'):
			return True
		if not validIfaceName(iface):
			return True
		# Tun/tap includes Ethernet-shaped TAP devices. Bridges and VLANs have neither
		# tun_flags nor a tunnel hardware type; the interface name alone is not evidence.
		base = '/sys/class/net/' + iface
		if os_path.exists(base + '/tun_flags'):
			return True
		try:
			with open(base + '/type', encoding='ascii') as fp:
				return int(fp.read().strip()) in (768, 769, 776, 778, 823, 65534)
		except (OSError, ValueError):
			return False

	def getInterfaces(self, callback = None):
		self.configuredInterfaces = []
		for iface in list(self.ifaces):
			if self.isBlacklisted(iface):
				del self.ifaces[iface]
		for device in self.getInstalledAdapters():
			self.getAddrInet(device, callback)

	# helper function
	def regExpMatch(self, pattern, string):
		if string is None:
			return None
		try:
			return pattern.search(string).group()
		except AttributeError:
			return None

	# helper function to convert ips from a sring to a list of ints
	def convertIP(self, ip):
		return [ int(n) for n in ip.split('.') ]

	def getAddrInet(self, iface, callback):
		if not self.Console:
			self.Console = Console()
		cmd = argv("ip", "-o", "addr", "show", "dev", iface)
		self.Console.ePopen(cmd, self.IPaddrFinished, [iface,callback])

	def IPaddrFinished(self, result, retval, extra_args):
		(iface, callback ) = extra_args
		data = { 'up': False, 'dhcp': False, 'preup' : False, 'predown' : False }
		globalIPpattern = re_compile("scope global")
		ipRegexp = r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}'
		netRegexp = '[0-9]{1,2}'
		macRegexp = r'[0-9a-fA-F]{2}\:[0-9a-fA-F]{2}\:[0-9a-fA-F]{2}\:[0-9a-fA-F]{2}\:[0-9a-fA-F]{2}\:[0-9a-fA-F]{2}'
		ipLinePattern = re_compile('inet ' + ipRegexp + '/')
		ipPattern = re_compile(ipRegexp)
		netmaskLinePattern = re_compile('/' + netRegexp)
		netmaskPattern = re_compile(netRegexp)
		bcastLinePattern = re_compile(' brd ' + ipRegexp)
		upPattern = re_compile('UP')
		macPattern = re_compile(macRegexp)
		macLinePattern = re_compile('link/ether ' + macRegexp)
		
		for line in result.splitlines():
			split = line.strip().split(' ',2)
			if (split[1][:-1] == iface):
				up = self.regExpMatch(upPattern, split[2])
				mac = self.regExpMatch(macPattern, self.regExpMatch(macLinePattern, split[2]))
				if up is not None:
					data['up'] = True
				if mac is not None:
					data['mac'] = mac
			if (split[1] == iface):
				if re_search(globalIPpattern, split[2]):
					ip = self.regExpMatch(ipPattern, self.regExpMatch(ipLinePattern, split[2]))
					netmask = self.calc_netmask(self.regExpMatch(netmaskPattern, self.regExpMatch(netmaskLinePattern, split[2])))
					bcast = self.regExpMatch(ipPattern, self.regExpMatch(bcastLinePattern, split[2]))
					if ip is not None:
						data['ip'] = self.convertIP(ip)
					if netmask is not None:
						data['netmask'] = self.convertIP(netmask)
					if bcast is not None:
						data['bcast'] = self.convertIP(bcast)

		up = sysfsUp(iface)
		if up is not None:
			data['up'] = up
		if 'mac' not in data:
			mac = sysfsMac(iface)
			if mac is not None:
				data['mac'] = mac
		if data['up'] and iface != 'lo' and iface not in self.configuredInterfaces:
			self.configuredInterfaces.append(iface)

		if 'ip' not in data:
			data['dhcp'] = True
			data['ip'] = [0, 0, 0, 0]
			data['netmask'] = [0, 0, 0, 0]
			data['gateway'] = [0, 0, 0, 0]

		# was "route -n | grep iface": the rows of this interface are picked below, without a shell
		cmd = argv("route", "-n")
		self.Console.ePopen(cmd,self.routeFinished, [iface, data, callback])

	def routeFinished(self, result, retval, extra_args):
		(iface, data, callback) = extra_args
		ipRegexp = r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}'
		ipPattern = re_compile(ipRegexp)
		ipLinePattern = re_compile(ipRegexp)

		for line in result.splitlines():
			# Iface is the last column of route -n
			if line.split()[-1:] != [iface]:
				continue
			print(line[0:7])
			if line[0:7] == "0.0.0.0":
				gateway = self.regExpMatch(ipPattern, line[16:31])
				if gateway:
					data['gateway'] = self.convertIP(gateway)
					
		self.ifaces[iface] = data
		self.loadNetworkConfig(iface,callback)

	def writeNetworkConfig(self):
		configured = []
		fp = StringIO()
		fp.write("# automatically generated by enigma 2\n# do NOT change manually!\n\n")
		fp.write("auto lo\n")
		fp.write("iface lo inet loopback\n\n")
		for ifacename, iface in list(self.ifaces.items()):
			if self.isBlacklisted(ifacename):
				continue
			if iface['up'] == True:
				fp.write("auto " + ifacename + "\n")
				configured.append(ifacename)
			if iface['dhcp'] == True:
				fp.write("iface "+ ifacename +" inet dhcp\n")
			if iface['dhcp'] == False:
				fp.write("iface "+ ifacename +" inet static\n")
				if 'ip' in iface:
					print(tuple(iface['ip']))
					fp.write("	address %d.%d.%d.%d\n" % tuple(iface['ip']))
					fp.write("	netmask %d.%d.%d.%d\n" % tuple(iface['netmask']))
					if 'gateway' in iface:
						fp.write("	gateway %d.%d.%d.%d\n" % tuple(iface['gateway']))
			if "configStrings" in iface:
				fp.write(iface["configStrings"])
			elif iface.get("keepStrings"):
				fp.write(iface["keepStrings"])
			if iface["preup"] is not False and "configStrings" not in iface:
				fp.write(iface["preup"])
			if iface["predown"] is not False and "configStrings" not in iface:
				fp.write(iface["predown"])
			fp.write("\n")				
		content = fp.getvalue()
		fp.close()
		# Generate completely before opening a file. Publish in the same directory,
		# preserving existing ownership and mode, including a symlink's real target.
		target = os_path.realpath('/etc/network/interfaces')
		try:
			previous = os.stat(target)
		except FileNotFoundError:
			previous = None
		fd, temporary = tempfile.mkstemp(prefix='.interfaces-', dir=os_path.dirname(target))
		try:
			with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as output:
				fd = None
				if previous is not None and hasattr(os, 'fchown'):
					os.fchown(output.fileno(), previous.st_uid, previous.st_gid)
				os.chmod(temporary, stat.S_IMODE(previous.st_mode) if previous is not None else 0o644)
				output.write(content)
				output.flush()
				os.fsync(output.fileno())
			os.replace(temporary, target)
		finally:
			if fd is not None:
				os.close(fd)
			if os_path.exists(temporary):
				os.unlink(temporary)
		self.configuredInterfaces = configured
		self.configuredNetworkAdapters = configured
		self.writeNameserverConfig(inregistreaza=False)

	def _dnsLock(self):
		if not hasattr(self, "_hdsDnsLacat"):
			self._hdsDnsLacat = Lock()
		return self._hdsDnsLacat

	def writeNameserverConfig(self, inregistreaza=True):
		self._hdsDnsGen = getattr(self, "_hdsDnsGen", 0) + 1
		servere = [tuple(n) for n in self.nameservers]
		with self._dnsLock():
			from Components.HdsRetea import scrieResolv, citesteDnsSalvat
			# Saving the board does not fix the old router's DHCP DNS.
			scrieResolv(servere if inregistreaza else citesteDnsSalvat())

	def loadNetworkConfig(self,iface,callback = None):
		interfaces = []
		# parse the interfaces-file
		try:
			fp = open('/etc/network/interfaces', 'r')
			interfaces = fp.readlines()
			fp.close()
		except:
			print("[Network.py] interfaces - opening failed")

		ifaces = {}
		currif = ""
		for i in interfaces:
			split = i.strip().split(' ')
			if (split[0] == "iface"):
				currif = split[1]
				ifaces[currif] = {}
				if (len(split) == 4 and split[3] == "dhcp"):
					ifaces[currif]["dhcp"] = True
				else:
					ifaces[currif]["dhcp"] = False
			if (currif == iface): #read information only for available interfaces
				if (split[0] == "address"):
					ifaces[currif]["address"] = list(map(int, split[1].split('.')))
					if "ip" in self.ifaces[currif]:
						if self.ifaces[currif]["ip"] != ifaces[currif]["address"] and ifaces[currif]["dhcp"] == False:
							self.ifaces[currif]["ip"] = list(map(int, split[1].split('.')))
				if (split[0] == "netmask"):
					ifaces[currif]["netmask"] = list(map(int, split[1].split('.')))
					if "netmask" in self.ifaces[currif]:
						if self.ifaces[currif]["netmask"] != ifaces[currif]["netmask"] and ifaces[currif]["dhcp"] == False:
							self.ifaces[currif]["netmask"] = list(map(int, split[1].split('.')))
				if (split[0] == "gateway"):
					ifaces[currif]["gateway"] = list(map(int, split[1].split('.')))
					if "gateway" in self.ifaces[currif]:
						if self.ifaces[currif]["gateway"] != ifaces[currif]["gateway"] and ifaces[currif]["dhcp"] == False:
							self.ifaces[currif]["gateway"] = list(map(int, split[1].split('.')))
				if (split[0] == "pre-up"):
					if "preup" in self.ifaces[currif]:
						self.ifaces[currif]["preup"] = i
				if (split[0] in ("pre-down","post-down")):
					if "predown" in self.ifaces[currif]:
						self.ifaces[currif]["predown"] = i
				if currif in ifaces and (split[0].startswith("wpa-") or split[0] == "udhcpc_opts"):
					# WiFi lines are kept, or the next save from any screen would drop them
					ifaces[currif].setdefault("keep", []).append("\t" + i.strip() + "\n")

		wanted = iface
		for ifacename, iface in list(ifaces.items()):
			if ifacename in self.ifaces:
				self.ifaces[ifacename]["dhcp"] = iface["dhcp"]
				if ifacename == wanted:
					self.ifaces[ifacename]["keepStrings"] = "".join(iface.get("keep", []))
		if self.Console:
			if len(self.Console.appContainers) == 0:
				# save configured interfacelist
				self.configuredNetworkAdapters = self.configuredInterfaces
				# load ns only once	
				def dupaNume():
					print("read configured interface:", ifaces)
					print("self.ifaces after loading:", self.ifaces)
					self.config_ready = True
					self.msgPlugins()
					if callback is not None:
						callback(True)
				self.loadNameserverConfig(callback=dupaNume)

	def _citesteNameserverConfig(self):
		resolv = None
		# PRM1 (26.11.2026): servers set by the user in "Nameserver settings" (/etc/enigma2/nameserversdns.conf) take precedence
		# over those written by udhcpc at startup, so they are not lost on DHCP reboot.
		try:
			from Components.HdsRetea import aplicaDnsSalvat
			if aplicaDnsSalvat():
				print("[Network.py] resolv.conf: serverele de nume ale omului puse la loc")
		except Exception as e:
			print("[Network.py] serverele de nume pastrate nu s-au putut pune: %s" % e)
		try:
			fp = open('/etc/resolv.conf', 'r')
			resolv = fp.readlines()
			fp.close()
		except:
			print("[Network.py] resolv.conf - opening failed")

		return resolv

	def _aplicaNameserverConfig(self, resolv):
		if resolv is None:
			return
		ipRegexp = r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}"
		nameserverPattern = re_compile("nameserver +" + ipRegexp)
		ipPattern = re_compile(ipRegexp)
		self.nameservers = []

		for line in resolv:
			if self.regExpMatch(nameserverPattern, line) is not None:
				ip = self.regExpMatch(ipPattern, line)
				if ip:
					self.nameservers.append(self.convertIP(ip))

		print("nameservers:", self.nameservers)

	def loadNameserverConfig(self, callback=None):
		if callback is None:
			with self._dnsLock():
				resolv = self._citesteNameserverConfig()
			self._aplicaNameserverConfig(resolv)
			return
		job = getattr(self, "_hdsDnsCerere", None)
		if job is not None:
			job["callback"].append(callback)
			return
		from enigma import eTimer
		job = {"gata": False, "generatie": getattr(self, "_hdsDnsGen", 0), "callback": [callback], "ceas": eTimer()}
		self._hdsDnsCerere = job
		lacat = self._dnsLock()
		def preia():
			if not job["gata"]:
				job["ceas"].start(100, True)
				return
			self._hdsDnsCerere = None
			if job["generatie"] == getattr(self, "_hdsDnsGen", 0) and "resolv" in job:
				self._aplicaNameserverConfig(job["resolv"])
			for f in job["callback"]:
				try:
					f()
				except Exception as e:
					print('[Network] dupa citirea DNS: %s' % type(e).__name__)
		def lucru():
			try:
				with lacat:
					job["resolv"] = self._citesteNameserverConfig()
			except Exception as e:
				print("[Network.py] citirea DNS: %s" % type(e).__name__)
			finally:
				job["gata"] = True
		job["ceas"].callback.append(preia)
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			job["gata"] = True
		job["ceas"].start(100, True)

	def getInstalledAdapters(self):
		adapters = []
		try:
			interfete = listdir('/sys/class/net')
		except OSError as eroare:
			print("[Network.py] sysfs indisponibil, citesc interfetele din nucleu: %s" % eroare)
			try:
				interfete = [nume for _, nume in if_nameindex()]
			except OSError as exceptie:
				print("[Network.py] enumerarea interfetelor a esuat: %s" % exceptie)
				interfete = []
		for x in interfete:
			if self.isBlacklisted(x):
				continue
			if not validIfaceName(x):
				print("[Network.py] skipping interface with unexpected name %r" % x)
				continue
			adapters.append(x)
		return adapters

	def getConfiguredAdapters(self):
		return [iface for iface in self.configuredNetworkAdapters if not self.isBlacklisted(iface)]

	def getNumberOfAdapters(self):
		return len(self.getAdapterList())

	def getFriendlyAdapterName(self, x):
		if x in list(self.friendlyNames.keys()):
			return self.friendlyNames.get(x, x)
		self.friendlyNames[x] = self.getFriendlyAdapterNaming(x)
		return self.friendlyNames.get(x, x) # when we have no friendly name, use adapter name

	def getFriendlyAdapterNaming(self, iface):
		name = None
		if self.isWirelessInterface(iface):
			if iface not in self.wlan_interfaces:
				name = _("WLAN connection")
				if len(self.wlan_interfaces):
					name += " " + str(len(self.wlan_interfaces)+1)
				self.wlan_interfaces.append(iface)								
		else:
			if iface not in self.lan_interfaces:
				name = _("LAN connection")
				if len(self.lan_interfaces):
					name += " " + str(len(self.lan_interfaces)+1)
				self.lan_interfaces.append(iface)
		return name
	
	def getFriendlyAdapterDescription(self, iface):
		if not self.isWirelessInterface(iface):
			return _('Ethernet network interface')

		moduledir = self.getWlanModuleDir(iface)
		if moduledir:
			name = os_path.basename(os_path.realpath(moduledir))
			if name in ('ath_pci','ath5k'):
				name = 'Atheros'
			elif name in ('rt73','rt73usb','rt3070sta'):
				name = 'Ralink'
			elif name == 'zd1211b':
				name = 'Zydas'
			elif name == 'r871x_usb_drv':
				name = 'Realtek'
		else:
			name = _('Unknown')

		return name + ' ' + _('wireless network interface')

	def getAdapterName(self, iface):
		return iface

	def getAdapterList(self):
		return [iface for iface in self.ifaces if not self.isBlacklisted(iface)]

	def getAdapterAttribute(self, iface, attribute):
		if iface in self.ifaces:
			if attribute in self.ifaces[iface]:
				return self.ifaces[iface][attribute]
		return None

	def setAdapterAttribute(self, iface, attribute, value):
		print("setting for adapter", iface, "attribute", attribute, " to value", value)
		if iface in self.ifaces:
			self.ifaces[iface][attribute] = value

	def removeAdapterAttribute(self, iface, attribute):
		if iface in self.ifaces:
			if attribute in self.ifaces[iface]:
				del self.ifaces[iface][attribute]

	def getNameserverList(self):
		if len(self.nameservers) == 0:
			return [[0, 0, 0, 0], [0, 0, 0, 0]]
		else: 
			return self.nameservers

	def clearNameservers(self):
		self._hdsDnsGen = getattr(self, "_hdsDnsGen", 0) + 1
		self.nameservers = []

	def addNameserver(self, nameserver):
		self._hdsDnsGen = getattr(self, "_hdsDnsGen", 0) + 1
		if nameserver not in self.nameservers:
			self.nameservers.append(nameserver)

	def removeNameserver(self, nameserver):
		self._hdsDnsGen = getattr(self, "_hdsDnsGen", 0) + 1
		if nameserver in self.nameservers:
			self.nameservers.remove(nameserver)

	def changeNameserver(self, oldnameserver, newnameserver):
		self._hdsDnsGen = getattr(self, "_hdsDnsGen", 0) + 1
		if oldnameserver in self.nameservers:
			for i in range(len(self.nameservers)):
				if self.nameservers[i] == oldnameserver:
					self.nameservers[i] = newnameserver

	def resetNetworkConfig(self, mode='lan', callback = None):
		self.resetNetworkConsole = Console()
		self.commands = []
		self.commands.append("/etc/init.d/avahi-daemon stop")
		for iface in list(self.ifaces.keys()):
			if iface != 'eth0' or not self.onRemoteRootFS():
				self.commands.append(argv("ip", "addr", "flush", "dev", iface))
		self.commands.append("/etc/init.d/networking stop")
		self.commands.append("killall -9 udhcpc")
		self.commands.append("rm /var/run/udhcpc*")
		self.resetNetworkConsole.eBatch(self.commands, self.resetNetworkFinishedCB, [mode, callback], debug=True)

	def resetNetworkFinishedCB(self, extra_args):
		(mode, callback) = extra_args
		if len(self.resetNetworkConsole.appContainers) == 0:
			self.writeDefaultNetworkConfig(mode, callback)

	def writeDefaultNetworkConfig(self,mode='lan', callback = None):
		fp = open('/etc/network/interfaces', 'w')
		fp.write("# automatically generated by enigma 2\n# do NOT change manually!\n\n")
		fp.write("auto lo\n")
		fp.write("iface lo inet loopback\n\n")
		if mode == 'wlan':
			fp.write("auto wlan0\n")
			fp.write("iface wlan0 inet dhcp\n")
		if mode == 'wlan-mpci':
			fp.write("auto ath0\n")
			fp.write("iface ath0 inet dhcp\n")
		if mode == 'lan':
			fp.write("auto eth0\n")
			fp.write("iface eth0 inet dhcp\n")
		fp.write("\n")
		fp.close()

		self.resetNetworkConsole = Console()
		self.commands = []
		if mode == 'wlan':
			self.commands.append("ifconfig eth0 down")
			self.commands.append("ifconfig ath0 down")
			self.commands.append("ifconfig wlan0 up")
		if mode == 'wlan-mpci':
			self.commands.append("ifconfig eth0 down")
			self.commands.append("ifconfig wlan0 down")
			self.commands.append("ifconfig ath0 up")		
		if mode == 'lan':			
			self.commands.append("ifconfig eth0 up")
			self.commands.append("ifconfig wlan0 down")
			self.commands.append("ifconfig ath0 down")
		self.commands.append("/etc/init.d/avahi-daemon start")	
		self.resetNetworkConsole.eBatch(self.commands, self.resetNetworkFinished, [mode,callback], debug=True)	

	def resetNetworkFinished(self,extra_args):
		(mode, callback) = extra_args
		if len(self.resetNetworkConsole.appContainers) == 0:
			if callback is not None:
				callback(True,mode)

	def checkNetworkState(self,statecallback):
		# www.dream-multimedia-tv.de, www.heise.de, www.google.de
		self.NetworkState = 0
		cmd1 = "ping -c 1 82.149.226.170"
		cmd2 = "ping -c 1 193.99.144.85"
		cmd3 = "ping -c 1 209.85.135.103"
		self.PingConsole = Console()
		self.PingConsole.ePopen(cmd1, self.checkNetworkStateFinished,statecallback)
		self.PingConsole.ePopen(cmd2, self.checkNetworkStateFinished,statecallback)
		self.PingConsole.ePopen(cmd3, self.checkNetworkStateFinished,statecallback)
		
	def checkNetworkStateFinished(self, result, retval,extra_args):
		(statecallback) = extra_args
		if self.PingConsole is not None:
			if retval == 0:
				self.PingConsole = None
				statecallback(self.NetworkState)
			else:
				self.NetworkState += 1
				if len(self.PingConsole.appContainers) == 0:
					statecallback(self.NetworkState)
		
	def restartNetwork(self,callback = None):
		self.restartConsole = Console()
		self.config_ready = False
		self.msgPlugins()
		self.commands = []
		self.commands.append("/etc/init.d/avahi-daemon stop")
		for iface in list(self.ifaces.keys()):
			if iface != 'eth0' or not self.onRemoteRootFS():
				self.commands.append(argv("ifdown", iface))
				self.commands.append(argv("ip", "addr", "flush", "dev", iface))
		self.commands.append("/etc/init.d/networking stop")
		self.commands.append("killall -9 udhcpc")
		self.commands.append("rm /var/run/udhcpc*")
		# HDSatelit (support session 906594, Realtek RTL8822CU on SF8008): ifdown/ifup does not reinitialise the chip of a
		# USB WiFi adapter (the driver closes and opens it with the chip left powered), so a chip gone deaf only came back
		# after rebooting the receiver. Here the chip of every USB WiFi adapter is started again between stop and start
		# (tools/hds-wifi-reporneste.py: driver unbind and bind, firmware loaded again); the web page /network goes through
		# this same function. The WiFi watchdog (Components/HdsPazaWifi.py) starts its countdown again.
		hdsWifi = []
		try:
			from Components import HdsPazaWifi
			HdsPazaWifi.amana()
			hdsWifi = HdsPazaWifi.deRepornit([i for i in self.ifaces.keys() if validIfaceName(i)])
		except Exception as e:
			print("[Network.py] Wi-Fi USB la Repornire retea: %s" % e)
		for iface in hdsWifi:
			self.commands.append(argv(*(HdsPazaWifi.PYTHON + (HdsPazaWifi.PROGRAM, "--fara-ifupdown", iface))))
		self.commands.append("/etc/init.d/networking start")
		self.commands.append("/etc/init.d/avahi-daemon start")
		self.restartConsole.eBatch(self.commands, self.restartNetworkFinished, callback, debug=True)
	
	def restartNetworkFinished(self,extra_args):
		( callback ) = extra_args
		ipv6AfterNetwork()
		# HDSatelit (HSP1512A): ifup gave the WiFi card back to the home network; the receiver's own WiFi network
		# (Components/HdsReteaWifiReceptor.py) starts again if the user left it on
		try:
			from Components import HdsReteaWifiReceptor
			HdsReteaWifiReceptor.dupaRepornireaRetelei()
		except Exception as e:
			print("[Network.py] receiver WiFi network after restart: %s" % e)
		if callback is not None:
			callback(True)

	def getLinkState(self,iface,callback):
		cmd = argv(self.ethtool_bin, iface)
		self.LinkConsole = Console()
		self.LinkConsole.ePopen(cmd, self.getLinkStateFinished,callback)

	def getLinkStateFinished(self, result, retval,extra_args):
		(callback) = extra_args

		if self.LinkConsole is not None:
			if len(self.LinkConsole.appContainers) == 0:
				callback(result)
			
	def stopPingConsole(self):
		if self.PingConsole is not None:
			if len(self.PingConsole.appContainers):
				for name in list(self.PingConsole.appContainers.keys()):
					self.PingConsole.kill(name)

	def stopLinkStateConsole(self):
		if self.LinkConsole is not None:
			if len(self.LinkConsole.appContainers):
				for name in list(self.LinkConsole.appContainers.keys()):
					self.LinkConsole.kill(name)
					
	def stopDNSConsole(self):
		if self.DnsConsole is not None:
			if len(self.DnsConsole.appContainers):
				for name in list(self.DnsConsole.appContainers.keys()):
					self.DnsConsole.kill(name)
					
	def stopRestartConsole(self):
		if self.restartConsole is not None:
			if len(self.restartConsole.appContainers):
				for name in list(self.restartConsole.appContainers.keys()):
					self.restartConsole.kill(name)
					
	def stopGetInterfacesConsole(self):
		if self.Console is not None:
			if len(self.Console.appContainers):
				for name in list(self.Console.appContainers.keys()):
					self.Console.kill(name)
					
	def stopDeactivateInterfaceConsole(self):
		if self.deactivateInterfaceConsole is not None:
			self.deactivateInterfaceConsole.killAll()
			self.deactivateInterfaceConsole = None

	def stopActivateInterfaceConsole(self):
		if self.activateInterfaceConsole is not None:
			self.activateInterfaceConsole.killAll()
			self.activateInterfaceConsole = None
					
	def checkforInterface(self,iface):
		if self.getAdapterAttribute(iface, 'up') is True:
			return True
		else:
			try:
				ret = subprocess.call(["ifconfig", iface, "up"])
				subprocess.call(["ifconfig", iface, "down"])
			except OSError:
				ret = -1
			if ret == 0:
				return True
			else:
				return False

	def checkDNSLookup(self,statecallback):
		# counted from zero at every check, like checkNetworkState (it grew from one check to the next, so after one
		# failed check every later one reported "unconfirmed")
		self.DnsState = 0
		cmd1 = "nslookup www.dream-multimedia-tv.de"
		cmd2 = "nslookup www.heise.de"
		cmd3 = "nslookup www.google.de"
		self.DnsConsole = Console()
		self.DnsConsole.ePopen(cmd1, self.checkDNSLookupFinished,statecallback)
		self.DnsConsole.ePopen(cmd2, self.checkDNSLookupFinished,statecallback)
		self.DnsConsole.ePopen(cmd3, self.checkDNSLookupFinished,statecallback)
		
	def checkDNSLookupFinished(self, result, retval,extra_args):
		(statecallback) = extra_args
		if self.DnsConsole is not None:
			if retval == 0:
				self.DnsConsole = None
				statecallback(self.DnsState)
			else:
				self.DnsState += 1
				if len(self.DnsConsole.appContainers) == 0:
					statecallback(self.DnsState)

	def deactivateInterface(self,ifaces,callback = None):
		self.config_ready = False
		self.msgPlugins()
		hdsAmanaPazaWifi()
		commands = []
		def buildCommands(iface):
			commands.append(argv("ifdown", iface))
			commands.append(argv("ip", "addr", "flush", "dev", iface))
			#wpa_supplicant sometimes doesn't quit properly on SIGTERM
			if os_path.exists('/var/run/wpa_supplicant/'+ iface):
				commands.append(argv("wpa_cli", "-i" + iface, "terminate"))
			
		if not self.deactivateInterfaceConsole:
			self.deactivateInterfaceConsole = Console()

		if isinstance(ifaces, (list, tuple)):
			for iface in ifaces:
				if iface != 'eth0' or not self.onRemoteRootFS():
					buildCommands(iface)
		else:
			if ifaces == 'eth0' and self.onRemoteRootFS():
				if callback is not None:
					callback(True)
				return
			buildCommands(ifaces)
		self.deactivateInterfaceConsole.eBatch(commands, self.deactivateInterfaceFinished, [ifaces,callback], debug=True)

	def deactivateInterfaceFinished(self,extra_args):
		(ifaces, callback) = extra_args
		def checkCommandResult(iface):
			key = commandKey(argv("ifdown", iface))
			if self.deactivateInterfaceConsole and key in self.deactivateInterfaceConsole.appResults:
				result = str(self.deactivateInterfaceConsole.appResults.get(key)).strip("\n")
				if result == "ifdown: interface " + iface + " not configured":
					return False
				else:
					return True
		#ifdown sometimes can't get the interface down.
		commands = []
		if isinstance(ifaces, (list, tuple)):
			for iface in ifaces:
				if checkCommandResult(iface) is False:
					commands.append(argv("ifconfig", iface, "down"))
		else:
			if checkCommandResult(ifaces) is False:
				commands.append(argv("ifconfig", ifaces, "down"))

		if self.deactivateInterfaceConsole:
			if len(self.deactivateInterfaceConsole.appContainers) == 0:
				if commands:
					# The callback may start ifup; the forced down must have finished first.
					def downFinished(_extra):
						if callback is not None:
							callback(True)
					self.deactivateInterfaceConsole.eBatch(commands, downFinished)
				elif callback is not None:
					callback(True)

	def activateInterface(self,iface,callback = None):
		hdsAmanaPazaWifi()
		if self.config_ready:
			self.config_ready = False
			self.msgPlugins()
		if iface == 'eth0' and self.onRemoteRootFS():
			if callback is not None:
				callback(True)
			return
		if not self.activateInterfaceConsole:
			self.activateInterfaceConsole = Console()
		commands = []
		commands.append(argv("ifup", iface))
		self.activateInterfaceConsole.eBatch(commands, self.activateInterfaceFinished, callback, debug=True)

	def activateInterfaceFinished(self,extra_args):
		callback = extra_args
		if self.activateInterfaceConsole:
			if len(self.activateInterfaceConsole.appContainers) == 0:
				ipv6AfterNetwork()
				if callback is not None:
					callback(True)

	def sysfsPath(self, iface):
		return '/sys/class/net/' + iface

	def isWirelessInterface(self, iface):
		if iface in self.wlan_interfaces:
			return True

		# phy80211: cfg80211 drivers (nl80211); wireless: wireless extensions
		if os_path.isdir(self.sysfsPath(iface) + '/wireless') or os_path.exists(self.sysfsPath(iface) + '/phy80211'):
			return True

		# r871x_usb_drv on kernel 2.6.12 is not identifiable over /sys/class/net/'ifacename'/wireless so look also inside /proc/net/wireless
		device = re_compile('[a-z]{2,}[0-9]*:')
		ifnames = []
		try:
			with open('/proc/net/wireless', 'r') as fp:
				for line in fp:
					match = device.search(line)
					if match:
						ifnames.append(match.group()[:-1])
		except (IOError, OSError):
			# kernels without wireless extensions have no /proc/net/wireless
			pass
		if iface in ifnames:
			return True

		return False

	def getWlanModuleDir(self, iface = None):
		devicedir = self.sysfsPath(iface) + '/device'
		moduledir = devicedir + '/driver/module'
		if os_path.isdir(moduledir):
			return moduledir

		# identification is not possible over default moduledir
		for x in listdir(devicedir):
			# rt3070 on kernel 2.6.18 registers wireless devices as usb_device (e.g. 1-1.3:1.0) and identification is only possible over /sys/class/net/'ifacename'/device/1-xxx
			if x.startswith("1-"):
				moduledir = devicedir + '/' + x + '/driver/module'
				if os_path.isdir(moduledir):
					return moduledir
		# rt73, zd1211b, r871x_usb_drv on kernel 2.6.12 can be identified over /sys/class/net/'ifacename'/device/driver, so look also here
		moduledir = devicedir + '/driver'
		if os_path.isdir(moduledir):
			return moduledir

		return None

	def detectWlanModule(self, iface = None):
		if not self.isWirelessInterface(iface):
			return None

		devicedir = self.sysfsPath(iface) + '/device'
		if os_path.exists(self.sysfsPath(iface) + '/phy80211') or os_path.isdir(devicedir + '/ieee80211'):
			return 'nl80211'

		moduledir = self.getWlanModuleDir(iface)
		if moduledir:
			module = os_path.basename(os_path.realpath(moduledir))
			if module in ('ath_pci','ath5k'):
				return 'madwifi'
			if module in ('rt73','rt73'):
				return 'ralink'
			if module == 'zd1211b':
				return 'zydas'
		return 'wext'
	
	def calc_netmask(self,nmask):
		from struct import pack, unpack
		from socket import inet_ntoa, inet_aton
		mask = 1<<31
		xnet = (1<<32)-1
		cidr_range = list(range(0, 33))
		cidr = int(nmask)
		if cidr not in cidr_range:
			print('cidr invalid: %d' % cidr)
			return None
		else:
			nm = ((1<<cidr)-1)<<(32-cidr)
			netmask = str(inet_ntoa(pack('>L', nm)))
			return netmask
	
	def msgPlugins(self):
		if self.config_ready is not None:
			for p in plugins.getPlugins(PluginDescriptor.WHERE_NETWORKCONFIG_READ):
				p(reason=self.config_ready)
	
iNetwork = Network()

def InitNetwork():
	pass
