import sys, os
sys.path.insert(0, r"$HDS_RADACINA/hdsatelit-image-win1112a\win\python")
import HdsWindowsCompat, signal
from twisted.internet import reactor
got=[]
signal.signal(12, lambda n,f: got.append(n))
reactor.callLater(0.3, os.kill, os.getpid(), 12)
reactor.callLater(1.0, reactor.stop)
reactor.run()
print("USR2 primit:", got)
