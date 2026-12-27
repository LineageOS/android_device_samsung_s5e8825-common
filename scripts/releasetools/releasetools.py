#
# SPDX-FileCopyrightText: The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

import re

import common


def IsFirmwareVersion(version):
    return (
        len(version) in (13, 14)
        and version.isascii()
        and version.isalnum()
        and version.isupper()
        and (
            version.startswith('SC')
            or (version[0].isalpha() and version[1].isdigit())
        )
        and version[-6] in 'SU'
    )


def ReadFirmwareVersions(data, suffix=''):
    strings = (
        match[0].decode('ascii') for match in re.finditer(rb'[ -~]{13,}', data)
    )
    versions = (
        text.removesuffix(suffix) for text in strings if text.endswith(suffix)
    )
    return (version for version in versions if IsFirmwareVersion(version))


def FirmwareModel(prefix):
    if not prefix.startswith('SC'):
        return f'SM-{prefix}'
    return f'SC-{prefix[2:]}' if prefix[2].isdigit() else prefix


def ReadSupportedFirmware(input_zip):
    names = input_zip.namelist()
    default = next(
        version
        for name in names
        if name.rpartition('/')[0] == 'VENDOR/tee' and not name.endswith('/')
        for version in ReadFirmwareVersions(input_zip.read(name), '0Y0')
    )

    alternates = set()
    for name in names:
        folder, _, ta = name.rpartition('/')
        parent, _, version = folder.rpartition('/')
        if (
            parent == 'VENDOR/firmware/tee'
            and ta
            and IsFirmwareVersion(version)
        ):
            alternates.add(version)

    supported: dict[str, list[str]] = {}
    for version in sorted(alternates - {default}) + [default]:
        supported.setdefault(FirmwareModel(version[:-8]), []).append(version)
    return supported


def AppendAssertions(info, input_zip):
    supported = ReadSupportedFirmware(input_zip)
    append = info.script.AppendExtra
    models = ' || '.join(
        f'getprop("ro.boot.em.model") == "{model}"' for model in supported
    )
    append(
        f'{models} || abort("E3004: This package does not support your model; '
        'you have \\"" + getprop("ro.boot.em.model") + "\\".");'
    )

    append('if getprop("ro.boot.custom_bootloader") != "1" then')
    for model, versions in supported.items():
        latest = versions[-1]
        mismatch = ' && '.join(
            f'getprop("ro.boot.bootloader") != "{version}"'
            for version in versions
        )
        append(f'  if getprop("ro.boot.em.model") == "{model}" then')
        append(f'    if {mismatch} then')
        append(
            f'      abort("E3004: This package requires \\"{latest}\\" '
            'bootloader; you have \\"" + '
            'getprop("ro.boot.bootloader") + "\\".");'
        )
        append('    endif;')
        if len(versions) > 1:
            append(f'    if getprop("ro.boot.bootloader") != "{latest}" then')
            append(
                f'      ui_print("WARNING: You are not running '
                f'{latest} firmware. '
                'Please update to avoid issues.");'
            )
            append('    endif;')
        append('  endif;')
    append('endif;')


def AppendImage(info, name, partition, data, indent=''):
    common.ZipWriteStr(info.output_zip, name, data)
    info.script.AppendExtra(
        f'{indent}ui_print("Patching {partition} image unconditionally...");'
    )
    info.script.AppendExtra(
        f'{indent}package_extract_file("{name}", '
        f'"/dev/block/by-name/{partition}");'
    )


def AppendInstallEnd(info, input_zip):
    for partition in ('dtbo', 'vbmeta', 'vendor_boot'):
        name = f'{partition}.img'
        AppendImage(info, name, partition, input_zip.read(f'IMAGES/{name}'))

    names = input_zip.namelist()
    modems = [
        name for name in names if re.fullmatch(r'RADIO/modem\.bin_.+', name)
    ]
    if not modems and 'RADIO/modem.bin' in names:
        modems = ['RADIO/modem.bin']
    if not modems:
        return

    append = info.script.AppendExtra
    append('if getprop("ro.boot.custom_bootloader") != "1" then')
    for path in modems:
        data = input_zip.read(path)
        version = next(ReadFirmwareVersions(data))
        prefix, revision = version[:-8], version[-5]
        check = (
            '/system/bin/strings /dev/block/by-name/radio | '
            f"/system/bin/grep -q '^{prefix}..[SU]{revision}...._'"
        )
        append(
            f'  if getprop("ro.boot.em.model") == '
            f'"{FirmwareModel(prefix)}" && '
            f'run_program("/system/bin/sh", "-c", "{check}") == "0" then'
        )
        AppendImage(info, path.rsplit('/', 1)[-1], 'radio', data, '    ')
        append('  endif;')
    append('endif;')


def FullOTA_Assertions(info):
    AppendAssertions(info, info.input_zip)


def FullOTA_InstallEnd(info):
    AppendInstallEnd(info, info.input_zip)


def IncrementalOTA_Assertions(info):
    AppendAssertions(info, info.target_zip)


def IncrementalOTA_InstallEnd(info):
    AppendInstallEnd(info, info.target_zip)
