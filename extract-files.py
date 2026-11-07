#!/usr/bin/env -S PYTHONPATH=../../../tools/extract-utils python3
#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

from functools import partial

from extract_utils.file import File
from extract_utils.fixups_blob import (
    blob_fixup,
    blob_fixups_user_type,
)
from extract_utils.fixups_lib import (
    lib_fixups,
    lib_fixups_user_type,
)
from extract_utils.main import (
    ExtractUtils,
    ExtractUtilsModule,
)
from extract_utils.makefiles import write_product_copy_files


namespace_imports = [
    'device/samsung/s5e8825-common',
    'hardware/samsung',
    'hardware/samsung_slsi-linaro/exynos',
    'hardware/samsung_slsi-linaro/graphics',
]

blob_fixups: blob_fixups_user_type = {
    # Camera - Dependecies
    'vendor/lib64/libsensorlistener.so': blob_fixup().add_needed('libsensorndkbridge_shim.samsung.so'),
    # GNSS
    'vendor/bin/hw/gpsd': blob_fixup()
        .patch_file('scripts/blob-patches/gpsd.py', need_tmp_dir=False)
        .replace_needed('libcrypto.so', 'libcrypto-v33.so'),
    'vendor/etc/init/init.gps.rc': blob_fixup().regex_replace('.sh', 'd /vendor/etc/gnss/gps.cfg'),
    (
        'vendor/etc/init/init.gps.rc',
        'vendor/etc/init/vendor.samsung.hardware.gnss-service.rc',
    ): blob_fixup().regex_replace(r'\n.*:[\s\S]*', ''),
    # RIL
    'vendor/etc/init/init.vendor.rilcommon.rc': blob_fixup().regex_replace('\n.*\n.*n}\n', ''),
    # Sensors
    (
        'vendor/lib64/sensors.inputvirtual.so',
        'vendor/lib64/sensors.sensorhub.so',
    ): blob_fixup().remove_needed('libhidltransport.so'),
}  # fmt: skip

lib_fixups: lib_fixups_user_type = {
    **lib_fixups,
    # Security - TEEGRIS
    'libuuid': lambda lib, *_: f'{lib}.vendor'
}  # fmt: skip

module = ExtractUtilsModule(
    's5e8825-common',
    'samsung',
    namespace_imports=namespace_imports,
    blob_fixups=blob_fixups,
    lib_fixups=lib_fixups,
    skip_main_proprietary_file=True,
)

# Main
module.add_proprietary_file('proprietary-files/main.txt')

# Audio
module.add_apex_proprietary_file(
    'proprietary-files/apex/audio.txt',
    'vendor/apex/com.android.hardware.audio.exynos.apex',
)

# GNSS
module.proprietary_files[0].add_post_makefile_generation_fn(
    partial(write_product_copy_files, files=[File('vendor/firmware/gnss.bin')]),
)

# RIL
module.add_proprietary_file(
    'products/ril/proprietary-files.txt'
).add_copy_files_guard('TARGET_HAS_RIL', 'true')

if __name__ == '__main__':
    utils = ExtractUtils.device(module)
    utils.run()
