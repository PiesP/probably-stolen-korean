import base64
import struct
import unittest

from tools.assets import DLL_PATH, MOD, check_assets


def mod_fixture(text=""):
    data = bytearray(2048)

    def put(fmt, offset, *values):
        struct.pack_into("<" + fmt, data, offset, *values)

    data[:2] = b"MZ"
    put("I", 0x3C, 0x80)
    put("4sHHIIIH", 0x80, b"PE\0\0", 0x14C, 3, 0, 0, 0, 224)
    put("H", 0x98, 0x10B)
    put("I", 0x98 + 92, 16)
    put("II", 0x98 + 96 + 2 * 8, 0x4000, 128)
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
    body = text.encode("utf-16le") + b"\0"
    prefix = (
        bytes([len(body)]) if len(body) < 128 else struct.pack(">H", 0x8000 | len(body))
    )
    heap = b"\0" + prefix + body
    header = struct.pack("<4s12xHHII4s", b"BSJB", 0, 1, 32, len(heap), b"#US")
    metadata = header + heap + metadata
    put("IHHII", 512, 72, 2, 5, 0x2100, len(metadata))
    put("HHII", 1024 + 12, 0, 1, 16, 0x80000018)
    put("HHII", 1024 + 24 + 12, 0, 1, 1, 0x80000030)
    put("HHII", 1024 + 48 + 12, 0, 1, 0, 72)
    put("IIII", 1024 + 72, 0x4000 + 88, 38, 0, 0)
    put("HHH", 1024 + 88, 38, 0, 0)
    data[1118:1150] = "VS_VERSION_INFO\0".encode("utf-16-le")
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

    def test_common_asset_headers_in_assembly_section(self):
        for header in (
            b"\xff\xd8\xff\xe0\x00\x10JFIF\0",
            b"GIF89a\x01\x00\x01\x00",
            b"BM" + struct.pack("<III", 130, 0, 54) + struct.pack("<I", 40),
            b"DDS " + struct.pack("<I", 124),
            b"RIFF" + struct.pack("<I", 36) + b"WAVE",
            b"RIFF" + struct.pack("<I", 36) + b"WEBP",
            b"fLaC\x00\x00\x00\x22",
            b"wOF2\x00\x01\x00\x00",
            b"\x00\x01\x00\x00\x00\x01\x00\x10\x00\x00\x00\x00cmap",
            b"7z\xbc\xaf\x27\x1c",
        ):
            with (
                self.subTest(header=header),
                self.assertRaisesRegex(ValueError, "Embedded asset signature"),
            ):
                data = bytearray(self.files[DLL_PATH])
                data[880 : 880 + len(header)] = header
                check_assets({**self.files, DLL_PATH: bytes(data)})

    def test_encoded_asset_in_release_text(self):
        image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 48
        encoded = base64.b64encode(image)
        for text in (
            encoded,
            b"data:image/png;base64," + encoded,
            image.hex().encode(),
            b"example:\n"
            + b"\r\n".join(encoded[i : i + 16] for i in range(0, len(encoded), 16)),
            base64.urlsafe_b64encode(image[:8] + b"\xff" * 48),
        ):
            with (
                self.subTest(text=text[:24]),
                self.assertRaisesRegex(ValueError, "Encoded asset"),
            ):
                check_assets({**self.files, "README.ko.txt": text})

    def test_encoded_asset_in_utf16_assembly_string(self):
        image = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
        encoded = base64.b64encode(image).decode("ascii").encode("utf-16-le")
        data = bytearray(self.files[DLL_PATH])
        data[900 : 900 + len(encoded)] = encoded
        with self.assertRaisesRegex(ValueError, "Encoded asset"):
            check_assets({**self.files, DLL_PATH: bytes(data)})

    def test_binary_data_in_release_text(self):
        for text, message in (
            (b"Release\0notes", "Unexpected binary data"),
            (b"Release\xffnotes", "Invalid release text"),
        ):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                check_assets({**self.files, "README.ko.txt": text})

    def test_clean_text_format_names_and_digest(self):
        files = {
            **self.files,
            "README.ko.txt": (
                b"Supported formats include GIF89a, DDS, RIFF, FLAC, WOFF2 and ZIP.\n"
                b"SHA-256 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
            ),
        }
        check_assets(files)

    def test_native_extra_version_entry(self):
        data = bytearray(self.files[DLL_PATH])
        struct.pack_into("<H", data, 1024 + 24 + 14, 2)
        with self.assertRaisesRegex(ValueError, "Unexpected native mod resource"):
            check_assets({**self.files, DLL_PATH: bytes(data)})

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
