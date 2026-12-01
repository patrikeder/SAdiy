#! /bin/bash
# Full build of the SAdiy image. Hardware description: session R's engine XSA (PS7 with SPI0, I2C0 and the EMIO GPIO;
# the engine in the bitstream), a snapshot in the project's xsa/ directory. XSA=<file> builds from another one,
# for example the Phase 1 XSA (zynq-ebaz/build/phase1/ebaz4205_sadiy.xsa, made by rtl/vivado/phase1.tcl).
# Also installs system-user.dtsi from this directory into the project. (The kernel fragment user_lcd.cfg for the adapter LCD
# was removed 2026-12-01; a copy that is still in the project's linux-xlnx recipe can stay or be deleted there.)
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
XSA=${XSA:-$HERE/xsa/ebaz_sadiy_20261115_0003.xsa}
DEPLOY=${DEPLOY:-/media/patrik/Workspaces/uC/SAdiy-linux/zynq-ebaz/sw/deploy/petalinux}
source ../petalinux_2502/settings.sh
if [ -d "$DEPLOY" ]; then
  cp "$DEPLOY/system-user.dtsi" project-spec/meta-user/recipes-bsp/device-tree/files/system-user.dtsi
fi
petalinux-config --get-hw-description="$XSA" --silentconfig || exit 1
petalinux-build || exit 1
petalinux-package --boot --fsbl --fpga --u-boot --force
petalinux-package wic
