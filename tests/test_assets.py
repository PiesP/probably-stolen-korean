import struct
import unittest

from tools.assets import DLL_PATH, MOD, check_assets


def mod_fixture():
    data = bytearray(2048)

    def put(fmt, offset, *values):
        struct.pack_into("<" + fmt, data, offset, *values)

    data[:2] = b"MZ"
    put("I", 0x3C, 0x80)
    put("4sHHIIIH", 0x80, b"PE\0\0", 0x14C, 3, 0, 0, 0, 224)
    put("H", 0x98, 0x10B)
    put("I", 0x98 + 92, 16)
    put("II", 0x98 + 96 + 2 * 8, 0x4000, 24)
    put("II", 0x98 + 96 + 14 * 8, 0x2000, 72)
    for index, name in enumerate((b".text", b".rsrc", b".reloc")):
        put(
            "8sIIII",
            0x178 + 40 * index,
            name,
            512,
            0x2000 * (index + 1),
            512,
            512 * (index + 1),
        )
    metadata = b"BSJB\0ProbablyStolenKorean.dll\0PiesP.Korean\0ModEntry\0"
    put("IHHII", 512, 72, 2, 5, 0x2100, len(metadata))
    put("HHII", 1024 + 12, 0, 1, 16, 0x80000018)
    data[768 : 768 + len(metadata)] = metadata
    return bytes(data)


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            DLL_PATH: mod_fixture(),
            f"{MOD}/manifest.xml": b"<test/>",
            "README.ko.txt": b"test",
        }

    def test_clean_payload(self):
        check_assets(self.files)

    def test_extra_file(self):
        with self.assertRaisesRegex(ValueError, "Unexpected release files"):
            check_assets({**self.files, "stock.bundle": b"synthetic"})

    def test_embedded_asset_signature(self):
        for member in self.files:
            with (
                self.subTest(member=member),
                self.assertRaisesRegex(ValueError, "Embedded asset signature"),
            ):
                check_assets({**self.files, member: self.files[member] + b"UnityFS\0"})

    def test_invalid_dll(self):
        dll = self.files[DLL_PATH]
        for fixture, message in (
            (b"substitute", "Invalid managed"),
            (dll[:300], "Truncated mod assembly"),
            (dll + b"extra", "Unexpected appended data"),
            (
                dll.replace(b"ProbablyStolenKorean.dll", b"DifferentAssemblyRef.dll"),
                "Unexpected managed mod identity",
            ),
            (
                dll[:536] + struct.pack("<II", 0x2180, 64) + dll[544:],
                "Embedded managed mod resource",
            ),
            (
                dll[:1040] + struct.pack("<I", 24) + dll[1044:],
                "Unexpected native mod resource",
            ),
        ):
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                check_assets({**self.files, DLL_PATH: fixture})
