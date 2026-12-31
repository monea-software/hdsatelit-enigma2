# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# PCX1112A (etapa 3): face un .ova (VirtualBox/VMware) din .vmdk-ul scos de oe-core din acelasi .wic: un tar cu un .ovf (descriere: 2 procesoare,
# 2 GiB, retea, controler SATA) si .vmdk-ul. Folosire: py -3.12 hds-ova.py intrare.vmdk iesire.ova [nume] [RAM-MiB]
# Fara dependinte (numai biblioteca standard). Proba: teste/test_pcx1112a_ova.py.
import os, sys, tarfile, tempfile

OVF = """<?xml version="1.0" encoding="UTF-8"?>
<Envelope xmlns="http://schemas.dmtf.org/ovf/envelope/1" xmlns:ovf="http://schemas.dmtf.org/ovf/envelope/1" xmlns:rasd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_ResourceAllocationSettingData" xmlns:vssd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_VirtualSystemSettingData" xmlns:vmw="http://www.vmware.com/schema/ovf">
  <References><File ovf:id="file1" ovf:href="{vmdk}" ovf:size="{marime}"/></References>
  <DiskSection><Info>Discul</Info><Disk ovf:diskId="vmdisk1" ovf:fileRef="file1" ovf:capacity="{capacitate}" ovf:capacityAllocationUnits="byte" ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/></DiskSection>
  <NetworkSection><Info>Reteaua</Info><Network ovf:name="NAT"><Description>NAT</Description></Network></NetworkSection>
  <VirtualSystem ovf:id="{nume}">
    <Info>HD Satelit OS</Info><Name>{nume}</Name>
    <OperatingSystemSection ovf:id="101"><Info>Linux 64-bit</Info></OperatingSystemSection>
    <VirtualHardwareSection><Info>Hardware</Info>
      <System><vssd:ElementName>Virtual Hardware Family</vssd:ElementName><vssd:InstanceID>0</vssd:InstanceID><vssd:VirtualSystemType>virtualbox-2.2</vssd:VirtualSystemType></System>
      <Item><rasd:Caption>2 CPU</rasd:Caption><rasd:InstanceID>1</rasd:InstanceID><rasd:ResourceType>3</rasd:ResourceType><rasd:VirtualQuantity>2</rasd:VirtualQuantity></Item>
      <Item><rasd:AllocationUnits>MegaBytes</rasd:AllocationUnits><rasd:Caption>{ram} MB</rasd:Caption><rasd:InstanceID>2</rasd:InstanceID><rasd:ResourceType>4</rasd:ResourceType><rasd:VirtualQuantity>{ram}</rasd:VirtualQuantity></Item>
      <Item><rasd:Address>0</rasd:Address><rasd:Caption>SATA</rasd:Caption><rasd:InstanceID>3</rasd:InstanceID><rasd:ResourceSubType>AHCI</rasd:ResourceSubType><rasd:ResourceType>20</rasd:ResourceType></Item>
      <Item><rasd:AddressOnParent>0</rasd:AddressOnParent><rasd:Caption>disk1</rasd:Caption><rasd:HostResource>/disk/vmdisk1</rasd:HostResource><rasd:InstanceID>4</rasd:InstanceID><rasd:Parent>3</rasd:Parent><rasd:ResourceType>17</rasd:ResourceType></Item>
      <Item><rasd:AutomaticAllocation>true</rasd:AutomaticAllocation><rasd:Caption>Ethernet</rasd:Caption><rasd:Connection>NAT</rasd:Connection><rasd:InstanceID>5</rasd:InstanceID><rasd:ResourceSubType>E1000</rasd:ResourceSubType><rasd:ResourceType>10</rasd:ResourceType></Item>
      <vmw:Config ovf:required="false" vmw:key="firmware" vmw:value="efi"/>
    </VirtualHardwareSection>
  </VirtualSystem>
</Envelope>
"""


def capacitate_vmdk(vmdk):
	"""Marimea discului virtual (octeti) din antetul VMDK sparse („KDMV”, capacity in sectoare la octetul 12); altfel marimea fisierului.
	PCP1312A 16.12: OVF-ul avea marimea fisierului comprimat (962 MB) in loc de discul de 9 GB."""
	import struct
	with open(vmdk, "rb") as f:
		cap = f.read(20)
	if cap[:4] == b"KDMV":
		return struct.unpack_from("<Q", cap, 12)[0] * 512
	return os.path.getsize(vmdk)


def fa_ova(vmdk, iesire, nume="HD Satelit OS", ram=2048):
	marime = os.path.getsize(vmdk)
	# PCP1312A 16.12: firmware EFI cerut pentru VMware (vmw:Config); imaginea porneste numai pe UEFI. VirtualBox nu citeste cheia: EFI se bifeaza
	ovf = OVF.format(vmdk=os.path.basename(vmdk), marime=marime, capacitate=capacitate_vmdk(vmdk), nume=nume, ram=ram)
	with tempfile.TemporaryDirectory() as d:
		cale_ovf = os.path.join(d, os.path.splitext(os.path.basename(iesire))[0] + ".ovf")
		with open(cale_ovf, "w", encoding="utf-8", newline="\n") as f:
			f.write(ovf)
		with tarfile.open(iesire, "w", format=tarfile.USTAR_FORMAT) as t:  # .ovf primul, cum cere OVA
			t.add(cale_ovf, arcname=os.path.basename(cale_ovf))
			t.add(vmdk, arcname=os.path.basename(vmdk))
	return iesire


if __name__ == "__main__":
	if len(sys.argv) < 3:
		sys.exit("folosire: hds-ova.py intrare.vmdk iesire.ova [nume] [RAM-MiB]")
	fa_ova(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "HD Satelit OS", int(sys.argv[4]) if len(sys.argv) > 4 else 2048)
	print("scris", sys.argv[2])
