# Keep rescue, bootloader and radio firmware out of unattended image installs.
BAD_RECOMMENDATIONS:append:meson64 = " dreambox-bootlogo dream-gpt-startup flash-nrf52 nrf52-firmware-dreamone nrf52-firmware-dreamtwo nrf52-firmware-rcu"
PACKAGE_EXCLUDE:append:meson64 = " u-boot-bin dream-gpt-startup flash-nrf52 nrf52-firmware-dreamone nrf52-firmware-dreamtwo nrf52-firmware-rcu"
BAD_RECOMMENDATIONS:remove:meson64 = "kernel-module-wireguard kernel-module-wireguard-4.4.35 wireguard-module"
# DRK0812A (08.12.2026): nucleul imaginii la pornire (din multiboot numai mesaj; din memoria interna scrie nucleul din /boot o data)
IMAGE_INSTALL:append:meson64 = " enigma2-plugin-systemplugins-hdsnucleudream"
