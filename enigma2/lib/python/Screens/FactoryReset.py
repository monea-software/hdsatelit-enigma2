from Screens.MessageBox import MessageBox

class FactoryReset(MessageBox):
	def __init__(self, session):
		MessageBox.__init__(self, session, _("When you do a factory reset, you will lose ALL your configuration data\n"
			"(including bouquets, services, satellite data ...)\n"
			"After completion of factory reset, your receiver will restart automatically!\n\n"
			"Really do a factory reset?") + '\n\n' + _("Poți păstra separat setările antenei și ale tunerelor."), MessageBox.TYPE_YESNO,
			list=[(_("Revino la fabrică și păstrează antena"), 'antena'), (_("Resetează și antena"), True), (_("Renunță"), False)])
		self.skinName = "MessageBox"
